import json
import pytest
from fastapi.testclient import TestClient
from nexgen.apps.api.main import app

client = TestClient(app)


def test_html_pages():
    pages = [
        "/",
        "/index.html",
        "/login",
        "/login.html",
        "/register",
        "/register.html",
        "/ambulance",
        "/ambulance.html",
        "/hospital",
        "/hospital.html",
        "/control-room",
        "/control_room",
        "/control-room.html",
        "/officer",
        "/officer.html",
        "/admin",
        "/admin.html",
    ]
    for p in pages:
        r = client.get(p)
        assert r.status_code == 200, f"Failed {p}: {r.status_code}"
        assert "<!DOCTYPE html>" in r.text, f"Not HTML {p}"


def test_static_assets():
    assets = [
        "/static/css/common.css",
        "/static/css/auth.css",
        "/static/css/ambulance.css",
        "/static/css/hospital.css",
        "/static/css/control_room.css",
        "/static/css/officer.css",
        "/static/css/admin.css",
        "/static/js/api.js",
        "/static/js/ambulance.js",
        "/static/js/hospital.js",
        "/static/js/control_room.js",
        "/static/js/officer.js",
        "/static/js/admin.js",
    ]
    for a in assets:
        r = client.get(a)
        assert r.status_code == 200, f"Failed asset {a}: {r.status_code}"


def test_health_and_ready():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["ready"] is True


def test_demo_auth_and_protected_admin_routes():
    roles = ["admin", "control_room", "hospital", "officer", "ambulance"]
    tokens = {}
    for role in roles:
        r = client.post(f"/api/auth/demo-login/{role}")
        assert r.status_code == 200, f"Login failed for {role}: {r.text}"
        data = r.json()
        assert "access_token" in data
        tokens[role] = data["access_token"]

    admin_token = tokens["admin"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    r = client.get("/api/admin/pending-users", headers=admin_headers)
    assert r.status_code == 200

    r = client.get("/api/admin/system-stats", headers=admin_headers)
    assert r.status_code == 200

    r = client.get("/api/admin/audit-logs", headers=admin_headers)
    assert r.status_code == 200


def test_operational_apis_and_trip_lifecycle():
    r = client.get("/api/signals")
    assert r.status_code == 200
    signals = r.json()
    assert len(signals) > 0
    sig_id = signals[0]["id"]

    # Override signal
    r = client.post(f"/api/signals/{sig_id}/override", json={"phase": "GREEN"})
    assert r.status_code == 200

    # Reset signal
    r = client.post(f"/api/signals/{sig_id}/reset")
    assert r.status_code == 200

    # Start emergency trip
    r = client.post(
        "/api/trips/start",
        json={"vehicle_id": "veh-101", "destination_hospital_id": "hosp-01", "emergency_type": "TRAUMA"},
    )
    assert r.status_code == 200
    trip_data = r.json()
    trip_id = trip_data["trip_id"]

    # GPS update
    r = client.post(
        f"/api/trips/{trip_id}/gps",
        json={"latitude": 21.1200, "longitude": 79.0700, "speed_kmh": 65.0},
    )
    assert r.status_code == 200

    # Request priority
    r = client.post(f"/api/trips/{trip_id}/request-priority")
    assert r.status_code == 200

    # End trip
    r = client.post(f"/api/trips/{trip_id}/end")
    assert r.status_code == 200


def test_websocket_ping_pong():
    with client.websocket_connect("/ws/live") as ws:
        ws.send_text(json.dumps({"action": "ping"}))
        resp = ws.receive_text()
        data = json.loads(resp)
        assert data.get("event") == "pong"


def test_real_world_routing_engine():
    # 1. Test hospitals list
    r = client.get("/api/hospitals")
    assert r.status_code == 200
    hospitals = r.json()
    assert len(hospitals) >= 5
    gmc = next(h for h in hospitals if "GMC" in h["name"])
    assert gmc["latitude"] > 20.0
    assert gmc["longitude"] > 78.0

    # 2. Test directions endpoint
    r = client.get(
        f"/api/routes/directions?origin_lat=21.1090&origin_lng=79.0645&dest_lat={gmc['latitude']}&dest_lng={gmc['longitude']}"
    )
    assert r.status_code == 200
    route = r.json()
    assert "coordinates" in route
    assert len(route["coordinates"]) >= 2
    assert route["distance_km"] > 0
    assert route["duration_seconds"] > 0

    # 3. Test route calculation endpoint with hospital_id
    r = client.post(
        "/api/routes/calculate",
        json={"origin_lat": 21.1090, "origin_lng": 79.0645, "hospital_id": gmc["id"]},
    )
    assert r.status_code == 200
    calc_route = r.json()
    assert len(calc_route["coordinates"]) >= 2
    assert "corridor_signals" in calc_route
