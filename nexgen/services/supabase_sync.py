"""
NexGen Smart Traffic Controller Platform
Supabase Operational Data Sync Service
Handles two-way synchronization and background asynchronous dual-store replication.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from nexgen.apps.api.database import (
    AuditEvent,
    GPSPoint,
    Hospital,
    IncidentReport,
    Organization,
    Signal,
    SignalPriorityEvent,
    Trip,
    User,
    Vehicle,
)
from nexgen.database.supabase_client import serialize_for_json, supabase_client

logger = logging.getLogger("nexgen.supabase.sync")

# In-memory background task queue for async dual-store writes
_async_queue: asyncio.Queue = asyncio.Queue()
_worker_task: Optional[asyncio.Task] = None


_circuit_open: bool = False
_circuit_recheck_at: float = 0.0


async def _background_writer_loop():
    """Consumes async write tasks and replicates them to Supabase."""
    global _circuit_open, _circuit_recheck_at
    logger.info("Supabase background synchronization worker started.")
    while True:
        try:
            task = await _async_queue.get()
            action, table, payload = task

            # Circuit breaker: if credentials invalid or host unreachable, do not spam
            now = time.time()
            if _circuit_open and now < _circuit_recheck_at:
                _async_queue.task_done()
                continue

            # Check if health is valid
            health = await supabase_client.check_health()
            if not health.get("connected"):
                _circuit_open = True
                _circuit_recheck_at = now + 30.0  # re-check every 30 seconds
                logger.info("Supabase circuit breaker activated (offline/invalid credentials). Local dual-store preserving records.")
                _async_queue.task_done()
                continue
            else:
                _circuit_open = False

            if action == "insert":
                await supabase_client.insert_record(table, payload)
            elif action == "upsert":
                conflict_col = "id"
                if table == "vehicles":
                    conflict_col = "vehicle_code"
                elif table == "signals":
                    conflict_col = "signal_code"
                elif table == "users":
                    conflict_col = "email"
                await supabase_client.upsert_record(table, payload, on_conflict=conflict_col)
            elif action == "update":
                col, val, data = payload
                await supabase_client.update_record(table, col, val, data)
            _async_queue.task_done()
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.debug(f"Background Supabase write encountered error: {e}")
            await asyncio.sleep(0.5)


def queue_supabase_write(action: str, table: str, payload: Any):
    """Safely enqueues a dual-store write operation for background dispatch."""
    if not supabase_client.is_configured:
        return
    try:
        _async_queue.put_nowait((action, table, serialize_for_json(payload)))
    except Exception as e:
        logger.debug(f"Could not queue Supabase write for {table}: {e}")


def start_supabase_sync_worker():
    global _worker_task
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(_background_writer_loop())


def stop_supabase_sync_worker():
    global _worker_task
    if _worker_task and not _worker_task.done():
        _worker_task.cancel()


async def sync_local_to_supabase(db: Session) -> Dict[str, Any]:
    """
    Performs full push synchronization of local database models into Supabase.
    Returns counts of synchronized records across all tables.
    """
    stats = {
        "organizations": 0,
        "users": 0,
        "vehicles": 0,
        "hospitals": 0,
        "signals": 0,
        "trips": 0,
        "gps_points": 0,
        "signal_priority_events": 0,
        "incident_reports": 0,
        "audit_events": 0,
    }

    if not supabase_client.is_configured:
        return {
            "status": "SKIPPED",
            "message": "Supabase credentials not configured in environment.",
            "synced_records": stats,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # Pre-flight health check to avoid timeouts if cloud cluster is unreachable or auth invalid
    health = await supabase_client.check_health()
    if not health.get("connected"):
        return {
            "status": "STANDBY",
            "message": f"Supabase cloud status is {health.get('status')} ({health.get('message')}). All operational records safely stored in local dual-store.",
            "synced_records": stats,
            "supabase_health": health,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # 1. Sync Hospitals
    hospitals = db.query(Hospital).all()
    for h in hospitals:
        payload = {
            "id": h.id,
            "name": h.name,
            "address": h.address,
            "latitude": h.latitude,
            "longitude": h.longitude,
            "trauma_level": h.trauma_level,
            "total_beds": h.total_beds,
            "available_beds": h.available_beds,
            "icu_beds": h.icu_beds,
            "status": h.status,
        }
        res = await supabase_client.upsert_record("hospitals", payload, on_conflict="id")
        if res:
            stats["hospitals"] += 1

    # 2. Sync Vehicles
    vehicles = db.query(Vehicle).all()
    for v in vehicles:
        payload = {
            "id": v.id,
            "vehicle_code": v.vehicle_code,
            "plate_number": v.plate_number,
            "vehicle_type": v.vehicle_type,
            "organization_id": v.organization_id,
            "status": v.status,
        }
        res = await supabase_client.upsert_record("vehicles", payload, on_conflict="id")
        if res:
            stats["vehicles"] += 1

    # 3. Sync Signals
    signals = db.query(Signal).all()
    for s in signals:
        payload = {
            "id": s.id,
            "signal_code": s.signal_code,
            "name": s.name,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "current_phase": s.current_phase,
            "default_cycle_sec": s.default_cycle_sec,
            "phase_seconds_remaining": s.phase_seconds_remaining,
            "priority_status": s.priority_status,
            "override_by": s.override_by,
        }
        res = await supabase_client.upsert_record("signals", payload, on_conflict="id")
        if res:
            stats["signals"] += 1

    # 4. Sync Trips
    trips = db.query(Trip).all()
    for t in trips:
        payload = {
            "id": t.id,
            "trip_code": t.trip_code,
            "vehicle_id": t.vehicle_id,
            "driver_user_id": t.driver_user_id,
            "emergency_type": t.emergency_type,
            "destination_hospital_id": t.destination_hospital_id,
            "status": t.status,
            "priority_corridor_active": t.priority_corridor_active,
            "start_time": t.start_time.isoformat() if t.start_time else None,
            "end_time": t.end_time.isoformat() if t.end_time else None,
            "eta_seconds": t.eta_seconds,
            "distance_km": t.distance_km,
            "current_lat": t.current_lat,
            "current_lng": t.current_lng,
            "speed_kmh": t.speed_kmh,
        }
        res = await supabase_client.upsert_record("trips", payload, on_conflict="id")
        if res:
            stats["trips"] += 1

    # 5. Sync GPS Points
    gps_points = db.query(GPSPoint).order_by(GPSPoint.timestamp.desc()).limit(150).all()
    for gp in gps_points:
        payload = {
            "id": gp.id,
            "trip_id": gp.trip_id,
            "latitude": gp.latitude,
            "longitude": gp.longitude,
            "speed_kmh": gp.speed_kmh,
            "heading_deg": gp.heading_deg,
            "accuracy_meters": gp.accuracy_meters,
            "timestamp": gp.timestamp.isoformat() if gp.timestamp else None,
        }
        res = await supabase_client.upsert_record("gps_points", payload, on_conflict="id")
        if res:
            stats["gps_points"] += 1

    # 6. Sync Signal Priority Events
    sig_events = db.query(SignalPriorityEvent).all()
    for se in sig_events:
        payload = {
            "id": se.id,
            "trip_id": se.trip_id,
            "signal_id": se.signal_id,
            "requested_at": se.requested_at.isoformat() if se.requested_at else None,
            "approved_at": se.approved_at.isoformat() if se.approved_at else None,
            "activated_at": se.activated_at.isoformat() if se.activated_at else None,
            "restored_at": se.restored_at.isoformat() if se.restored_at else None,
            "state": se.state,
            "operator_id": se.operator_id,
        }
        res = await supabase_client.upsert_record("signal_priority_events", payload, on_conflict="id")
        if res:
            stats["signal_priority_events"] += 1

    # 7. Sync Incident Reports
    incidents = db.query(IncidentReport).all()
    for inc in incidents:
        payload = {
            "id": inc.id,
            "officer_id": inc.officer_id,
            "officer_name": inc.officer_name,
            "intersection": inc.intersection,
            "incident_type": inc.incident_type,
            "description": inc.description,
            "status": inc.status,
            "created_at": inc.created_at.isoformat() if inc.created_at else None,
        }
        res = await supabase_client.upsert_record("incident_reports", payload, on_conflict="id")
        if res:
            stats["incident_reports"] += 1

    # 8. Sync Audit Events
    audit_events = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(100).all()
    for a in audit_events:
        payload = {
            "id": a.id,
            "actor": a.actor,
            "role": a.role,
            "action": a.action,
            "target_type": a.target_type,
            "target_id": a.target_id,
            "details": a.details,
            "ip_address": a.ip_address,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        res = await supabase_client.upsert_record("audit_events", payload, on_conflict="id")
        if res:
            stats["audit_events"] += 1

    supabase_client.last_sync_time = datetime.now(timezone.utc)
    total_synced = sum(stats.values())

    return {
        "status": "SUCCESS" if total_synced > 0 else "COMPLETED",
        "total_records_synced": total_synced,
        "synced_tables": stats,
        "synced_at": supabase_client.last_sync_time.isoformat(),
    }
