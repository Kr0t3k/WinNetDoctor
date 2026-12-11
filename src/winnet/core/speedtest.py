"""Multi-stream HTTPS download and upload speed test.

Server selection queries the Speedtest.net HTTPS directory with the honest
application User-Agent (verified to work with both the directory API and
Ookla HTTPS server nodes) and automatically falls back to Cloudflare Speed
(speed.cloudflare.com) if Speedtest.net nodes are unreachable or reject TLS.
"""

from __future__ import annotations

import http.client
import json
import logging
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ..version import USER_AGENT
from .connectivity import ping_with_jitter
from .models import SpeedTestResult

logger = logging.getLogger(__name__)

_HTTP_ERRORS = (OSError, http.client.HTTPException, urllib.error.URLError, ValueError)
_MAX_SERVER_LIST_BYTES = 262_144


def skipped_speedtest_result() -> SpeedTestResult:
    """Return a well-formed SpeedTestResult representing an opt-out/skipped speed test."""
    return {
        "ok": False,
        "skipped": True,
        "download_mbps": None,
        "upload_mbps": None,
        "ping_ms": None,
        "jitter_ms": None,
        "server_label": "",
        "server_sponsor": "",
        "server_location": "",
        "engine": "",
        "seconds": 0.0,
        "bytes_down": 0,
        "bytes_up": 0,
    }


def _probe_ookla_server(srv: dict[str, Any], ctx: ssl.SSLContext) -> dict[str, Any] | None:
    """Measure HTTPS latency and jitter to a Speedtest.net node via /hello."""
    host_port = str(srv.get("host") or "").strip()
    if not host_port:
        return None
    host, _, port_s = host_port.partition(":")
    port = int(port_s) if port_s.isdigit() else 8080
    rtts: list[float] = []
    conn: http.client.HTTPSConnection | None = None
    try:
        conn = http.client.HTTPSConnection(host, port, timeout=2.8, context=ctx)
        conn.connect()
        for _ in range(4):
            t0 = time.perf_counter()
            conn.request("GET", "/hello", headers={"User-Agent": USER_AGENT, "Connection": "keep-alive"})
            resp = conn.getresponse()
            resp.read(64)
            if resp.status == 200:
                rtts.append((time.perf_counter() - t0) * 1000.0)
            else:
                break
    except _HTTP_ERRORS as exc:
        logger.debug("Speedtest node probe failed for %s:%s: %s", host, port, exc)
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError as exc:
                logger.debug("Error closing Speedtest probe connection: %s", exc)
    if not rtts:
        return None

    # Minimum RTT represents propagation latency without queuing spikes.
    best_ms = round(min(rtts), 1)
    jitter_ms = (
        round(sum(abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))) / (len(rtts) - 1), 1)
        if len(rtts) >= 2
        else 0.0
    )
    sponsor = str(srv.get("sponsor") or host).strip()
    city = str(srv.get("name") or "").strip()
    country = str(srv.get("country") or "").strip()
    location = f"{city}, {country}".strip(", ")
    label = f"{sponsor} — {location}" if location else sponsor
    return {
        "mode": "ookla",
        "host": host,
        "port": port,
        "sponsor": sponsor,
        "location": location or "Auto Local",
        "label": label,
        "ping_ms": best_ms,
        "jitter_ms": jitter_ms,
        "download_path": "/download?size=25000000",
        "upload_path": "/upload",
    }


