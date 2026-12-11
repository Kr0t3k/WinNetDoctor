"""Top CPU and RAM processes with friendly application names."""

from __future__ import annotations

from .models import ProcessInfo
from .shell import run_ps_script_json
from .system import _SYSTEM_PROCESS_NAMES


def _resolve_friendly_proc_name(raw_name: str, file_desc: str, prod_name: str) -> str:
    clean_desc = (file_desc or "").strip()
    clean_prod = (prod_name or "").strip()
    if clean_desc and clean_desc.lower() not in ("application", "host process for windows services"):
        return clean_desc
    if clean_prod and clean_prod.lower() not in ("microsoft® windows® operating system", "operating system"):
        return clean_prod
    mapped = _SYSTEM_PROCESS_NAMES.get(raw_name.lower())
    if mapped:
        return mapped
    if "_" in raw_name:
        return " ".join(part.capitalize() for part in raw_name.split("_") if part)
    return raw_name


def collect_top_processes(kind: str = "both") -> dict[str, list[ProcessInfo]]:
    """Collect a snapshot of the top 5 RAM and top 5 CPU process groups."""
    result: dict[str, list[ProcessInfo]] = {"top_ram": [], "top_cpu": []}
    data = run_ps_script_json("collect_processes.ps1", timeout=12)
    if isinstance(data, dict):
        keys = ("top_ram",) if kind == "ram" else (("top_cpu",) if kind == "cpu" else ("top_ram", "top_cpu"))
        for k in keys:
            val = data.get(k) or []
            plist = val if isinstance(val, list) else [val]
            for proc in plist:
                if isinstance(proc, dict):
                    proc["display_name"] = _resolve_friendly_proc_name(
                        str(proc.get("name", "")),
                        str(proc.get("file_desc", "")),
                        str(proc.get("product_name", "")),
                    )
            result[k] = [p for p in plist if isinstance(p, dict)]
    return result
