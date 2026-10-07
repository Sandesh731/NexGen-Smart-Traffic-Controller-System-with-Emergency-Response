-- ==============================================================================
-- NexGen Smart Traffic Controller Platform
-- Supabase Database Operational Setup & Schema Migration
-- ==============================================================================

-- 1. Enable Required PostgreSQL Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 2. Organizations Table
CREATE TABLE IF NOT EXISTS public.organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL UNIQUE,
    type VARCHAR(64) NOT NULL, -- EMS, HOSPITAL, TRAFFIC_OPS, POLICE
    contact_email VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 3. Users Table (Aligned with platform RBAC)
CREATE TABLE IF NOT EXISTS public.users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(64) NOT NULL, -- EMERGENCY_VEHICLE_USER, HOSPITAL_STAFF, TRAFFIC_CONTROL_OPERATOR, FIELD_OFFICER, SYSTEM_ADMINISTRATOR
    organization VARCHAR(255) NOT NULL,
    badge_number VARCHAR(64),
    status VARCHAR(32) DEFAULT 'PENDING' NOT NULL, -- PENDING, APPROVED, REJECTED
    rejection_reason TEXT,
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 4. Vehicles Table
CREATE TABLE IF NOT EXISTS public.vehicles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_code VARCHAR(64) NOT NULL UNIQUE,
    plate_number VARCHAR(64) NOT NULL,
    vehicle_type VARCHAR(64) DEFAULT 'AMBULANCE' NOT NULL,
    organization_id VARCHAR(64),
    status VARCHAR(32) DEFAULT 'IDLE' NOT NULL, -- IDLE, EN_ROUTE, RETURNING
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 5. Hospitals Table
CREATE TABLE IF NOT EXISTS public.hospitals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    address VARCHAR(255) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    trauma_level VARCHAR(32) DEFAULT 'Level 1' NOT NULL,
    total_beds INTEGER DEFAULT 50 NOT NULL,
    available_beds INTEGER DEFAULT 12 NOT NULL,
    icu_beds INTEGER DEFAULT 4 NOT NULL,
    status VARCHAR(32) DEFAULT 'RECEIVING' NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 6. Traffic Signals Table
CREATE TABLE IF NOT EXISTS public.signals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    signal_code VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    current_phase VARCHAR(16) DEFAULT 'RED' NOT NULL, -- RED, YELLOW, GREEN
    default_cycle_sec INTEGER DEFAULT 30 NOT NULL,
    phase_seconds_remaining INTEGER DEFAULT 15 NOT NULL,
    priority_status VARCHAR(32) DEFAULT 'NORMAL' NOT NULL, -- NORMAL, REQUESTED, APPROVED, ACTIVE, RESTORING
    override_by VARCHAR(255),
    updated_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 7. Operational Trips Table (Emergency Runs History)
