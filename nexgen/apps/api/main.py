import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional
from dotenv import load_dotenv

load_dotenv()

import httpx
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .auth import (
    create_access_token,
    decode_access_token,
    get_current_user,
    hash_password,
    record_audit,
    require_roles,
    require_user,
    verify_password,
)
from .database import (
    AuditEvent,
    GPSPoint,
    Hospital,
    IncidentReport,
    Notification,
    Organization,
    Signal,
    SignalPriorityEvent,
    Trip,
    User,
    Vehicle,
    SessionLocal,
    get_db,
    init_db,
)
from .seed_data import seed_database
from .simulation import background_simulation_loop, ws_manager, ACTIVE_OFFICER_PATROLS
from .history_router import router as history_router
from nexgen.services.supabase_sync import (
    start_supabase_sync_worker,
    stop_supabase_sync_worker,
    queue_supabase_write,
)
from nexgen.services.routing import calculate_emergency_route, filter_corridor_signals

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("nexgen.api")

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize DB and Seed data
    init_db()
    db = next(get_db())
    try:
        seed_database(db)
    finally:
        db.close()

    # Start background signal simulator
    sim_task = asyncio.create_task(background_simulation_loop())
    start_supabase_sync_worker()
    logger.info("NexGen API platform & Supabase Sync initialized successfully.")
    yield
    stop_supabase_sync_worker()
    sim_task.cancel()
    try:
        await sim_task
    except asyncio.CancelledError:
        pass


# Initialize DB schema and seed complete municipal dataset on load
init_db()
_startup_db = SessionLocal()
try:
    seed_database(_startup_db)
finally:
    _startup_db.close()


app = FastAPI(
    title="NexGen Smart Traffic Controller Platform",
    description="Emergency Response Coordination, Traffic Signal Simulation & Multi-Role Governance Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(history_router)

# Mount static files
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# -------------------------------------------------------------
# Pydantic Schemas
# -------------------------------------------------------------
class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str
    role: str
    organization: str
    badge_number: Optional[str] = None


class RouteRequest(BaseModel):
    origin_lat: float
    origin_lng: float
    destination_lat: Optional[float] = None
    destination_lng: Optional[float] = None
    hospital_id: Optional[str] = None


class TripStartRequest(BaseModel):
    vehicle_id: str
    destination_hospital_id: str
    emergency_type: str = "TRAUMA"  # CARDIAC, TRAUMA, STROKE, RESPIRATORY, CRITICAL
    origin_lat: Optional[float] = None
    origin_lng: Optional[float] = None


class GPSUpdateRequest(BaseModel):
    latitude: float
    longitude: float
    speed_kmh: float = 60.0
    heading_deg: float = 0.0


class SignalOverrideRequest(BaseModel):
    phase: str = "GREEN"  # RED, YELLOW, GREEN


class CorridorOverrideRequest(BaseModel):
    activate: bool = True
    reason: str = "EMERGENCY_CORRIDOR_WAVE"


class IncidentReportRequest(BaseModel):
    intersection: str
    incident_type: str
    description: str


class ChatRequest(BaseModel):
    message: str


# -------------------------------------------------------------
# Health & Status Endpoints
# -------------------------------------------------------------
@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "NexGen Smart Traffic Controller Platform",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": "production-operational",
        "grid": "Nagpur Municipal Intelligent Traffic & Emergency Response",
    }


@app.get("/ready")
async def ready():
    return {"status": "ok", "ready": True, "environment": os.getenv("APP_ENV", "development")}


# -------------------------------------------------------------
# Authentication Endpoints
# -------------------------------------------------------------
@app.post("/api/auth/login")
async def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.lower()).first()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if user.status != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is in '{user.status}' status. An administrator must approve your registration before login.",
        )

    token = create_access_token({"sub": user.id, "role": user.role, "email": user.email})
    record_audit(db, user.email, user.role, "USER_LOGIN", "USER", user.id, "Successful user login.")

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "organization": user.organization,
            "badge_number": user.badge_number,
        },
    }


@app.post("/api/auth/demo-login/{role}")
async def demo_login(role: str, db: Session = Depends(get_db)):
    """Convenience instant login for testing separate role interfaces."""
    role_map = {
        "admin": "admin@nexgen.gov",
        "control_room": "operator@traffic.gov",
        "hospital": "nurse@generalhospital.org",
        "officer": "officer.davis@metro.police",
        "ambulance": "medic.rodriguez@ems.city",
    }
    email = role_map.get(role.lower())
    if not email:
        raise HTTPException(status_code=400, detail=f"Unknown demo role: {role}. Choose from {list(role_map.keys())}")

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Demo user not found.")

    token = create_access_token({"sub": user.id, "role": user.role, "email": user.email})
    record_audit(db, user.email, user.role, "DEMO_LOGIN", "USER", user.id, f"Demo login switch to {role}")

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "organization": user.organization,
            "badge_number": user.badge_number,
        },
    }


