"""
Tests for System Doctor Scan Endpoint Contract.
Ensures both frontend-expected keys (cpu, ram, disk, disk_free, cpu_status, ram_status, disk_status)
and backwards-compatible keys (cpu_percent, ram_percent, disk_percent) are returned.
"""

import os
import sys
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from backend.server import app

client = TestClient(app)


def test_system_doctor_scan_local_contract():
    """Verify local fallback scan returns all required fields for frontend and backward compatibility."""
    response = client.get("/api/system-doctor/scan")
    assert response.status_code == 200
    data = response.json()

    # Frontend UI keys
    assert "cpu" in data and isinstance(data["cpu"], (int, float))
    assert "ram" in data and isinstance(data["ram"], (int, float))
    assert "disk" in data and isinstance(data["disk"], (int, float))
    assert "disk_free" in data and isinstance(data["disk_free"], str)
    assert data["cpu_status"] in ("stable", "high", "critical")
    assert data["ram_status"] in ("stable", "high", "critical")
    assert data["disk_status"] in ("stable", "high", "critical")

    # Backwards compatibility keys
    assert "cpu_percent" in data and data["cpu_percent"] == data["cpu"]
    assert "ram_percent" in data and data["ram_percent"] == data["ram"]
    assert "disk_percent" in data and data["disk_percent"] == data["disk"]

    # Process and insight lists
    assert "processes" in data and isinstance(data["processes"], list)
    assert "junk_label" in data and isinstance(data["junk_label"], str)
    assert "insight" in data and isinstance(data["insight"], str) and len(data["insight"]) > 20
    assert data["is_remote_agent"] is False

    # Grouped processes should not duplicate the same app name
    proc_names = [p["name"] for p in data["processes"]]
    assert len(proc_names) == len(set(proc_names))


def test_system_doctor_paired_scan_includes_real_junk_and_insight(monkeypatch):
    """Verify paired companion scan uses companion junk_label and generates real insight."""
    from backend.server import device_manager

    monkeypatch.setattr(
        device_manager,
        "get_agent_for_session",
        lambda sid, user_id=None: {"agent_id": "agent_1", "hostname": "My-Laptop", "os": "Windows", "online": True} if sid == "sess_1" else None,
    )

    async def fake_dispatch(sid, action, payload, timeout_sec=15, user_id=None):
        return {
            "success": True,
            "result": {
                "cpu_pct": 78.0,
                "ram_pct": 88.5,
                "disk_pct": 64.0,
                "disk_free_gb": 120.4,
                "junk_label": "342.5 MB",
                "top_processes": [
                    {"pid": 101, "name": "Chrome", "mem_bytes": 1800 * 1024 * 1024, "mem_mb": 1800.0, "mem_pct": 22.0},
                ],
            },
        }

    monkeypatch.setattr(device_manager, "dispatch_action", fake_dispatch)
    res = client.get("/api/system-doctor/scan?session_id=sess_1")
    assert res.status_code == 200
    d = res.json()
    assert d["is_remote_agent"] is True
    assert d["agent_hostname"] == "My-Laptop"
    assert d["junk_label"] == "342.5 MB"
    assert d["processes"][0]["mem_label"] == "1.8 GB"
    assert d["cpu_status"] == "high"
    assert d["ram_status"] == "critical"
    assert len(d["insight"]) > 20