def _probe_cloudflare_edge(ctx: ssl.SSLContext) -> dict[str, Any]:
    """Probe Cloudflare Speed (speed.cloudflare.com) over HTTPS port 443."""
    rtts: list[float] = []
    colo = ""
    conn: http.client.HTTPSConnection | None = None
    try:
        conn = http.client.HTTPSConnection("speed.cloudflare.com", 443, timeout=4.0, context=ctx)
        conn.connect()
        for _ in range(4):
            t0 = time.perf_counter()
            conn.request("GET", "/__down?bytes=0", headers={"User-Agent": USER_AGENT, "Connection": "keep-alive"})
            resp = conn.getresponse()
            resp.read(64)
            if resp.status == 200:
                rtts.append((time.perf_counter() - t0) * 1000.0)
                ray = resp.getheader("cf-ray") or ""
                if "-" in ray and not colo:
                    colo = ray.rsplit("-", 1)[-1].strip().upper()
    except _HTTP_ERRORS as exc:
        logger.debug("Cloudflare edge probe failed: %s", exc)
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError as exc:
                logger.debug("Error closing Cloudflare probe connection: %s", exc)

    ping_ms = round(min(rtts), 1) if rtts else None
    jitter_ms = (
        round(sum(abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))) / (len(rtts) - 1), 1)
        if len(rtts) >= 2
        else (0.0 if ping_ms is not None else None)
    )
    loc = f"Edge {colo}" if colo else "Global Anycast"
    return {
        "mode": "cloudflare",
        "host": "speed.cloudflare.com",
        "port": 443,
        "sponsor": "Cloudflare Edge",
        "location": loc,
        "label": f"Cloudflare Edge ({colo})" if colo else "Cloudflare Global Edge",
        "ping_ms": ping_ms,
        "jitter_ms": jitter_ms,
        "download_path": "/__down?bytes=50000000",
        "upload_path": "/__up",
    }


