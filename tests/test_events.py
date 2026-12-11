"""Unit tests for Windows Event Log plain-English event analyzer."""

from __future__ import annotations

from winnet.core.events import analyze_windows_event


def test_application_error_1000_parses_fields_and_exception_code() -> None:
    ev = {
        "event_id": 1000,
        "source": "Application Error",
        "log": "Application",
        "level": "ERROR",
        "full_message": (
            "Faulting application name: GameClient.exe, version: 2.4.1.0, time stamp: 0x66010203\n"
            "Faulting module name: ntdll.dll, version: 10.0.22621.1, time stamp: 0x11223344\n"
            "Exception code: 0xc0000005\n"
            "Fault offset: 0x0000000000041234\n"
            "Faulting process id: 0x1a2c\n"
            "Faulting application path: C:\\Games\\GameClient.exe\n"
            "Faulting module path: C:\\Windows\\SYSTEM32\\ntdll.dll\n"
            "Report Id: 11111111-2222-3333-4444-555555555555\n"
        ),
    }
    res = analyze_windows_event(ev)
    assert "GameClient.exe" in res["headline"]
    assert "access violation" in res["summary"].lower()
    fields = dict(res["parsed_fields"])
    assert fields["Faulting Application"] == "GameClient.exe (v2.4.1.0)"
    assert fields["Faulting Module"] == "ntdll.dll (v10.0.22621.1)"
    assert "0xc0000005" in fields["Exception Code"]
    assert "Access Violation" in fields["Exception Code"]
    assert fields["Fault Offset"] == "0x0000000000041234"
    assert fields["Faulting Process ID"] == f"{0x1A2C} (0x1a2c)"
    assert fields["Application Path"] == r"C:\Games\GameClient.exe"
    assert fields["Windows Report ID"] == "11111111-2222-3333-4444-555555555555"
    assert res["causes"]
    assert res["actions"]


def test_kernel_power_41_analysis() -> None:
    ev = {
        "event_id": 41,
        "source": "Microsoft-Windows-Kernel-Power",
        "log": "System",
        "level": "CRITICAL",
        "message": "The system has rebooted without cleanly shutting down first.",
    }
    res = analyze_windows_event(ev)
    assert "Kernel-Power 41" in res["headline"]
    assert "power loss" in res["summary"].lower() or "shutting down" in res["summary"].lower()
    assert any("1001" in a for a in res["actions"])


def test_disk_io_error_analysis() -> None:
    ev = {
        "event_id": 7,
        "source": "disk",
        "log": "System",
        "level": "ERROR",
        "message": "The device, \\Device\\Harddisk0\\DR0, has a bad block.",
    }
    res = analyze_windows_event(ev)
    assert "Storage Drive" in res["headline"]
    assert "#7" in res["headline"]
    assert any("back up" in a.lower() for a in res["actions"])


def test_dcom_10016_marked_benign() -> None:
    ev = {
        "event_id": 10016,
        "source": "Microsoft-Windows-DistributedCOM",
        "log": "System",
        "level": "ERROR",
        "message": "The application-specific permission settings do not grant Local Activation permission.",
    }
    res = analyze_windows_event(ev)
    assert "10016" in res["headline"]
    assert "harmless" in res["headline"].lower()
    assert "benign" in res["summary"].lower()


def test_generic_error_and_critical_articles() -> None:
    err_res = analyze_windows_event({
        "event_id": 9999,
        "source": "CustomApp",
        "log": "Application",
        "level": "ERROR",
        "message": "Something unexpected occurred.",
    })
    assert "an ERROR event" in err_res["summary"]

    crit_res = analyze_windows_event({
        "event_id": 9998,
        "source": "CustomDriver",
        "log": "System",
        "level": "CRITICAL",
        "message": "Severe failure.",
    })
    assert "a CRITICAL event" in crit_res["summary"]
