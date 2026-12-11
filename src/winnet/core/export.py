"""Report exporters (standalone HTML and structured JSON)."""

from __future__ import annotations

import html
import json
from collections.abc import Mapping
from typing import Any

from ..version import APP_NAME, __version__
from .schemas import DiagnosticReport, as_report_dict

SCHEMA_VERSION = 2


def export_json(report: DiagnosticReport | Mapping[str, Any]) -> str:
    """Serialize a diagnostic report as pretty-printed JSON with version metadata."""
    data = as_report_dict(report)
    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "app_version": __version__,
        **data,
    }
    payload["app_version"] = __version__
    payload["schema_version"] = SCHEMA_VERSION
    return json.dumps(payload, indent=2, ensure_ascii=False)


def export_standalone_html(report: DiagnosticReport | Mapping[str, Any]) -> str:
    """Render a self-contained HTML diagnostic report with all dynamic values escaped."""
    report = as_report_dict(report)
    def esc(value: Any) -> str:
        return html.escape(str(value if value is not None else "N/A"))

    sys_i = report.get("system") or {}
    net_c = report.get("network") or {}
    spd = report.get("speed_test") or {}
    proc_ev = report.get("processes_events") or {}
    score = report.get("health_score", 0)
    status = str(report.get("overall_status") or "UNKNOWN")
    is_sanitized = bool(report.get("sanitized"))

    col_map = {"HEALTHY": "#10b981", "OK": "#10b981", "WARNING": "#f59e0b", "CRITICAL": "#ef4444"}
    sc_col = col_map.get(status, "#38bdf8")

    privacy_badge = (
        '<span class="badge privacy">Privacy Mode: ON</span>'
        if is_sanitized
        else ""
    )

    disks_rows = "".join(
        f"<tr><td><code>{esc(d.get('drive'))}</code></td>"
        f"<td>{esc(d.get('free_gb'))} GB</td>"
        f"<td>{esc(d.get('total_gb'))} GB</td>"
        f"<td>{esc(d.get('used_pct'))}%</td></tr>"
        for d in (sys_i.get("disks") or [])
    ) or '<tr><td colspan="4" class="muted">No fixed drives reported</td></tr>'

    findings_html = "".join(
        f'<div class="finding" style="border-left:4px solid {col_map.get(str(f.get("severity")), "#64748b")}">'
        f'<div><span class="tag" style="background:{col_map.get(str(f.get("severity")), "#64748b")}">{esc(f.get("severity"))}</span> '
        f'<span class="cat">{esc(f.get("category"))}</span> <strong>{esc(f.get("title"))}</strong></div>'
        f'<p>{esc(f.get("detail"))}</p><p class="act">Recommended: {esc(f.get("action"))}</p></div>'
        for f in (report.get("findings") or [])
    ) or '<p class="muted">No health findings reported.</p>'

    pings_html = "".join(
        f"<tr><td>{esc(p.get('label'))}</td><td><code>{esc(p.get('target'))}</code></td>"
        f"<td>{esc(p.get('avg_ms'))} ms</td><td>{esc(p.get('jitter_ms'))} ms</td>"
        f"<td>{esc(p.get('loss_pct'))}%</td></tr>"
        for p in (report.get("pings") or [])
    ) or '<tr><td colspan="5" class="muted">No ping measurements recorded</td></tr>'

    if spd.get("skipped"):
        speed_heading = "Speed Test: Skipped (opt-in)"
    else:
        mb_down = round(int(spd.get("bytes_down") or 0) / (1024 * 1024), 1)
        mb_up = round(int(spd.get("bytes_up") or 0) / (1024 * 1024), 1)
        speed_heading = (
            f"Download: {esc(spd.get('download_mbps'))} Mbps &middot; "
            f"Upload: {esc(spd.get('upload_mbps'))} Mbps &middot; "
            f"Ping: {esc(spd.get('ping_ms'))} ms "
            f"(Data: {mb_down} MB down / {mb_up} MB up)"
        )

    dns_html = "".join(
        f'<tr><td>{esc(d.get("provider"))}{" ★" if d.get("is_fastest") else ""}</td>'
        f"<td><code>{esc(d.get('server'))}</code></td>"
        f"<td>{esc(d.get('avg_ms')) + ' ms' if d.get('ok') else 'Timeout'}</td></tr>"
        for d in (report.get("dns_benchmark") or [])
    ) or '<tr><td colspan="3" class="muted">No DNS benchmark results</td></tr>'

    ports_html = "".join(
        f"<tr><td>{esc(p.get('service'))}</td><td><code>{esc(p.get('target'))}</code></td>"
        f'<td style="color:{("#10b981" if p.get("ok") else "#ef4444")};font-weight:600;">'
        f'{"OPEN" if p.get("ok") else "BLOCKED"}</td>'
        f"<td>{esc(p.get('ms'))} ms</td></tr>"
        for p in (report.get("port_checks") or [])
    ) or '<tr><td colspan="4" class="muted">No outbound port checks recorded</td></tr>'

    trace_html = "".join(
        f"<tr><td>{esc(h.get('hop'))}</td><td><code>{esc(h.get('ip'))}</code></td>"
        f"<td>{esc(h.get('avg_ms')) + ' ms' if h.get('avg_ms') is not None else 'Timeout'}</td>"
        f"<td>{esc(h.get('status'))}</td></tr>"
        for h in (report.get("traceroute") or [])
    ) or '<tr><td colspan="4" class="muted">No traceroute hops recorded</td></tr>'

    ev_list = proc_ev.get("event_errors") or []
    events_section = ""
    if ev_list:
        ev_rows = "".join(
            f"<tr><td>{esc(e.get('time'))}</td><td>{esc(e.get('level'))}</td>"
            f"<td>{esc(e.get('source'))}</td><td>{esc(e.get('event_id'))}</td>"
            f"<td>{esc(e.get('message'))}</td></tr>"
            for e in ev_list[:15]
        )
        ev_cap_note = (
            f' <span class="muted" style="font-size:12px;font-weight:400;">(Showing 15 of {len(ev_list)} events)</span>'
            if len(ev_list) > 15
            else ""
        )
        events_section = (
            f'<div class="card"><h2>Recent Windows Event Log Errors{ev_cap_note}</h2>'
            "<table><thead><tr><th>Time</th><th>Level</th><th>Source</th><th>ID</th><th>Message</th></tr></thead>"
            f"<tbody>{ev_rows}</tbody></table></div>"
        )

    err_list = report.get("errors") or []
    errors_section = ""
    if err_list:
        err_rows = "".join(
            f"<tr><td><code>{esc(err.get('stage'))}</code></td><td>{esc(err.get('message'))}</td></tr>"
            for err in err_list
        )
        errors_section = (
            '<div class="card"><h2>Partial Scan Warnings</h2>'
            "<table><thead><tr><th>Stage</th><th>Warning</th></tr></thead>"
            f"<tbody>{err_rows}</tbody></table></div>"
        )

    isp = net_c.get("isp_info") or {}
    title_text = f"{APP_NAME} v{__version__}"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{esc(title_text)} Report</title>
