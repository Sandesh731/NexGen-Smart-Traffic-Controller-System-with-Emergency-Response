"""
NexGen Smart Traffic Controller Platform
Operational History & Supabase Data Hub Router
Provides endpoints for cloud data storage, operational history querying, and audit retrieval.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from nexgen.apps.api.auth import get_current_user, require_user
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
    get_db,
)
from nexgen.database.supabase_client import supabase_client
from nexgen.services.supabase_sync import queue_supabase_write, sync_local_to_supabase

router = APIRouter(prefix="/api", tags=["Operational History & Supabase"])


# -----------------------------------------------------------------------------
# Supabase Health & Synchronization Endpoints
# -----------------------------------------------------------------------------
@router.get("/supabase/status")
async def get_supabase_status():
    """
    Returns live connectivity status, latency, operational table counts,
    and cloud sync readiness with Supabase.
    """
    health = await supabase_client.check_health()
    return health


@router.post("/supabase/sync")
async def trigger_supabase_sync(db: Session = Depends(get_db)):
    """
    Triggers an on-demand synchronization of all local operational records
    (trips, audit logs, vehicles, signals, hospitals, incidents) into Supabase.
    """
    result = await sync_local_to_supabase(db)
    return result


# -----------------------------------------------------------------------------
# Historical Trip Logs & Run Archive Endpoints
# -----------------------------------------------------------------------------
@router.get("/history/trips")
async def get_trip_history(
    status: Optional[str] = Query(None, description="Filter by status: ACTIVE, COMPLETED, CANCELLED"),
    emergency_type: Optional[str] = Query(None, description="Filter by type: CARDIAC, TRAUMA, STROKE, etc."),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Retrieves operational trip history.
    Attempts retrieval from Supabase first if online; seamlessly falls back
    to local persistent storage with enriched relational metadata.
    """
    if supabase_client.is_configured:
        cloud_trips = await supabase_client.get_trip_history(
            status=status,
            emergency_type=emergency_type,
            limit=limit,
            offset=offset,
        )
        if cloud_trips:
            return {
                "source": "supabase_cloud",
                "count": len(cloud_trips),
                "trips": cloud_trips,
            }

    # Local fallback query
    query = db.query(Trip)
    if status:
        query = query.filter(Trip.status == status.upper())
    if emergency_type:
        query = query.filter(Trip.emergency_type == emergency_type.upper())

    trips = query.order_by(Trip.start_time.desc()).offset(offset).limit(limit).all()

    enriched_trips = []
    for t in trips:
        veh = db.query(Vehicle).filter(Vehicle.id == t.vehicle_id).first()
        hosp = db.query(Hospital).filter(Hospital.id == t.destination_hospital_id).first()
        gps_count = db.query(GPSPoint).filter(GPSPoint.trip_id == t.id).count()

        # Calculate duration if completed
        duration_sec = None
        if t.end_time and t.start_time:
            duration_sec = int((t.end_time - t.start_time).total_seconds())

        enriched_trips.append({
            "id": t.id,
            "trip_code": t.trip_code,
            "vehicle_code": veh.vehicle_code if veh else "UNKNOWN",
            "hospital_name": hosp.name if hosp else "UNKNOWN",
            "emergency_type": t.emergency_type,
            "status": t.status,
            "priority_corridor_active": t.priority_corridor_active,
            "eta_seconds": t.eta_seconds,
            "distance_km": t.distance_km,
            "current_lat": t.current_lat,
            "current_lng": t.current_lng,
            "speed_kmh": t.speed_kmh,
            "gps_breadcrumbs_count": gps_count,
            "duration_seconds": duration_sec,
            "start_time": t.start_time.isoformat() if t.start_time else None,
            "end_time": t.end_time.isoformat() if t.end_time else None,
        })

    return {
        "source": "local_database",
        "count": len(enriched_trips),
        "trips": enriched_trips,
    }


