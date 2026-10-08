import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import List, Set, Dict, Any
from fastapi import WebSocket
from sqlalchemy.orm import Session
from .database import SessionLocal, Signal, Trip, AuditEvent

logger = logging.getLogger("nexgen.simulation")


class ConnectionManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        logger.info("WebSocket client connected. Total clients: %d", len(self.active_connections))

    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)
        logger.info("WebSocket client disconnected. Total clients: %d", len(self.active_connections))

    async def broadcast(self, event_type: str, payload: dict):
        if not self.active_connections:
            return
        message = json.dumps({"event": event_type, "timestamp": datetime.now(timezone.utc).isoformat(), "data": payload})
        dead_connections = []
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception:
                dead_connections.append(connection)
        for dead in dead_connections:
            self.active_connections.discard(dead)


ws_manager = ConnectionManager()

# Real-world Field Police Patrol Beat Coordinates (Nagpur Arterial Corridors)
ACTIVE_OFFICER_PATROLS: List[Dict[str, Any]] = [
    {
        "officer_id": "usr-officer-01",
        "officer_name": "Inspector Sachin Patil",
        "badge_number": "NPD-9142",
        "callsign": "EAGLE-1 (Central Corridor)",
        "sector": "Sitabuldi / Wardha Road Arterial",
        "status": "ON_PATROL",
        "speed_kmh": 36.0,
        "heading_deg": 182.0,
        "lat": 21.1458,
        "lng": 79.0825,
        "route_points": [
            [21.1458, 79.0825],
            [21.1405, 79.0810],
            [21.1338, 79.0772],
            [21.1215, 79.0755],
            [21.1305, 79.0960],
            [21.1458, 79.0825],
        ],
        "step_idx": 0,
        "alpha": 0.0,
    },
    {
        "officer_id": "usr-officer-02",
        "officer_name": "Sub-Inspector Priya Sharma",
        "badge_number": "NPD-8821",
        "callsign": "CHETAK-2 (West Arterial)",
        "sector": "Dharampeth / Law College / Shankar Nagar",
        "status": "ON_PATROL",
        "speed_kmh": 40.0,
        "heading_deg": 95.0,
        "lat": 21.1420,
        "lng": 79.0585,
        "route_points": [
            [21.1420, 79.0585],
            [21.1352, 79.0562],
            [21.1345, 79.0565],
            [21.1458, 79.0825],
            [21.1420, 79.0585],
        ],
        "step_idx": 0,
        "alpha": 0.0,
    },
]


def update_officer_patrol_positions():
    """Smoothly updates live patrol GPS positions along real Nagpur beats."""
    for officer in ACTIVE_OFFICER_PATROLS:
        pts = officer["route_points"]
        idx = officer["step_idx"]
        next_idx = (idx + 1) % len(pts)

        p1 = pts[idx]
        p2 = pts[next_idx]

        officer["alpha"] += 0.08
        if officer["alpha"] >= 1.0:
            officer["alpha"] = 0.0
            officer["step_idx"] = next_idx
            p1 = p2
            p2 = pts[(next_idx + 1) % len(pts)]

        a = officer["alpha"]
        officer["lat"] = round(p1[0] + (p2[0] - p1[0]) * a, 6)
        officer["lng"] = round(p1[1] + (p2[1] - p1[1]) * a, 6)
        officer["speed_kmh"] = round(35.0 + (officer["alpha"] * 8.0), 1)


async def background_simulation_loop():
    """Cycles signals periodically with realistic independent timings and broadcasts telemetry."""
    logger.info("Starting background municipal traffic engine...")
    while True:
        try:
            await asyncio.sleep(2.0)
            update_officer_patrol_positions()

            db: Session = SessionLocal()
            try:
                signals: List[Signal] = db.query(Signal).all()
                updated_signals = []
                for sig in signals:
                    # If under emergency priority override, hold GREEN
                    if sig.priority_status == "ACTIVE":
                        sig.current_phase = "GREEN"
                        sig.phase_seconds_remaining = 60
                        updated_signals.append({
                            "id": sig.id,
                            "signal_code": sig.signal_code,
                            "name": sig.name,
                            "phase": sig.current_phase,
                            "seconds_remaining": sig.phase_seconds_remaining,
                            "priority": sig.priority_status,
                            "lat": sig.latitude,
                            "lng": sig.longitude,
                            "cycle_sec": sig.default_cycle_sec,
                        })
                        continue

                    # Realistic diverse cycle timing calculation per intersection
                    cycle = sig.default_cycle_sec or 45
                    yellow_time = 4 if cycle >= 50 else 3
                    green_time = max(18, int(round((cycle - yellow_time) * 0.55)))
                    red_time = max(12, cycle - yellow_time - green_time)

                    # Decrement remaining time in current phase
                    sig.phase_seconds_remaining = max(0, (sig.phase_seconds_remaining or 15) - 2)
                    if sig.phase_seconds_remaining <= 0:
                        if sig.current_phase == "GREEN":
                            sig.current_phase = "YELLOW"
                            sig.phase_seconds_remaining = yellow_time
                        elif sig.current_phase == "YELLOW":
                            sig.current_phase = "RED"
                            sig.phase_seconds_remaining = red_time
                        else:  # RED
                            sig.current_phase = "GREEN"
                            sig.phase_seconds_remaining = green_time

                    sig.updated_at = datetime.now(timezone.utc)
                    updated_signals.append({
                        "id": sig.id,
                        "signal_code": sig.signal_code,
                        "name": sig.name,
                        "phase": sig.current_phase,
                        "seconds_remaining": sig.phase_seconds_remaining,
                        "priority": sig.priority_status,
                        "lat": sig.latitude,
                        "lng": sig.longitude,
                        "cycle_sec": cycle,
                    })

                db.commit()

                # Broadcast live updates to all dashboards (Signals & Moving Patrol Units)
                if updated_signals:
                    await ws_manager.broadcast("signals_tick", {"signals": updated_signals})

                # Broadcast live police patrol GPS updates
                await ws_manager.broadcast("officers_tick", {
                    "officers": [
                        {
                            "officer_id": o["officer_id"],
                            "officer_name": o["officer_name"],
                            "badge_number": o["badge_number"],
                            "callsign": o["callsign"],
                            "sector": o["sector"],
                            "status": o["status"],
                            "lat": o["lat"],
                            "lng": o["lng"],
                            "speed_kmh": o["speed_kmh"],
                        }
                        for o in ACTIVE_OFFICER_PATROLS
                    ]
                })

            finally:
                db.close()
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("Error in background simulation loop: %s", e)
            await asyncio.sleep(2.0)
