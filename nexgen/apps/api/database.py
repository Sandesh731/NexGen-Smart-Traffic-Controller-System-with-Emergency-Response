import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import (
    Column,
    String,
    Float,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nexgen_traffic.db")

# Ensure sqlite thread compatibility
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_utc_now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    role = Column(String(64), nullable=False, index=True)
    organization = Column(String(255), nullable=False)
    badge_number = Column(String(64), nullable=True)
    status = Column(String(32), default="PENDING", index=True)  # PENDING, APPROVED, REJECTED
    rejection_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=get_utc_now)


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), unique=True, nullable=False)
    type = Column(String(64), nullable=False)  # EMS, HOSPITAL, TRAFFIC_OPS, POLICE
    contact_email = Column(String(255), nullable=False)


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    vehicle_code = Column(String(64), unique=True, index=True, nullable=False)
    plate_number = Column(String(64), nullable=False)
    vehicle_type = Column(String(64), default="AMBULANCE")
    organization_id = Column(String(36), nullable=True)
    status = Column(String(32), default="IDLE")  # IDLE, EN_ROUTE, RETURNING


class Hospital(Base):
    __tablename__ = "hospitals"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String(255), nullable=False)
    address = Column(String(255), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    trauma_level = Column(String(32), default="Level 1")
    total_beds = Column(Integer, default=50)
    available_beds = Column(Integer, default=12)
    icu_beds = Column(Integer, default=4)
    status = Column(String(32), default="RECEIVING")


class Signal(Base):
    __tablename__ = "signals"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    signal_code = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    current_phase = Column(String(16), default="RED")  # RED, YELLOW, GREEN
    default_cycle_sec = Column(Integer, default=30)
    phase_seconds_remaining = Column(Integer, default=15)
    priority_status = Column(String(32), default="NORMAL")  # NORMAL, REQUESTED, APPROVED, ACTIVE, RESTORING
    override_by = Column(String(255), nullable=True)
    updated_at = Column(DateTime, default=get_utc_now)


class Trip(Base):
    __tablename__ = "trips"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    trip_code = Column(String(64), unique=True, index=True, nullable=False)
    vehicle_id = Column(String(36), ForeignKey("vehicles.id"), nullable=False)
    driver_user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    emergency_type = Column(String(64), default="TRAUMA")  # CARDIAC, TRAUMA, STROKE, RESPIRATORY, CRITICAL
    destination_hospital_id = Column(String(36), ForeignKey("hospitals.id"), nullable=False)
    status = Column(String(32), default="ACTIVE", index=True)  # ACTIVE, COMPLETED, CANCELLED
    priority_corridor_active = Column(Boolean, default=False)
    start_time = Column(DateTime, default=get_utc_now)
    end_time = Column(DateTime, nullable=True)
    eta_seconds = Column(Integer, default=420)
    distance_km = Column(Float, default=3.8)
    current_lat = Column(Float, nullable=True)
    current_lng = Column(Float, nullable=True)
    speed_kmh = Column(Float, default=55.0)


class GPSPoint(Base):
    __tablename__ = "gps_points"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    trip_id = Column(String(36), ForeignKey("trips.id"), index=True, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    speed_kmh = Column(Float, default=0.0)
    heading_deg = Column(Float, default=0.0)
    accuracy_meters = Column(Float, default=3.0)
    timestamp = Column(DateTime, default=get_utc_now)


class SignalPriorityEvent(Base):
    __tablename__ = "signal_priority_events"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    trip_id = Column(String(36), ForeignKey("trips.id"), nullable=False)
    signal_id = Column(String(36), ForeignKey("signals.id"), nullable=False)
    requested_at = Column(DateTime, default=get_utc_now)
    approved_at = Column(DateTime, nullable=True)
    activated_at = Column(DateTime, nullable=True)
    restored_at = Column(DateTime, nullable=True)
    state = Column(String(32), default="REQUESTED")  # REQUESTED, APPROVED, ACTIVE, PASSED, RESTORED, REJECTED
    operator_id = Column(String(36), nullable=True)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    recipient_role = Column(String(64), nullable=True)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(32), default="INFO")  # INFO, WARNING, CRITICAL
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=get_utc_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    actor = Column(String(255), nullable=False)
    role = Column(String(64), nullable=False)
    action = Column(String(128), nullable=False)
    target_type = Column(String(64), nullable=True)
    target_id = Column(String(64), nullable=True)
    details = Column(Text, nullable=True)
    ip_address = Column(String(64), default="127.0.0.1")
    created_at = Column(DateTime, default=get_utc_now)


class IncidentReport(Base):
    __tablename__ = "incident_reports"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    officer_id = Column(String(36), nullable=True)
    officer_name = Column(String(255), nullable=False)
    intersection = Column(String(255), nullable=False)
    incident_type = Column(String(64), nullable=False)  # ACCIDENT, GRIDLOCK, SIGNAL_FAILURE, HAZARD
    description = Column(Text, nullable=False)
    status = Column(String(32), default="RESOLVING")  # ACTIVE, RESOLVING, CLEARED
    created_at = Column(DateTime, default=get_utc_now)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