@router.get("/history/trips/{trip_id}")
async def get_trip_detail(trip_id: str, db: Session = Depends(get_db)):
    """
    Returns full run telemetry, breadcrumbs, and preemption events for a specific trip.
    """
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found.")

    veh = db.query(Vehicle).filter(Vehicle.id == trip.vehicle_id).first()
    hosp = db.query(Hospital).filter(Hospital.id == trip.destination_hospital_id).first()

    # Retrieve breadcrumbs
    gps_points = (
        db.query(GPSPoint)
        .filter(GPSPoint.trip_id == trip_id)
        .order_by(GPSPoint.timestamp.asc())
        .limit(300)
        .all()
    )

    # Retrieve priority events
    priority_events = (
        db.query(SignalPriorityEvent)
        .filter(SignalPriorityEvent.trip_id == trip_id)
        .order_by(SignalPriorityEvent.requested_at.asc())
        .all()
    )

    return {
        "trip": {
            "id": trip.id,
            "trip_code": trip.trip_code,
            "vehicle_code": veh.vehicle_code if veh else "UNKNOWN",
            "hospital_name": hosp.name if hosp else "UNKNOWN",
            "emergency_type": trip.emergency_type,
            "status": trip.status,
            "priority_corridor_active": trip.priority_corridor_active,
            "start_time": trip.start_time.isoformat() if trip.start_time else None,
            "end_time": trip.end_time.isoformat() if trip.end_time else None,
            "speed_kmh": trip.speed_kmh,
            "distance_km": trip.distance_km,
        },
        "breadcrumbs": [
            {
                "latitude": p.latitude,
                "longitude": p.longitude,
                "speed_kmh": p.speed_kmh,
                "heading_deg": p.heading_deg,
                "timestamp": p.timestamp.isoformat() if p.timestamp else None,
            }
            for p in gps_points
        ],
        "priority_events": [
            {
                "signal_id": pe.signal_id,
                "state": pe.state,
                "requested_at": pe.requested_at.isoformat() if pe.requested_at else None,
                "activated_at": pe.activated_at.isoformat() if pe.activated_at else None,
                "restored_at": pe.restored_at.isoformat() if pe.restored_at else None,
            }
            for pe in priority_events
        ],
    }


