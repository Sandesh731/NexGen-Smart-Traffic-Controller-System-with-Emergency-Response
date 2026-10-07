import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import List, Set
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


async def background_simulation_loop():
    """Cycles signals periodically and broadcasts updates to all dashboards."""
    logger.info("Starting background signal simulation engine...")
    while True:
        try:
            await asyncio.sleep(2.0)
            db: Session = SessionLocal()
            try:
                signals: List[Signal] = db.query(Signal).all()
                updated_signals = []
                for sig in signals:
                    # If under emergency priority override, stay GREEN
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
                        })
                        continue

                    # Normal automatic cycle
                    sig.phase_seconds_remaining = max(0, (sig.phase_seconds_remaining or 15) - 2)
                    if sig.phase_seconds_remaining <= 0:
                        if sig.current_phase == "GREEN":
                            sig.current_phase = "YELLOW"
                            sig.phase_seconds_remaining = 4
                        elif sig.current_phase == "YELLOW":
                            sig.current_phase = "RED"
                            sig.phase_seconds_remaining = 25
                        else:  # RED
                            sig.current_phase = "GREEN"
                            sig.phase_seconds_remaining = 30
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
                    })

                db.commit()

                # Broadcast to all live connected dashboards
                if updated_signals:
                    await ws_manager.broadcast("signals_tick", {"signals": updated_signals})

            finally:
                db.close()
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("Error in background simulation loop: %s", e)
            await asyncio.sleep(2.0)