@app.post("/api/auth/register")
async def register(req: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == req.email.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    new_user = User(
        email=req.email.lower(),
        hashed_password=hash_password(req.password),
        full_name=req.full_name,
        role=req.role,
        organization=req.organization,
        badge_number=req.badge_number,
        status="PENDING",
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    record_audit(db, new_user.email, new_user.role, "USER_REGISTRATION", "USER", new_user.id, "New account created in PENDING state.")

    # Notify admin
    await ws_manager.broadcast("user_registered", {
        "user_id": new_user.id,
        "email": new_user.email,
        "full_name": new_user.full_name,
        "role": new_user.role,
        "organization": new_user.organization,
    })

    return {
        "status": "ok",
        "message": "Registration submitted successfully. Your account is PENDING administrator verification.",
        "user_id": new_user.id,
    }


@app.get("/api/auth/me")
async def get_me(user: User = Depends(require_user)):
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "organization": user.organization,
        "badge_number": user.badge_number,
        "status": user.status,
    }


# -------------------------------------------------------------
# Admin Console Endpoints
# -------------------------------------------------------------
@app.get("/api/admin/pending-users")
async def get_pending_users(
    user: User = Depends(require_roles("SYSTEM_ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    pending = db.query(User).filter(User.status == "PENDING").all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "organization": u.organization,
            "badge_number": u.badge_number,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in pending
    ]


@app.post("/api/admin/users/{user_id}/approve")
async def approve_user(
    user_id: str,
    user: User = Depends(require_roles("SYSTEM_ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    target.status = "APPROVED"
    target.rejection_reason = None
    db.commit()

    record_audit(db, user.email, user.role, "USER_APPROVED", "USER", target.id, f"Approved registration for {target.email}")
    await ws_manager.broadcast("user_approved", {"user_id": target.id, "email": target.email})

    return {"status": "ok", "message": f"User {target.email} approved."}


@app.post("/api/admin/users/{user_id}/reject")
async def reject_user(
    user_id: str,
    reason: str = Query(..., min_length=3),
    user: User = Depends(require_roles("SYSTEM_ADMINISTRATOR")),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    target.status = "REJECTED"
    target.rejection_reason = reason
    db.commit()

    record_audit(db, user.email, user.role, "USER_REJECTED", "USER", target.id, f"Rejected {target.email}: {reason}")
    return {"status": "ok", "message": f"User {target.email} rejected."}


@app.get("/api/admin/audit-logs")
async def get_audit_logs(
    user: User = Depends(require_roles("SYSTEM_ADMINISTRATOR")),
    limit: int = 50,
    db: Session = Depends(get_db),
):
    logs = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit).all()
    return [
        {
            "id": log.id,
            "actor": log.actor,
            "role": log.role,
            "action": log.action,
            "target_type": log.target_type,
            "target_id": log.target_id,
            "details": log.details,
            "ip_address": log.ip_address,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in logs
    ]


@app.get("/api/admin/system-stats")
async def get_system_stats(
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    users_count = db.query(User).count()
    pending_count = db.query(User).filter(User.status == "PENDING").count()
    active_trips_count = db.query(Trip).filter(Trip.status == "ACTIVE").count()
    signals_count = db.query(Signal).count()
    active_corridors_count = db.query(Signal).filter(Signal.priority_status == "ACTIVE").count()
    vehicles_count = db.query(Vehicle).count()
    hospitals_count = db.query(Hospital).count()

    return {
        "users_count": users_count,
        "pending_users_count": pending_count,
        "active_trips_count": active_trips_count,
        "signals_count": signals_count,
        "active_corridors_count": active_corridors_count,
        "vehicles_count": vehicles_count,
        "hospitals_count": hospitals_count,
        "system_health": "OPTIMAL",
        "simulator_status": "RUNNING",
    }


@app.post("/api/admin/reset-simulation")
async def reset_simulation(
    user: User = Depends(require_roles("SYSTEM_ADMINISTRATOR", "TRAFFIC_CONTROL_OPERATOR")),
    db: Session = Depends(get_db),
):
    # Reset all signals to normal
    signals = db.query(Signal).all()
    for sig in signals:
        sig.priority_status = "NORMAL"
        sig.override_by = None
        sig.current_phase = "GREEN" if "42nd" in sig.name else "RED"
        sig.phase_seconds_remaining = 20

    # Reset active trips
    trips = db.query(Trip).filter(Trip.status == "ACTIVE").all()
    for t in trips:
        t.status = "COMPLETED"
        t.priority_corridor_active = False

    # Reset vehicles
    vehicles = db.query(Vehicle).all()
    for v in vehicles:
        v.status = "IDLE"

    db.commit()
    record_audit(db, user.email, user.role, "RESET_SIMULATION", "SYSTEM", "all", "Reset city grid simulation.")

    await ws_manager.broadcast("simulation_reset", {"message": "All signals and corridors restored to baseline."})
    return {"status": "ok", "message": "Simulation reset successfully."}


@app.get("/api/admin/directory")
async def get_admin_directory(
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    users = db.query(User).all()
    hospitals = db.query(Hospital).all()
    signals = db.query(Signal).all()
    vehicles = db.query(Vehicle).all()
    trips = db.query(Trip).order_by(Trip.start_time.desc()).limit(20).all()

    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "organization": u.organization,
                "badge_number": u.badge_number,
                "status": u.status,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ],
        "hospitals": [
            {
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
            for h in hospitals
        ],
        "signals": [
            {
                "id": s.id,
                "signal_code": s.signal_code,
                "name": s.name,
                "latitude": s.latitude,
                "longitude": s.longitude,
                "current_phase": s.current_phase,
                "cycle_sec": s.default_cycle_sec,
                "phase_seconds_remaining": s.phase_seconds_remaining,
                "priority_status": s.priority_status,
                "override_by": s.override_by,
            }
            for s in signals
        ],
        "officers": [
            {
                "officer_id": o["officer_id"],
                "officer_name": o["officer_name"],
                "badge_number": o["badge_number"],
                "callsign": o["callsign"],
                "sector": o["sector"],
                "status": o["status"],
                "latitude": o["lat"],
                "longitude": o["lng"],
                "speed_kmh": o["speed_kmh"],
            }
            for o in ACTIVE_OFFICER_PATROLS
        ],
        "vehicles": [
            {
                "id": v.id,
                "vehicle_code": v.vehicle_code,
                "plate_number": v.plate_number,
                "vehicle_type": v.vehicle_type,
                "status": v.status,
            }
            for v in vehicles
        ],
        "trips": [
            {
                "id": t.id,
                "trip_code": t.trip_code,
                "vehicle_id": t.vehicle_id,
                "emergency_type": t.emergency_type,
                "destination_hospital_id": t.destination_hospital_id,
                "status": t.status,
                "priority_corridor_active": t.priority_corridor_active,
                "eta_seconds": t.eta_seconds,
                "distance_km": t.distance_km,
                "current_lat": t.current_lat,
                "current_lng": t.current_lng,
                "speed_kmh": t.speed_kmh,
                "start_time": t.start_time.isoformat() if t.start_time else None,
            }
            for t in trips
        ],
    }


# -------------------------------------------------------------
# Ambulance & Trip Endpoints
# -------------------------------------------------------------
@app.get("/api/trips")
async def list_trips(db: Session = Depends(get_db)):
    trips = db.query(Trip).order_by(Trip.start_time.desc()).limit(20).all()
    res = []
    for t in trips:
        veh = db.query(Vehicle).filter(Vehicle.id == t.vehicle_id).first()
        hosp = db.query(Hospital).filter(Hospital.id == t.destination_hospital_id).first()
        res.append({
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
            "start_time": t.start_time.isoformat() if t.start_time else None,
        })
    return res


@app.get("/api/hospitals")
async def get_all_hospitals(db: Session = Depends(get_db)):
    hospitals = db.query(Hospital).all()
    return [
        {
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
        for h in hospitals
    ]


@app.post("/api/routes/calculate")
async def calculate_route_endpoint(req: RouteRequest, db: Session = Depends(get_db)):
    dest_lat = req.destination_lat
    dest_lng = req.destination_lng

    if req.hospital_id:
        hosp = db.query(Hospital).filter(Hospital.id == req.hospital_id).first()
        if hosp:
            dest_lat = hosp.latitude
            dest_lng = hosp.longitude

    if dest_lat is None or dest_lng is None:
        raise HTTPException(status_code=400, detail="Destination coordinates or hospital_id required.")

    route = await calculate_emergency_route(req.origin_lat, req.origin_lng, dest_lat, dest_lng)
    all_signals = db.query(Signal).all()
    corridor_sigs = filter_corridor_signals(route["coordinates"], all_signals)
    route["corridor_signals"] = corridor_sigs
    return route


@app.get("/api/routes/directions")
async def get_route_directions(
    origin_lat: float = Query(...),
    origin_lng: float = Query(...),
    dest_lat: Optional[float] = Query(None),
    dest_lng: Optional[float] = Query(None),
    hospital_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    if hospital_id:
        hosp = db.query(Hospital).filter(Hospital.id == hospital_id).first()
        if hosp:
            dest_lat = hosp.latitude
            dest_lng = hosp.longitude

    if dest_lat is None or dest_lng is None:
        raise HTTPException(status_code=400, detail="Destination coordinates or hospital_id required.")

    route = await calculate_emergency_route(origin_lat, origin_lng, dest_lat, dest_lng)
    all_signals = db.query(Signal).all()
    corridor_sigs = filter_corridor_signals(route["coordinates"], all_signals)
    route["corridor_signals"] = corridor_sigs
    return route


@app.post("/api/trips/start")
async def start_trip(
    req: TripStartRequest,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    veh = db.query(Vehicle).filter(Vehicle.id == req.vehicle_id).first()
    if not veh:
        veh = db.query(Vehicle).first()
    hosp = db.query(Hospital).filter(Hospital.id == req.destination_hospital_id).first()
    if not hosp:
        hosp = db.query(Hospital).first()

    code = f"TRIP-{datetime.now().strftime('%H%M%S')}"
    start_lat = req.origin_lat if req.origin_lat is not None else 21.1090
    start_lng = req.origin_lng if req.origin_lng is not None else 79.0645

    # Compute real road route from origin to destination hospital
    route_data = await calculate_emergency_route(start_lat, start_lng, hosp.latitude, hosp.longitude)
    real_distance_km = route_data.get("distance_km", 3.5)
    real_eta_seconds = route_data.get("duration_seconds", 360)
    route_coordinates = route_data.get("coordinates", [])
    route_steps = route_data.get("steps", [])

    trip = Trip(
        trip_code=code,
        vehicle_id=veh.id,
        driver_user_id=user.id if user else None,
        emergency_type=req.emergency_type,
        destination_hospital_id=hosp.id,
        status="ACTIVE",
        priority_corridor_active=True,
        eta_seconds=real_eta_seconds,
        distance_km=real_distance_km,
        current_lat=start_lat,
        current_lng=start_lng,
        speed_kmh=58.0,
    )
    veh.status = "EN_ROUTE"
    db.add(trip)
    db.commit()
    db.refresh(trip)

    # Automatically activate green wave preemption along corridor signals
    all_signals = db.query(Signal).all()
    corridor_sigs = filter_corridor_signals(route_coordinates, all_signals, max_distance_meters=450.0)
    corridor_sig_ids = {s["id"] for s in corridor_sigs}
    targets = [s for s in all_signals if s.id in corridor_sig_ids] if corridor_sig_ids else all_signals

    for sig in targets:
        sig.priority_status = "ACTIVE"
        sig.current_phase = "GREEN"
        sig.phase_seconds_remaining = 60
        sig.override_by = f"AMBULANCE {veh.vehicle_code}"
    db.commit()

    record_audit(
        db,
        user.email if user else "AMBULANCE",
        user.role if user else "EMERGENCY_VEHICLE_USER",
        "TRIP_STARTED",
        "TRIP",
        trip.id,
        f"Trip {code} started. Emergency Type: {req.emergency_type}, Dest: {hosp.name}. Route distance: {real_distance_km}km via {route_data.get('provider')}.",
    )

    # Queue cloud sync to Supabase
    queue_supabase_write("insert", "trips", {
        "id": trip.id,
        "trip_code": code,
        "vehicle_id": veh.id,
        "driver_user_id": user.id if user else None,
        "emergency_type": req.emergency_type,
        "destination_hospital_id": hosp.id,
        "status": "ACTIVE",
        "priority_corridor_active": True,
        "start_time": trip.start_time.isoformat() if trip.start_time else None,
        "eta_seconds": trip.eta_seconds,
        "distance_km": trip.distance_km,
        "current_lat": start_lat,
        "current_lng": start_lng,
        "speed_kmh": trip.speed_kmh,
    })

    # Broadcast to all connected operations dashboards
    await ws_manager.broadcast("trip_started", {
        "trip_id": trip.id,
        "trip_code": code,
        "vehicle_code": veh.vehicle_code,
        "hospital_name": hosp.name,
        "emergency_type": req.emergency_type,
        "eta_seconds": trip.eta_seconds,
        "distance_km": trip.distance_km,
        "current_lat": start_lat,
        "current_lng": start_lng,
        "route_coordinates": route_coordinates,
        "corridor_signals": [s.signal_code for s in targets],
    })

    return {
        "status": "ok",
        "trip_id": trip.id,
        "trip_code": code,
        "vehicle_code": veh.vehicle_code,
        "hospital_name": hosp.name,
        "distance_km": trip.distance_km,
        "eta_seconds": trip.eta_seconds,
        "route_coordinates": route_coordinates,
        "route_steps": route_steps,
        "routing_provider": route_data.get("provider", "OSRM"),
        "corridor_signals": [s.signal_code for s in targets],
    }


@app.post("/api/trips/{trip_id}/gps")
async def update_gps(
    trip_id: str,
    req: GPSUpdateRequest,
    db: Session = Depends(get_db),
):
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip or trip.status != "ACTIVE":
        raise HTTPException(status_code=404, detail="Active trip not found.")

    trip.current_lat = req.latitude
    trip.current_lng = req.longitude
    trip.speed_kmh = req.speed_kmh

    # Approximate progress decrease
    trip.eta_seconds = max(10, trip.eta_seconds - 5)
    trip.distance_km = max(0.1, round(trip.distance_km - 0.05, 2))

    point = GPSPoint(
        trip_id=trip.id,
        latitude=req.latitude,
        longitude=req.longitude,
        speed_kmh=req.speed_kmh,
        heading_deg=req.heading_deg,
    )
    db.add(point)
    db.commit()

    # Queue GPS breadcrumb and trip telemetry to Supabase
    queue_supabase_write("insert", "gps_points", {
        "id": point.id,
        "trip_id": trip.id,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "speed_kmh": req.speed_kmh,
        "heading_deg": req.heading_deg,
        "timestamp": point.timestamp.isoformat() if point.timestamp else None,
    })
    queue_supabase_write("update", "trips", ("id", trip.id, {
        "current_lat": req.latitude,
        "current_lng": req.longitude,
        "speed_kmh": req.speed_kmh,
        "eta_seconds": trip.eta_seconds,
        "distance_km": trip.distance_km,
    }))

    await ws_manager.broadcast("gps_update", {
        "trip_id": trip.id,
        "trip_code": trip.trip_code,
        "latitude": req.latitude,
        "longitude": req.longitude,
        "speed_kmh": req.speed_kmh,
        "eta_seconds": trip.eta_seconds,
        "distance_km": trip.distance_km,
    })

    return {"status": "ok", "eta_seconds": trip.eta_seconds, "distance_km": trip.distance_km}


@app.post("/api/trips/{trip_id}/request-priority")
async def request_corridor_priority(
    trip_id: str,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found.")

    trip.priority_corridor_active = True
    signals = db.query(Signal).all()
    for sig in signals:
        sig.priority_status = "ACTIVE"
        sig.current_phase = "GREEN"
        sig.phase_seconds_remaining = 60
        sig.override_by = f"AMBULANCE CORRIDOR WAVE ({trip.trip_code})"

    db.commit()
    record_audit(
        db,
        user.email if user else "AMBULANCE",
        user.role if user else "EMERGENCY_VEHICLE_USER",
        "PRIORITY_CORRIDOR_REQUESTED",
        "TRIP",
        trip.id,
        f"Emergency priority green wave requested for corridor.",
    )

    await ws_manager.broadcast("priority_corridor_active", {
        "trip_id": trip.id,
        "trip_code": trip.trip_code,
        "status": "ACTIVE",
    })

    return {"status": "ok", "message": "Emergency priority corridor activated across all signals."}


@app.post("/api/trips/{trip_id}/end")
async def end_trip(
    trip_id: str,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found.")

    trip.status = "COMPLETED"
    trip.priority_corridor_active = False
    trip.end_time = datetime.now(timezone.utc)
    trip.eta_seconds = 0
    trip.distance_km = 0.0

    veh = db.query(Vehicle).filter(Vehicle.id == trip.vehicle_id).first()
    if veh:
        veh.status = "IDLE"

    # Restore signals to normal
    signals = db.query(Signal).all()
    for sig in signals:
        sig.priority_status = "NORMAL"
        sig.override_by = None
    db.commit()

    record_audit(
        db,
        user.email if user else "AMBULANCE",
        user.role if user else "EMERGENCY_VEHICLE_USER",
        "TRIP_COMPLETED",
        "TRIP",
        trip.id,
        f"Trip {trip.trip_code} safely arrived at destination hospital. Priority corridor restored.",
    )

    # Queue trip completion to Supabase
    queue_supabase_write("update", "trips", ("id", trip.id, {
        "status": "COMPLETED",
        "priority_corridor_active": False,
        "end_time": trip.end_time.isoformat() if trip.end_time else None,
        "eta_seconds": 0,
        "distance_km": 0.0,
    }))

    await ws_manager.broadcast("trip_ended", {
        "trip_id": trip.id,
        "trip_code": trip.trip_code,
        "status": "COMPLETED",
    })

    return {"status": "ok", "message": f"Trip {trip.trip_code} completed. Patient arrived."}


# -------------------------------------------------------------
# Traffic Signals & Control Room Endpoints
# -------------------------------------------------------------
@app.get("/api/signals")
async def list_signals(db: Session = Depends(get_db)):
    signals = db.query(Signal).all()
    return [
        {
            "id": s.id,
            "signal_code": s.signal_code,
            "name": s.name,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "current_phase": s.current_phase,
            "phase_seconds_remaining": s.phase_seconds_remaining,
            "priority_status": s.priority_status,
            "override_by": s.override_by,
        }
        for s in signals
    ]


@app.post("/api/signals/{signal_id}/override")
async def override_signal(
    signal_id: str,
    req: SignalOverrideRequest,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sig = db.query(Signal).filter(Signal.id == signal_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Signal not found.")

    sig.current_phase = req.phase.upper()
    sig.priority_status = "ACTIVE" if req.phase.upper() == "GREEN" else "HOLD"
    sig.override_by = user.email if user else "OPERATOR"
    sig.phase_seconds_remaining = 60
    db.commit()

    record_audit(
        db,
        user.email if user else "OPERATOR",
        user.role if user else "TRAFFIC_CONTROL_OPERATOR",
        "SIGNAL_OVERRIDE",
        "SIGNAL",
        sig.id,
        f"Manual phase override to {req.phase} at {sig.name}",
    )

    await ws_manager.broadcast("signal_override", {
        "signal_id": sig.id,
        "name": sig.name,
        "phase": sig.current_phase,
        "priority": sig.priority_status,
    })

    return {"status": "ok", "signal_id": sig.id, "current_phase": sig.current_phase}


@app.post("/api/signals/{signal_id}/reset")
async def reset_signal(
    signal_id: str,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sig = db.query(Signal).filter(Signal.id == signal_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Signal not found.")

    sig.priority_status = "NORMAL"
    sig.override_by = None
    sig.phase_seconds_remaining = 15
    db.commit()

    record_audit(
        db,
        user.email if user else "OPERATOR",
        user.role if user else "TRAFFIC_CONTROL_OPERATOR",
        "SIGNAL_RESET",
        "SIGNAL",
        sig.id,
        f"Reset {sig.name} to automatic timing cycle.",
    )

    return {"status": "ok", "message": f"{sig.name} restored to automatic timing."}


@app.post("/api/signals/corridor-override")
async def corridor_override(
    req: CorridorOverrideRequest,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    signals = db.query(Signal).all()
    for sig in signals:
        if req.activate:
            sig.priority_status = "ACTIVE"
            sig.current_phase = "GREEN"
            sig.phase_seconds_remaining = 60
            sig.override_by = user.email if user else "TMC_COMMAND"
        else:
            sig.priority_status = "NORMAL"
            sig.override_by = None
            sig.phase_seconds_remaining = 15
    db.commit()

    action = "CORRIDOR_FORCE_GREEN" if req.activate else "CORRIDOR_RESET"
    record_audit(
        db,
        user.email if user else "OPERATOR",
        user.role if user else "TRAFFIC_CONTROL_OPERATOR",
        action,
        "CORRIDOR",
        "all_corridor",
        f"Corridor override: {req.reason}",
    )

    await ws_manager.broadcast("corridor_update", {
        "active": req.activate,
        "reason": req.reason,
    })

    return {"status": "ok", "corridor_active": req.activate}


# -------------------------------------------------------------
# Hospital Endpoints
# -------------------------------------------------------------
@app.get("/api/hospital/incoming")
async def get_incoming_ambulances(db: Session = Depends(get_db)):
    active_trips = db.query(Trip).filter(Trip.status == "ACTIVE").all()
    res = []
    for t in active_trips:
        veh = db.query(Vehicle).filter(Vehicle.id == t.vehicle_id).first()
        hosp = db.query(Hospital).filter(Hospital.id == t.destination_hospital_id).first()
        res.append({
            "trip_id": t.id,
            "trip_code": t.trip_code,
            "vehicle_code": veh.vehicle_code if veh else "MEDIC-1",
            "emergency_type": t.emergency_type,
            "hospital_name": hosp.name if hosp else "General Hospital",
            "eta_seconds": t.eta_seconds,
            "distance_km": t.distance_km,
            "speed_kmh": t.speed_kmh,
            "triage_color": "RED" if t.emergency_type in ["CARDIAC", "TRAUMA", "CRITICAL"] else "YELLOW",
            "start_time": t.start_time.isoformat() if t.start_time else None,
        })
    return res


@app.post("/api/hospital/acknowledge/{trip_id}")
async def acknowledge_ambulance(
    trip_id: str,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = db.query(Trip).filter(Trip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found.")

    record_audit(
        db,
        user.email if user else "ER_NURSE",
        user.role if user else "HOSPITAL_STAFF",
        "AMBULANCE_ACKNOWLEDGED",
        "TRIP",
        trip.id,
        f"Hospital ER acknowledged incoming ambulance {trip.trip_code}. Trauma bay prepped.",
    )

    await ws_manager.broadcast("hospital_acknowledged", {
        "trip_id": trip.id,
        "trip_code": trip.trip_code,
        "message": "Trauma Team Prepped and Ready for Patient Arrival",
    })

    return {"status": "ok", "message": "Incoming ambulance acknowledged. Team deployed."}


@app.get("/api/hospital/beds")
async def get_hospital_beds(db: Session = Depends(get_db)):
    hospitals = db.query(Hospital).all()
    return [
        {
            "id": h.id,
            "name": h.name,
            "trauma_level": h.trauma_level,
            "total_beds": h.total_beds,
            "available_beds": h.available_beds,
            "icu_beds": h.icu_beds,
            "status": h.status,
        }
        for h in hospitals
    ]


class HospitalBedUpdateRequest(BaseModel):
    available_beds: Optional[int] = None
    icu_beds: Optional[int] = None
    status: Optional[str] = None


@app.put("/api/hospitals/{hospital_id}")
async def update_hospital_beds(
    hospital_id: str,
    req: HospitalBedUpdateRequest,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    h = db.query(Hospital).filter(Hospital.id == hospital_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Hospital facility not found.")
    if req.available_beds is not None:
        h.available_beds = req.available_beds
    if req.icu_beds is not None:
        h.icu_beds = req.icu_beds
    if req.status is not None:
        h.status = req.status
    db.commit()

    record_audit(
        db,
        user.email if user else "HOSPITAL_STAFF",
        user.role if user else "HOSPITAL_STAFF",
        "HOSPITAL_BEDS_UPDATED",
        "HOSPITAL",
        h.id,
        f"Updated {h.name}: Available Beds={h.available_beds}, ICU={h.icu_beds}, Status={h.status}",
    )
    return {"status": "ok", "hospital": h.name, "available_beds": h.available_beds, "status": h.status}


# -------------------------------------------------------------
# Field Officer Endpoints
# -------------------------------------------------------------
@app.get("/api/officer/signals")
async def get_officer_signals(db: Session = Depends(get_db)):
    signals = db.query(Signal).all()
    return [
        {
            "id": s.id,
            "signal_code": s.signal_code,
            "name": s.name,
            "current_phase": s.current_phase,
            "priority_status": s.priority_status,
            "distance_meters": 120 + (int(s.id[-1]) * 150) if s.id[-1].isdigit() else 250,
        }
        for s in signals
    ]


@app.post("/api/officer/incidents")
async def report_incident(
    req: IncidentReportRequest,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    incident = IncidentReport(
        officer_id=user.id if user else None,
        officer_name=user.full_name if user else "Officer Davis",
        intersection=req.intersection,
        incident_type=req.incident_type,
        description=req.description,
        status="ACTIVE",
    )
    db.add(incident)
    db.commit()

    record_audit(
        db,
        user.email if user else "OFFICER",
        user.role if user else "FIELD_OFFICER",
        "INCIDENT_REPORTED",
        "INCIDENT",
        incident.id,
        f"{req.incident_type} reported at {req.intersection}: {req.description}",
    )

    # Queue incident report to Supabase
    queue_supabase_write("insert", "incident_reports", {
        "id": incident.id,
        "officer_id": incident.officer_id,
        "officer_name": incident.officer_name,
        "intersection": incident.intersection,
        "incident_type": incident.incident_type,
        "description": incident.description,
        "status": incident.status,
        "created_at": incident.created_at.isoformat() if incident.created_at else None,
    })

    await ws_manager.broadcast("incident_reported", {
        "id": incident.id,
        "intersection": incident.intersection,
        "incident_type": incident.incident_type,
        "description": incident.description,
        "officer": incident.officer_name,
    })

    return {"status": "ok", "message": "Incident logged and broadcasted to Control Room."}


@app.get("/api/officer/incidents")
async def list_incidents(db: Session = Depends(get_db)):
    incidents = db.query(IncidentReport).order_by(IncidentReport.created_at.desc()).limit(20).all()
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


@app.get("/api/officers")
@app.get("/api/officer/location")
async def get_officer_locations():
    return [
        {
            "officer_id": o["officer_id"],
            "officer_name": o["officer_name"],
            "badge_number": o["badge_number"],
            "callsign": o["callsign"],
            "sector": o["sector"],
            "status": o["status"],
            "latitude": o["lat"],
            "longitude": o["lng"],
            "speed_kmh": o["speed_kmh"],
            "heading_deg": o.get("heading_deg", 180.0),
        }
        for o in ACTIVE_OFFICER_PATROLS
    ]


@app.post("/api/officer/gps")
async def update_officer_gps(
    req: GPSUpdateRequest,
    user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target = ACTIVE_OFFICER_PATROLS[0]
    target["lat"] = req.latitude
    target["lng"] = req.longitude
    target["speed_kmh"] = req.speed_kmh
    target["heading_deg"] = req.heading_deg

    record_audit(
        db,
        user.email if user else "OFFICER",
        user.role if user else "FIELD_OFFICER",
        "OFFICER_GPS_BEACON",
        "OFFICER",
        target["officer_id"],
        f"Patrol GPS beacon: lat={req.latitude:.5f}, lng={req.longitude:.5f}, speed={req.speed_kmh}km/h",
    )

    await ws_manager.broadcast("officer_gps_update", {
        "officer_id": target["officer_id"],
        "officer_name": target["officer_name"],
        "latitude": req.latitude,
        "longitude": req.longitude,
        "speed_kmh": req.speed_kmh,
        "heading_deg": req.heading_deg,
    })

    return {"status": "ok", "message": "Patrol GPS registered."}


# -------------------------------------------------------------
# AI Safety Coordinator Agent Chat Endpoint
# -------------------------------------------------------------
@app.post("/api/agent/chat")
@app.post("/chat")
async def agent_chat(req: ChatRequest):
    """
    Simulation-first safety coordination assistant.
    Attempts local Ollama model if reachable, otherwise returns verified safety advisory.
    """
    base_url = os.getenv("OPENAI_BASE_URL", "http://localhost:11434/v1")
    model = os.getenv("OPENAI_MODEL", "llama3.2")
    user_prompt = req.message

    # Safety system instructions
    system_instruction = (
        "You are the NexGen Traffic Safety Coordinator. You operate in a simulation-only emergency "
        "coordination platform. You NEVER claim to control real public traffic lights. All integrations "
        "require formal external approval, operator approval, and fail-safe behavior. Keep answers concise."
    )

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.4,
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                reply = data["choices"][0]["message"]["content"]
                return {"response": reply, "mode": "local-model", "model": model}
    except Exception:
        pass

    # Simulation-safe verified fallback
    reply = (
        "NexGen is operating in simulation-only mode for emergency response coordination. "
        "The signal simulator manages simulated priority green corridors, audit logging, "
        "and operator approvals without controlling live public signals."
    )
    return {"response": reply, "mode": "simulation-safe", "model": "rule-based-guard"}


# -------------------------------------------------------------
# WebSocket Real-Time Channel
# -------------------------------------------------------------
@app.websocket("/ws/live")
async def websocket_live_channel(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            # Echo or handle incoming client ping
            try:
                payload = json.loads(data)
                if payload.get("action") == "ping":
                    await websocket.send_text(json.dumps({"event": "pong"}))
            except Exception:
                pass
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)


# -------------------------------------------------------------
# HTML Frontend Page Routes
# -------------------------------------------------------------
def serve_html(filename: str):
    path = STATIC_DIR / filename
    if path.exists():
        return FileResponse(str(path))
    raise HTTPException(status_code=404, detail=f"File {filename} not found.")


@app.get("/")
@app.get("/index.html")
async def get_index():
    return serve_html("index.html")


@app.get("/login")
@app.get("/login.html")
@app.get("/auth/login")
async def get_login():
    return serve_html("login.html")


@app.get("/register")
@app.get("/register.html")
@app.get("/auth/register")
async def get_register():
    return serve_html("register.html")


@app.get("/ambulance")
@app.get("/ambulance.html")
async def get_ambulance():
    return serve_html("ambulance.html")


@app.get("/hospital")
@app.get("/hospital.html")
async def get_hospital():
    return serve_html("hospital.html")


@app.get("/control-room")
@app.get("/control_room")
@app.get("/control-room.html")
@app.get("/control_room.html")
async def get_control_room():
    return serve_html("control_room.html")


@app.get("/officer")
@app.get("/officer.html")
async def get_officer():
    return serve_html("officer.html")


@app.get("/admin")
@app.get("/admin.html")
async def get_admin():
    return serve_html("admin.html")