# -----------------------------------------------------------------------------
# Immutable Audit Logs History Endpoints
# -----------------------------------------------------------------------------
@router.get("/history/audit")
async def get_audit_history(
    actor: Optional[str] = Query(None, description="Search by actor email/name"),
    action: Optional[str] = Query(None, description="Filter by action code: TRIP_STARTED, SIGNAL_OVERRIDE, etc."),
    role: Optional[str] = Query(None, description="Filter by role"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Returns immutable audit logs and security event history.
    """
    if supabase_client.is_configured:
        cloud_audit = await supabase_client.get_audit_history(
            actor=actor,
            action=action,
            role=role,
            limit=limit,
            offset=offset,
        )
        if cloud_audit:
            return {
                "source": "supabase_cloud",
                "count": len(cloud_audit),
                "events": cloud_audit,
            }

    query = db.query(AuditEvent)
    if actor:
        query = query.filter(AuditEvent.actor.ilike(f"%{actor}%"))
    if action:
        query = query.filter(AuditEvent.action == action.upper())
    if role:
        query = query.filter(AuditEvent.role == role.upper())

    logs = query.order_by(AuditEvent.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "source": "local_database",
        "count": len(logs),
        "events": [
            {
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
            for a in logs
        ],
    }


# -----------------------------------------------------------------------------
# Signal Priority Corridor History Endpoints
# -----------------------------------------------------------------------------
@router.get("/history/signals")
async def get_signal_history(
    trip_id: Optional[str] = None,
    signal_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Returns historical signal override and priority events.
    """
    query = db.query(SignalPriorityEvent)
    if trip_id:
        query = query.filter(SignalPriorityEvent.trip_id == trip_id)
    if signal_id:
        query = query.filter(SignalPriorityEvent.signal_id == signal_id)

    events = query.order_by(SignalPriorityEvent.requested_at.desc()).limit(limit).all()
    return [
        {
            "id": e.id,
            "trip_id": e.trip_id,
            "signal_id": e.signal_id,
            "state": e.state,
            "requested_at": e.requested_at.isoformat() if e.requested_at else None,
            "approved_at": e.approved_at.isoformat() if e.approved_at else None,
            "activated_at": e.activated_at.isoformat() if e.activated_at else None,
            "restored_at": e.restored_at.isoformat() if e.restored_at else None,
        }
        for e in events
    ]


# -----------------------------------------------------------------------------
# Field Incident Reports History Endpoints
# -----------------------------------------------------------------------------
@router.get("/history/incidents")
async def get_incident_history(
    status: Optional[str] = Query(None, description="ACTIVE, RESOLVING, CLEARED"),
    incident_type: Optional[str] = Query(None, description="ACCIDENT, GRIDLOCK, SIGNAL_FAILURE, HAZARD"),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Returns field officer incident sitreps and historical status updates.
    """
    query = db.query(IncidentReport)
    if status:
        query = query.filter(IncidentReport.status == status.upper())
    if incident_type:
        query = query.filter(IncidentReport.incident_type == incident_type.upper())

    incidents = query.order_by(IncidentReport.created_at.desc()).limit(limit).all()
    return [
        {
            "id": inc.id,
            "officer_name": inc.officer_name,
            "intersection": inc.intersection,
            "incident_type": inc.incident_type,
            "description": inc.description,
            "status": inc.status,
            "created_at": inc.created_at.isoformat() if inc.created_at else None,
        }
        for inc in incidents
    ]


# -----------------------------------------------------------------------------
# GPS Telemetry Breadcrumbs Endpoints
# -----------------------------------------------------------------------------
@router.get("/history/gps/{trip_id}")
async def get_gps_history(trip_id: str, limit: int = Query(200, ge=1, le=500), db: Session = Depends(get_db)):
    """
    Returns ordered GPS telemetry breadcrumbs for a given trip.
    """
    points = (
        db.query(GPSPoint)
        .filter(GPSPoint.trip_id == trip_id)
        .order_by(GPSPoint.timestamp.asc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": p.id,
            "latitude": p.latitude,
            "longitude": p.longitude,
            "speed_kmh": p.speed_kmh,
            "heading_deg": p.heading_deg,
            "timestamp": p.timestamp.isoformat() if p.timestamp else None,
        }
        for p in points
    ]


# -----------------------------------------------------------------------------
# System-wide Operational Information & KPI Statistics
# -----------------------------------------------------------------------------
@router.get("/history/information")
async def get_system_information(db: Session = Depends(get_db)):
    """
    Returns high-level system information, total historic emergency runs,
    hospital bed capacities, active corridor counts, and cloud sync stats.
    """
    total_trips = db.query(Trip).count()
    completed_trips = db.query(Trip).filter(Trip.status == "COMPLETED").count()
    active_trips = db.query(Trip).filter(Trip.status == "ACTIVE").count()

    total_audits = db.query(AuditEvent).count()
    total_incidents = db.query(IncidentReport).count()
    total_gps = db.query(GPSPoint).count()

    total_beds = sum(h.total_beds for h in db.query(Hospital).all())
    available_beds = sum(h.available_beds for h in db.query(Hospital).all())
    active_corridors = db.query(Signal).filter(Signal.priority_status == "ACTIVE").count()

    supabase_health = await supabase_client.check_health()

    return {
        "platform": "NexGen Smart Traffic Controller Platform",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total_emergency_runs": total_trips,
            "completed_runs": completed_trips,
            "active_runs": active_trips,
            "active_green_corridors": active_corridors,
            "total_audit_events": total_audits,
            "total_field_incidents": total_incidents,
            "total_telemetry_breadcrumbs": total_gps,
            "hospital_bed_capacity": {
                "total": total_beds,
                "available": available_beds,
                "occupancy_rate_pct": round((1 - (available_beds / total_beds)) * 100, 1) if total_beds > 0 else 0,
            },
        },
        "supabase": {
            "configured": supabase_client.is_configured,
            "status": supabase_health.get("status"),
            "connected": supabase_health.get("connected"),
            "latency_ms": supabase_health.get("latency_ms"),
            "last_sync": supabase_health.get("last_sync"),
        },
    }


# -----------------------------------------------------------------------------
# Operational Data Export Endpoint
# -----------------------------------------------------------------------------
@router.get("/history/export")
async def export_operational_data(db: Session = Depends(get_db)):
    """
    Generates a full JSON export bundle of operational data and history for reporting.
    """
    trips = db.query(Trip).all()
    audit_events = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(200).all()
    incidents = db.query(IncidentReport).all()

    return {
        "export_metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "exported_by": "NexGen Operations System",
            "version": "1.0.0",
        },
        "trips": [
            {
                "id": t.id,
                "trip_code": t.trip_code,
                "emergency_type": t.emergency_type,
                "status": t.status,
                "start_time": t.start_time.isoformat() if t.start_time else None,
                "end_time": t.end_time.isoformat() if t.end_time else None,
                "distance_km": t.distance_km,
            }
            for t in trips
        ],
        "incidents": [
            {
                "id": inc.id,
                "intersection": inc.intersection,
                "type": inc.incident_type,
                "description": inc.description,
                "status": inc.status,
                "created_at": inc.created_at.isoformat() if inc.created_at else None,
            }
            for inc in incidents
        ],
        "audit_logs": [
            {
                "id": a.id,
                "actor": a.actor,
                "action": a.action,
                "details": a.details,
                "timestamp": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audit_events
        ],
    }