def select_best_speedtest_server() -> dict[str, Any]:
    """Select the lowest-latency HTTPS speed test node, falling back to Cloudflare Edge."""
    ctx = ssl.create_default_context()
    try:
        req = urllib.request.Request(
            "https://www.speedtest.net/api/js/servers?engine=js&https_functional=true&limit=6",
            headers={"User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            raw_list = json.loads(resp.read(_MAX_SERVER_LIST_BYTES).decode("utf-8", errors="replace"))
        if isinstance(raw_list, list) and raw_list:
            candidates: list[dict[str, Any]] = []
            with ThreadPoolExecutor(max_workers=min(6, len(raw_list))) as pool:
                futs = [pool.submit(_probe_ookla_server, s, ctx) for s in raw_list[:6] if isinstance(s, dict)]
                for fut in futs:
                    res = fut.result()
                    if res is not None:
                        candidates.append(res)
            if candidates:
                return min(candidates, key=lambda c: c["ping_ms"])
    except _HTTP_ERRORS as exc:
        logger.debug("Speedtest.net server directory unavailable, falling back to Cloudflare: %s", exc)
    return _probe_cloudflare_edge(ctx)


def _wait_barrier(barrier: threading.Barrier, timeout: float) -> None:
    try:
        barrier.wait(timeout=timeout)
    except threading.BrokenBarrierError as exc:
        logger.debug("Speed test worker barrier broken: %s", exc)


def _close_active_connections(
    active_conns: list[http.client.HTTPSConnection],
    conns_lock: threading.Lock,
) -> None:
    """Abort and close any in-flight worker HTTPS connections so threads exit promptly."""
    with conns_lock:
        snapshot = list(active_conns)
    for conn in snapshot:
        sock = getattr(conn, "sock", None)
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError as exc:
                logger.debug("Socket shutdown during speed test teardown: %s", exc)
        try:
            conn.close()
        except OSError as exc:
            logger.debug("Connection close during speed test teardown: %s", exc)


def _join_threads_with_deadline(threads: list[threading.Thread], total_timeout: float = 1.5) -> None:
    """Join all worker threads against a single shared wall-clock deadline."""
    deadline = time.monotonic() + max(0.0, total_timeout)
    for thread in threads:
        remaining = max(0.0, deadline - time.monotonic())
        thread.join(timeout=remaining)


def _run_multistream_download(
    server: dict[str, Any],
    streams: int = 6,
    duration: float = 5.0,
    warmup: float = 0.7,
    on_live: Callable[[float, int], None] | None = None,
) -> dict[str, Any]:
    """Run a persistent multi-stream HTTPS download excluding TLS handshake and TCP slow start."""
    ctx = ssl.create_default_context()
    host = server["host"]
    port = int(server["port"])
    path = server["download_path"]

    stop_ev = threading.Event()
    lock = threading.Lock()
    conns_lock = threading.Lock()
    active_conns: list[http.client.HTTPSConnection] = []
    total_bytes = [0]
    barrier = threading.Barrier(streams + 1)

    def worker() -> None:
        conn: http.client.HTTPSConnection | None = None
        try:
            conn = http.client.HTTPSConnection(host, port, timeout=8, context=ctx)
            with conns_lock:
                if stop_ev.is_set():
                    return
                active_conns.append(conn)
            conn.connect()
        except _HTTP_ERRORS as exc:
            logger.debug("Download worker failed to connect to %s:%s: %s", host, port, exc)
            _wait_barrier(barrier, 3.5)
            if conn is not None:
                with conns_lock:
                    if conn in active_conns:
                        active_conns.remove(conn)
                try:
                    conn.close()
                except OSError as close_exc:
                    logger.debug("Error closing failed download connection: %s", close_exc)
            return
        _wait_barrier(barrier, 3.5)
        try:
            while not stop_ev.is_set():
                conn.request("GET", path, headers={"User-Agent": USER_AGENT, "Connection": "keep-alive"})
                resp = conn.getresponse()
                if resp.status != 200:
                    break
                while not stop_ev.is_set():
                    chunk = resp.read(262144)
                    if not chunk:
                        break
                    with lock:
                        total_bytes[0] += len(chunk)
        except _HTTP_ERRORS as exc:
            logger.debug("Download worker stopped early: %s", exc)
        finally:
            if conn is not None:
                with conns_lock:
                    if conn in active_conns:
                        active_conns.remove(conn)
                try:
                    conn.close()
                except OSError as exc:
                    logger.debug("Error closing download worker connection: %s", exc)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(streams)]
    for t in threads:
        t.start()
    _wait_barrier(barrier, 4.0)

    t_start = time.perf_counter()
    warmup_bytes: int | None = None
    warmup_t: float | None = None
    prev_b = 0
    prev_t = t_start

    while True:
        time.sleep(0.15)
        now = time.perf_counter()
        elapsed = now - t_start
        with lock:
            cur_b = total_bytes[0]
        if warmup_bytes is None and elapsed >= warmup:
            warmup_bytes = cur_b
            warmup_t = now
        if on_live:
            if warmup_bytes is not None and warmup_t is not None and (now - warmup_t) >= 0.25:
                live_mbps = round(((cur_b - warmup_bytes) * 8) / ((now - warmup_t) * 1_000_000), 1)
            else:
                dt_win = max(0.05, now - prev_t)
                live_mbps = round(((cur_b - prev_b) * 8) / (dt_win * 1_000_000), 1)
            pct = min(98, int((elapsed / duration) * 100))
            on_live(live_mbps, pct)
        prev_b, prev_t = cur_b, now
        if elapsed >= duration or (elapsed >= 2.0 and cur_b == 0):
            break

    stop_ev.set()
    t_end = time.perf_counter()
    with lock:
        final_b = total_bytes[0]
    _close_active_connections(active_conns, conns_lock)
    _join_threads_with_deadline(threads, total_timeout=1.5)

    if final_b < 32768:
        return {"ok": False, "mbps": None, "seconds": round(t_end - t_start, 2), "bytes": final_b}

    if (
        warmup_bytes is not None
        and warmup_t is not None
        and (t_end - warmup_t) >= 0.5
        and (final_b - warmup_bytes) >= 32768
    ):
        final_mbps = round(((final_b - warmup_bytes) * 8) / ((t_end - warmup_t) * 1_000_000), 1)
    else:
        final_mbps = round((final_b * 8) / (max(0.1, t_end - t_start) * 1_000_000), 1)

    if on_live:
        on_live(final_mbps, 100)
    return {"ok": True, "mbps": final_mbps, "seconds": round(t_end - t_start, 2), "bytes": final_b}


def _run_multistream_upload(
    server: dict[str, Any],
    streams: int = 6,
    duration: float = 5.0,
    warmup: float = 0.7,
    on_live: Callable[[float, int], None] | None = None,
) -> dict[str, Any]:
    """Run a multi-stream HTTPS upload counting only HTTP 200 acknowledged payloads."""
    ctx = ssl.create_default_context()
    host = server["host"]
    port = int(server["port"])
    path = server["upload_path"]

    # Scale chunk sizes adaptively (128 KB -> 512 KB -> 1 MB) so slow uplinks (2-8 Mbps) succeed
    # reliably while high-speed links quickly ramp up to larger payloads.
    payloads = (
        b"0" * (128 * 1024),
        b"0" * (512 * 1024),
        b"0" * (1024 * 1024),
    )

    stop_ev = threading.Event()
    lock = threading.Lock()
    conns_lock = threading.Lock()
    active_conns: list[http.client.HTTPSConnection] = []
    acked_bytes = [0]
    barrier = threading.Barrier(streams + 1)

    def worker() -> None:
        conn: http.client.HTTPSConnection | None = None
        try:
            conn = http.client.HTTPSConnection(host, port, timeout=8, context=ctx)
            with conns_lock:
                if stop_ev.is_set():
                    return
                active_conns.append(conn)
            conn.connect()
        except _HTTP_ERRORS as exc:
            logger.debug("Upload worker failed to connect to %s:%s: %s", host, port, exc)
            _wait_barrier(barrier, 3.5)
            if conn is not None:
                with conns_lock:
                    if conn in active_conns:
                        active_conns.remove(conn)
                try:
                    conn.close()
                except OSError as close_exc:
                    logger.debug("Error closing failed upload connection: %s", close_exc)
            return
        _wait_barrier(barrier, 3.5)
        payload_idx = 0
        try:
            while not stop_ev.is_set():
                body = payloads[payload_idx]
                req_t0 = time.perf_counter()
                conn.request(
                    "POST",
                    path,
                    body=body,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Content-Type": "application/octet-stream",
                        "Connection": "keep-alive",
                    },
                )
                resp = conn.getresponse()
                resp.read(64)
                if resp.status == 200:
                    with lock:
                        acked_bytes[0] += len(body)
                    if (time.perf_counter() - req_t0) < 0.8 and payload_idx < len(payloads) - 1:
                        payload_idx += 1
                else:
                    break
        except _HTTP_ERRORS as exc:
            logger.debug("Upload worker stopped early: %s", exc)
        finally:
            if conn is not None:
                with conns_lock:
                    if conn in active_conns:
                        active_conns.remove(conn)
                try:
                    conn.close()
                except OSError as exc:
                    logger.debug("Error closing upload worker connection: %s", exc)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(streams)]
    for t in threads:
        t.start()
    _wait_barrier(barrier, 4.0)

    t_start = time.perf_counter()
    warmup_bytes: int | None = None
    warmup_t: float | None = None
    zero_abort_s = max(4.5, duration * 0.8)

    while True:
        time.sleep(0.15)
        now = time.perf_counter()
        elapsed = now - t_start
        with lock:
            cur_b = acked_bytes[0]
        if warmup_bytes is None and elapsed >= warmup and cur_b > 0:
            warmup_bytes = cur_b
            warmup_t = now
        if on_live:
            if (
                warmup_bytes is not None
                and warmup_t is not None
                and (now - warmup_t) >= 0.3
                and (cur_b - warmup_bytes) > 0
            ):
                live_mbps = round(((cur_b - warmup_bytes) * 8) / ((now - warmup_t) * 1_000_000), 1)
            elif cur_b > 0:
                live_mbps = round((cur_b * 8) / (max(0.1, elapsed) * 1_000_000), 1)
            else:
                live_mbps = 0.0
            pct = min(98, int((elapsed / duration) * 100))
            on_live(live_mbps, pct)
        if elapsed >= duration or (elapsed >= zero_abort_s and cur_b == 0):
            break

    stop_ev.set()
    t_end = time.perf_counter()
    with lock:
        final_b = acked_bytes[0]
    _close_active_connections(active_conns, conns_lock)
    _join_threads_with_deadline(threads, total_timeout=1.5)

    if final_b < 65536:
        return {"ok": False, "mbps": None, "seconds": round(t_end - t_start, 2), "bytes": final_b}

    if (
        warmup_bytes is not None
        and warmup_t is not None
        and (t_end - warmup_t) >= 0.5
        and (final_b - warmup_bytes) >= 131072
    ):
        final_mbps = round(((final_b - warmup_bytes) * 8) / ((t_end - warmup_t) * 1_000_000), 1)
    else:
        final_mbps = round((final_b * 8) / (max(0.1, t_end - t_start) * 1_000_000), 1)

    if on_live:
        on_live(final_mbps, 100)
    return {"ok": True, "mbps": final_mbps, "seconds": round(t_end - t_start, 2), "bytes": final_b}


