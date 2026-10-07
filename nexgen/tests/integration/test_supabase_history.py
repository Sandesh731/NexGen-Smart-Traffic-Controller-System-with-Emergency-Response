"""
Integration Tests for Supabase Operational Data Hub & History Retrieval
"""

import pytest
from fastapi.testclient import TestClient

from nexgen.apps.api.main import app

client = TestClient(app)


def test_supabase_status_endpoint():
    response = client.get("/api/supabase/status")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "connected" in data
    assert "latency_ms" in data
    assert "tables" in data
    assert "message" in data


def test_supabase_sync_endpoint():
    response = client.post("/api/supabase/sync")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data


def test_system_information_endpoint():
    response = client.get("/api/history/information")
    assert response.status_code == 200
    data = response.json()
    assert "summary" in data
    assert "supabase" in data
    assert "total_emergency_runs" in data["summary"]
    assert "hospital_bed_capacity" in data["summary"]


def test_history_trips_lifecycle():
    # 1. Start a trip
    start_resp = client.post(
        "/api/trips/start",
        json={"vehicle_id": "MEDIC-101", "destination_hospital_id": "Mount Sinai West", "emergency_type": "CARDIAC"},
    )
    assert start_resp.status_code == 200
    trip_id = start_resp.json()["trip_id"]

    # 2. Post a GPS point
    gps_resp = client.post(
        f"/api/trips/{trip_id}/gps",
        json={"latitude": 21.1215, "longitude": 79.0755, "speed_kmh": 62.5, "heading_deg": 180.0},
    )
    assert gps_resp.status_code == 200

    # 3. Retrieve historical trips
    history_resp = client.get("/api/history/trips")
    assert history_resp.status_code == 200
    history_data = history_resp.json()
    assert "trips" in history_data
    assert history_data["count"] > 0

    # 4. Retrieve specific trip detail with breadcrumbs
    detail_resp = client.get(f"/api/history/trips/{trip_id}")
    assert detail_resp.status_code == 200
    detail_data = detail_resp.json()
    assert "trip" in detail_data
    assert "breadcrumbs" in detail_data
    assert len(detail_data["breadcrumbs"]) >= 1
    assert detail_data["breadcrumbs"][0]["speed_kmh"] == 62.5

    # 5. Retrieve GPS breadcrumbs directly
    gps_history_resp = client.get(f"/api/history/gps/{trip_id}")
    assert gps_history_resp.status_code == 200
    pts = gps_history_resp.json()
    assert len(pts) >= 1

    # 6. Complete trip
    end_resp = client.post(f"/api/trips/{trip_id}/end")
    assert end_resp.status_code == 200


def test_history_audit_endpoint():
    response = client.get("/api/history/audit")
    assert response.status_code == 200
    data = response.json()
    assert "events" in data
    assert data["count"] > 0
    # Audit log should have actor and action
    assert "actor" in data["events"][0]
    assert "action" in data["events"][0]


def test_history_incidents_endpoint():
    # Report an incident
    rep_resp = client.post(
        "/api/officer/incidents",
        json={
            "intersection": "Broadway & 45th St",
            "incident_type": "GRIDLOCK",
            "description": "Heavy theater traffic blocking intersection box.",
        },
    )
    assert rep_resp.status_code == 200

    # Retrieve incident history
    incidents_resp = client.get("/api/history/incidents")
    assert incidents_resp.status_code == 200
    incidents = incidents_resp.json()
    assert len(incidents) > 0
    assert any("Broadway" in inc["intersection"] for inc in incidents)


def test_history_export_endpoint():
    response = client.get("/api/history/export")
    assert response.status_code == 200
    data = response.json()
    assert "export_metadata" in data
    assert "trips" in data
    assert "audit_logs" in data
    assert "incidents" in data