<style>
  body {{ font-family:'Segoe UI',Inter,Arial,sans-serif; background:#0b1120; color:#e2e8f0; margin:0; padding:24px; }}
  .wrap {{ max-width:980px; margin:0 auto; }}
  .hdr {{ background:#111c33; border:1px solid #1e293b; border-radius:12px; padding:20px 26px; display:flex; justify-content:space-between; align-items:center; gap:16px; }}
  .score {{ font-size:28px; font-weight:800; color:{sc_col}; text-align:right; }}
  .card {{ background:#111c33; border:1px solid #1e293b; border-radius:12px; padding:18px 22px; margin-top:16px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:10px; margin-bottom:12px; }}
  .kv {{ background:#0f172a; border-radius:8px; padding:10px 12px; font-size:13px; }}
  .kv span {{ display:block; font-size:11px; color:#94a3b8; text-transform:uppercase; margin-bottom:2px; }}
  .badge {{ display:inline-block; font-size:11px; font-weight:700; padding:3px 9px; border-radius:999px; margin-left:8px; vertical-align:middle; }}
  .badge.privacy {{ background:#1d4ed8; color:#eff6ff; }}
  h2 {{ margin:0 0 12px 0; font-size:15px; color:#93c5fd; border-bottom:1px solid #1e293b; padding-bottom:8px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th,td {{ padding:8px 10px; border-bottom:1px solid #1e293b; text-align:left; vertical-align:top; }}
  th {{ color:#94a3b8; font-size:11px; text-transform:uppercase; }}
  .muted {{ color:#94a3b8; font-style:italic; }}
  .finding {{ background:#0f172a; border-radius:8px; padding:10px 14px; margin-bottom:10px; }}
  .finding p {{ margin:4px 0; font-size:13px; color:#cbd5e1; }}
  .finding .act {{ color:#93c5fd; }}
  .tag {{ font-size:10.5px; font-weight:700; padding:2px 8px; border-radius:999px; color:#0f172a; }}
  .cat {{ font-size:11px; color:#94a3b8; text-transform:uppercase; margin:0 6px; }}
  pre {{ background:#020617; padding:14px; border-radius:8px; font-size:12.5px; white-space:pre-wrap; color:#cbd5e1; }}
  code {{ background:#1e293b; padding:2px 6px; border-radius:4px; }}
</style></head><body><div class="wrap">
  <div class="hdr">
    <div><h1 style="margin:0;font-size:21px;">{esc(title_text)} &mdash; Diagnostic Report {privacy_badge}</h1>
    <div style="color:#94a3b8;font-size:13px;margin-top:4px;">{esc(sys_i.get('hostname'))} &middot; {esc(sys_i.get('os'))} &middot; ISP: {esc(isp.get('isp'))} &middot; {esc(report.get('generated_at'))}</div></div>
    <div class="score">{esc(score)}/100<div style="font-size:12px;letter-spacing:1px;">{esc(status)}</div></div>
  </div>
  <div class="card"><h2>System Overview</h2>
    <div class="grid">
      <div class="kv"><span>Host</span>{esc(sys_i.get('hostname'))}</div>
      <div class="kv"><span>Operating System</span>{esc(sys_i.get('os'))}</div>
      <div class="kv"><span>CPU</span>{esc(sys_i.get('cpu_name'))} ({esc(sys_i.get('cpu_load_pct'))}%)</div>
      <div class="kv"><span>Memory</span>{esc(sys_i.get('ram_used_gb'))} / {esc(sys_i.get('ram_total_gb'))} GB ({esc(sys_i.get('ram_used_pct'))}%)</div>
      <div class="kv"><span>Uptime</span>{esc(sys_i.get('uptime_hours'))} h</div>
      <div class="kv"><span>Active Adapter</span>{esc(net_c.get('adapter'))} ({esc(net_c.get('link_speed'))})</div>
    </div>
    <table><thead><tr><th>Drive</th><th>Free</th><th>Total</th><th>Used</th></tr></thead><tbody>{disks_rows}</tbody></table>
  </div>
  <div class="card"><h2>Health Alerts &amp; Recommendations</h2>{findings_html}</div>
  <div class="card"><h2>Speed &amp; Connectivity ({speed_heading})</h2>
    <table><thead><tr><th>Target</th><th>Host</th><th>Avg Latency</th><th>Jitter</th><th>Loss</th></tr></thead><tbody>{pings_html}</tbody></table>
  </div>
  <div class="card"><h2>DNS Benchmark</h2>
    <table><thead><tr><th>Provider</th><th>Server</th><th>Avg Response</th></tr></thead><tbody>{dns_html}</tbody></table>
  </div>
  <div class="card"><h2>Outbound Ports</h2>
    <table><thead><tr><th>Service</th><th>Target</th><th>Status</th><th>Latency</th></tr></thead><tbody>{ports_html}</tbody></table>
  </div>
  <div class="card"><h2>Mini-Traceroute</h2>
    <table><thead><tr><th>Hop</th><th>IP Address</th><th>Avg RTT</th><th>Status</th></tr></thead><tbody>{trace_html}</tbody></table>
  </div>
  {events_section}
  {errors_section}
  <div class="card"><h2>Ticket-Ready Summary</h2><pre>{esc(report.get('ticket_summary'))}</pre></div>
</div></body></html>"""