def run_download_speed(
    server: dict[str, Any] | None = None,
    duration: float = 5.0,
    on_live: Callable[[float, int], None] | None = None,
) -> dict[str, Any]:
    """Run a multi-stream HTTPS download test with automatic Cloudflare fallback."""
    srv = server or select_best_speedtest_server()
    res = _run_multistream_download(srv, streams=6, duration=duration, warmup=0.7, on_live=on_live)
    if res["ok"]:
        res["server"] = srv
        return res
    if srv.get("mode") != "cloudflare":
        cf_srv = _probe_cloudflare_edge(ssl.create_default_context())
        cf_res = _run_multistream_download(cf_srv, streams=6, duration=duration, warmup=0.7, on_live=on_live)
        cf_res["server"] = cf_srv
        return cf_res
    res["server"] = srv
    return res


def run_upload_speed(
    server: dict[str, Any] | None = None,
    duration: float = 5.0,
    on_live: Callable[[float, int], None] | None = None,
) -> dict[str, Any]:
    """Run a multi-stream HTTPS upload test with automatic Cloudflare fallback."""
    srv = server or select_best_speedtest_server()
    res = _run_multistream_upload(srv, streams=6, duration=duration, warmup=0.7, on_live=on_live)
    if res["ok"]:
        res["server"] = srv
        return res
    if srv.get("mode") != "cloudflare":
        cf_srv = _probe_cloudflare_edge(ssl.create_default_context())
        cf_res = _run_multistream_upload(cf_srv, streams=6, duration=duration, warmup=0.7, on_live=on_live)
        cf_res["server"] = cf_srv
        return cf_res
    res["server"] = srv
    return res