CREATE TABLE IF NOT EXISTS public.trips (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trip_code VARCHAR(64) NOT NULL UNIQUE,
    vehicle_id VARCHAR(64) NOT NULL,
    driver_user_id VARCHAR(64),
    emergency_type VARCHAR(64) DEFAULT 'TRAUMA' NOT NULL, -- CARDIAC, TRAUMA, STROKE, RESPIRATORY, CRITICAL
    destination_hospital_id VARCHAR(64) NOT NULL,
    status VARCHAR(32) DEFAULT 'ACTIVE' NOT NULL, -- ACTIVE, COMPLETED, CANCELLED
    priority_corridor_active BOOLEAN DEFAULT FALSE NOT NULL,
    start_time TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL,
    end_time TIMESTAMPTZ,
    eta_seconds INTEGER DEFAULT 420 NOT NULL,
    distance_km DOUBLE PRECISION DEFAULT 3.8 NOT NULL,
    current_lat DOUBLE PRECISION,
    current_lng DOUBLE PRECISION,
    speed_kmh DOUBLE PRECISION DEFAULT 55.0 NOT NULL,
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 8. High-Frequency GPS Tracking Breadcrumbs Table
CREATE TABLE IF NOT EXISTS public.gps_points (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trip_id VARCHAR(64) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    speed_kmh DOUBLE PRECISION DEFAULT 0.0 NOT NULL,
    heading_deg DOUBLE PRECISION DEFAULT 0.0 NOT NULL,
    accuracy_meters DOUBLE PRECISION DEFAULT 3.0 NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 9. Signal Priority Events Table (Green Wave Corridor Auditing)
CREATE TABLE IF NOT EXISTS public.signal_priority_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trip_id VARCHAR(64) NOT NULL,
    signal_id VARCHAR(64) NOT NULL,
    requested_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL,
    approved_at TIMESTAMPTZ,
    activated_at TIMESTAMPTZ,
    restored_at TIMESTAMPTZ,
    state VARCHAR(32) DEFAULT 'REQUESTED' NOT NULL, -- REQUESTED, APPROVED, ACTIVE, PASSED, RESTORED, REJECTED
    operator_id VARCHAR(64),
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 10. Notifications Table
CREATE TABLE IF NOT EXISTS public.notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recipient_role VARCHAR(64),
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    severity VARCHAR(32) DEFAULT 'INFO' NOT NULL, -- INFO, WARNING, CRITICAL
    is_read BOOLEAN DEFAULT FALSE NOT NULL,
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 11. Immutable Audit Events Table (Compliance & System Governance)
CREATE TABLE IF NOT EXISTS public.audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor VARCHAR(255) NOT NULL,
    role VARCHAR(64) NOT NULL,
    action VARCHAR(128) NOT NULL,
    target_type VARCHAR(64),
    target_id VARCHAR(64),
    details TEXT,
    ip_address VARCHAR(64) DEFAULT '127.0.0.1' NOT NULL,
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 12. Incident Reports Table (Field Officer SitReps)
CREATE TABLE IF NOT EXISTS public.incident_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    officer_id VARCHAR(64),
    officer_name VARCHAR(255) NOT NULL,
    intersection VARCHAR(255) NOT NULL,
    incident_type VARCHAR(64) NOT NULL, -- ACCIDENT, GRIDLOCK, SIGNAL_FAILURE, HAZARD
    description TEXT NOT NULL,
    status VARCHAR(32) DEFAULT 'ACTIVE' NOT NULL, -- ACTIVE, RESOLVING, CLEARED
    created_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- 13. System Metrics Snapshot Table (Performance & Throughput History)
CREATE TABLE IF NOT EXISTS public.system_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    active_corridors INTEGER DEFAULT 0 NOT NULL,
    active_trips INTEGER DEFAULT 0 NOT NULL,
    total_signals INTEGER DEFAULT 0 NOT NULL,
    average_eta_seconds INTEGER DEFAULT 0 NOT NULL,
    system_load_pct DOUBLE PRECISION DEFAULT 0.0 NOT NULL,
    recorded_at TIMESTAMPTZ DEFAULT TIMEZONE('utc'::text, NOW()) NOT NULL
);

-- ==============================================================================
-- Indexes for High-Performance History Retrieval & Filtering
-- ==============================================================================
CREATE INDEX IF NOT EXISTS idx_trips_status ON public.trips(status);
CREATE INDEX IF NOT EXISTS idx_trips_start_time ON public.trips(start_time DESC);
CREATE INDEX IF NOT EXISTS idx_trips_vehicle_id ON public.trips(vehicle_id);
CREATE INDEX IF NOT EXISTS idx_trips_destination_hospital ON public.trips(destination_hospital_id);

CREATE INDEX IF NOT EXISTS idx_gps_points_trip_time ON public.gps_points(trip_id, timestamp ASC);

CREATE INDEX IF NOT EXISTS idx_signal_priority_trip ON public.signal_priority_events(trip_id);
CREATE INDEX IF NOT EXISTS idx_signal_priority_signal ON public.signal_priority_events(signal_id);
CREATE INDEX IF NOT EXISTS idx_signal_priority_requested ON public.signal_priority_events(requested_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_events_created ON public.audit_events(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_events_actor ON public.audit_events(actor);
CREATE INDEX IF NOT EXISTS idx_audit_events_action ON public.audit_events(action);

CREATE INDEX IF NOT EXISTS idx_incidents_status ON public.incident_reports(status);
CREATE INDEX IF NOT EXISTS idx_incidents_created ON public.incident_reports(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_users_email ON public.users(email);
CREATE INDEX IF NOT EXISTS idx_users_role ON public.users(role);

-- ==============================================================================
-- Supabase Realtime Publication Configuration
-- ==============================================================================
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_publication WHERE pubname = 'supabase_realtime'
    ) THEN
        CREATE PUBLICATION supabase_realtime;
    END IF;
END $$;

ALTER PUBLICATION supabase_realtime ADD TABLE public.trips, public.signals, public.incident_reports, public.notifications, public.audit_events;