def run_full_speedtest(
    on_stage: Callable[[str, dict[str, Any]], None] | None = None,
    duration: float = 5.5,
) -> SpeedTestResult:
    """Run sequential server discovery, multi-stream download, and multi-stream upload."""
    emit = on_stage or (lambda _s, _d: None)

    emit("ping", {"pct": 10})
    srv = select_best_speedtest_server()
    ping_ms = srv.get("ping_ms")
    jitter_ms = srv.get("jitter_ms")
    if ping_ms is None:
        ping_res = ping_with_jitter("1.1.1.1", "Cloudflare Edge", count=4)
        ping_ms = ping_res["avg_ms"]
        jitter_ms = ping_res["jitter_ms"]
    emit("ping_done", {
        "ping_ms": ping_ms,
        "jitter_ms": jitter_ms,
        "server_label": srv["label"],
        "server_sponsor": srv["sponsor"],
        "server_location": srv["location"],
        "pct": 24,
    })

    emit("download", {"mbps": 0.0, "pct": 28, "server_sponsor": srv["sponsor"]})
    dl = run_download_speed(
        server=srv,
        duration=duration,
        on_live=lambda mbps, p: emit(
            "download", {"mbps": mbps, "pct": 25 + int(p * 0.35), "server_sponsor": srv["sponsor"]}
        ),
    )
    dl_srv = dl.get("server")
    if isinstance(dl_srv, dict):
        if dl_srv is not srv and dl_srv.get("ping_ms") is not None:
            ping_ms = dl_srv["ping_ms"]
            jitter_ms = dl_srv.get("jitter_ms")
        srv = dl_srv
    emit("download_done", {"download_mbps": dl["mbps"], "server_sponsor": srv["sponsor"], "pct": 60})

    emit("transition", {"pct": 63})
    time.sleep(0.45)

    emit("upload", {"mbps": 0.0, "pct": 66, "server_sponsor": srv["sponsor"]})
    ul = run_upload_speed(
        server=srv,
        duration=duration,
        on_live=lambda mbps, p: emit(
            "upload", {"mbps": mbps, "pct": 65 + int(p * 0.35), "server_sponsor": srv["sponsor"]}
        ),
    )
    ul_srv = ul.get("server")
    if isinstance(ul_srv, dict) and (ul["ok"] or not dl["ok"]):
        srv = ul_srv

    result: SpeedTestResult = {
        "ok": bool(dl["ok"] or ul["ok"]),
        "skipped": False,
        "download_mbps": dl["mbps"],
        "upload_mbps": ul["mbps"],
        "ping_ms": ping_ms,
        "jitter_ms": jitter_ms,
        "server_label": srv["label"],
        "server_sponsor": srv["sponsor"],
        "server_location": srv["location"],
        "engine": "Speedtest Global" if srv.get("mode") == "ookla" else "Cloudflare Anycast",
        "seconds": round(dl["seconds"] + ul["seconds"], 1),
        "bytes_down": int(dl.get("bytes", 0)),
        "bytes_up": int(ul.get("bytes", 0)),
    }
    emit("done", dict(result))
    return result
