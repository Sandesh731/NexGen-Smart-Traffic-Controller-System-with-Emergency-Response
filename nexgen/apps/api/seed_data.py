from datetime import datetime, timezone
from sqlalchemy.orm import Session
from .auth import hash_password
from .database import (
    User,
    Organization,
    Vehicle,
    Hospital,
    Signal,
    Trip,
    Notification,
    AuditEvent,
)


def seed_database(db: Session):
    # Check if already seeded with Nagpur data
    if db.query(Hospital).filter(Hospital.name.like("%GMC%")).first():
        return

    # Clear old legacy data if needed
    db.query(Hospital).delete()
    db.query(Signal).delete()
    db.query(Vehicle).delete()
    db.commit()

    # 1. Organizations (Nagpur City Jurisdiction)
    org_ems = db.query(Organization).filter(Organization.id == "org-ems-01").first()
    if not org_ems:
        org_ems = Organization(
            id="org-ems-01",
            name="108 Maharashtra Emergency Medical Services (Nagpur Division)",
            type="EMS",
            contact_email="dispatch.nagpur@ems108.gov.in",
        )
        db.add(org_ems)

    org_hosp = db.query(Organization).filter(Organization.id == "org-hosp-01").first()
    if not org_hosp:
        org_hosp = Organization(
            id="org-hosp-01",
            name="Government Medical College & Hospital (GMC Nagpur) Trauma Care",
            type="HOSPITAL",
            contact_email="er@gmcnagpur.edu.in",
        )
        db.add(org_hosp)

    org_traffic = db.query(Organization).filter(Organization.id == "org-traffic-01").first()
    if not org_traffic:
        org_traffic = Organization(
            id="org-traffic-01",
            name="Nagpur Smart City & Municipal Corporation (NMC Traffic Cell)",
            type="TRAFFIC_OPS",
            contact_email="traffic.control@nmcnagpur.gov.in",
        )
        db.add(org_traffic)

    org_police = db.query(Organization).filter(Organization.id == "org-police-01").first()
    if not org_police:
        org_police = Organization(
            id="org-police-01",
            name="Nagpur City Police - Traffic Branch",
            type="POLICE",
            contact_email="trafficbranch@nagpurpolice.gov.in",
        )
        db.add(org_police)
    db.commit()

    # 2. Users (Standard Demo Logins preserved for ease of access)
    if not db.query(User).filter(User.email == "admin@nexgen.gov").first():
        users = [
            User(
                id="usr-admin-01",
                email="admin@nexgen.gov",
                hashed_password=hash_password("Admin@1234"),
                full_name="Dr. Rajeshwar Rao, IAS",
                role="SYSTEM_ADMINISTRATOR",
                organization="Nagpur Smart City Mission Operations",
                badge_number="SYS-NAG-001",
                status="APPROVED",
            ),
            User(
                id="usr-traffic-01",
                email="operator@traffic.gov",
                hashed_password=hash_password("Traffic@1234"),
                full_name="Vikram Deshmukh",
                role="TRAFFIC_CONTROL_OPERATOR",
                organization="Nagpur Smart City & Municipal Corporation",
                badge_number="TMC-NAG-402",
                status="APPROVED",
            ),
            User(
                id="usr-hosp-01",
                email="nurse@generalhospital.org",
                hashed_password=hash_password("Hospital@1234"),
                full_name="Sunita Kulkarni, Head Triage RN",
                role="HOSPITAL_STAFF",
                organization="GMC Nagpur Apex Trauma Center",
                badge_number="ER-GMC-881",
                status="APPROVED",
            ),
            User(
                id="usr-officer-01",
                email="officer.davis@metro.police",
                hashed_password=hash_password("Officer@1234"),
                full_name="Inspector Sachin Patil",
                role="FIELD_OFFICER",
                organization="Nagpur City Police - Traffic Branch",
                badge_number="NPD-9142",
                status="APPROVED",
            ),
            User(
                id="usr-medic-01",
                email="medic.rodriguez@ems.city",
                hashed_password=hash_password("Medic@1234"),
                full_name="Amol Meshram, Paramedic Lead",
                role="EMERGENCY_VEHICLE_USER",
                organization="108 Maharashtra EMS Nagpur",
                badge_number="EMS-NAG-2204",
                status="APPROVED",
            ),
            User(
                id="usr-pending-01",
                email="candidate.miller@cityems.org",
                hashed_password=hash_password("Pending@1234"),
                full_name="Pooja Sharma",
                role="EMERGENCY_VEHICLE_USER",
                organization="108 Maharashtra EMS Nagpur",
                badge_number="EMS-NAG-3101",
                status="PENDING",
            ),
            User(
                id="usr-pending-02",
                email="triage.patel@communityhealth.org",
                hashed_password=hash_password("Pending@1234"),
                full_name="Dr. Amit Bhende",
                role="HOSPITAL_STAFF",
                organization="Kingsway Hospital Nagpur",
                badge_number="MED-KNG-771",
                status="PENDING",
            ),
        ]
        db.add_all(users)
        db.commit()

    # 3. Emergency Vehicles (Nagpur Regional Transport Division)
    vehicles = [
        Vehicle(
            id="veh-101",
            vehicle_code="MEDIC-1",
            plate_number="MH-31-EM-1081",
            vehicle_type="Advanced Cardiac Life Support (ACLS)",
            organization_id="org-ems-01",
            status="IDLE",
        ),
        Vehicle(
            id="veh-102",
            vehicle_code="MEDIC-2",
            plate_number="MH-31-EM-1082",
            vehicle_type="Rapid Trauma Response Unit",
            organization_id="org-ems-01",
            status="IDLE",
        ),
        Vehicle(
            id="veh-103",
            vehicle_code="MEDIC-3",
            plate_number="MH-31-EM-1083",
            vehicle_type="Neonatal & Pediatric Mobile ICU",
            organization_id="org-ems-01",
            status="IDLE",
        ),
    ]
    db.add_all(vehicles)

    # 4. Premier Nagpur City Hospitals
    hospitals = [
        Hospital(
            id="hosp-01",
            name="GMC Hospital & Apex Trauma Center",
            address="Medical Square, Hanuman Nagar, Nagpur, MH 440003",
            latitude=21.1306,
            longitude=79.0963,
            trauma_level="Level 1 State Apex Trauma Center",
            total_beds=60,
            available_beds=18,
            icu_beds=6,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-02",
            name="Kingsway Multispecialty Hospital",
            address="Near Kasturchand Park & Railway Station, Mohan Nagar, Nagpur 440001",
            latitude=21.1528,
            longitude=79.0887,
            trauma_level="Level 1 Multispecialty Trauma Center",
            total_beds=45,
            available_beds=12,
            icu_beds=4,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-03",
            name="AIIMS Nagpur Super Specialty Hospital",
            address="Plot No. 2, Sector 20, MIHAN, Nagpur, MH 441108",
            latitude=21.0560,
            longitude=79.0280,
            trauma_level="Comprehensive National Trauma Center",
            total_beds=75,
            available_beds=22,
            icu_beds=8,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-04",
            name="Wockhardt Super Speciality Hospital",
            address="1643, North Ambazari Road, Shankar Nagar Square, Nagpur 440010",
            latitude=21.1345,
            longitude=79.0565,
            trauma_level="Level 2 Comprehensive Cardiac Care",
            total_beds=35,
            available_beds=8,
            icu_beds=3,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-05",
            name="Alexis Multispeciality Hospital",
            address="Survey No. 232, Koradi Road, Mankapur, Nagpur 440030",
            latitude=21.1895,
            longitude=79.0760,
            trauma_level="Level 2 Emergency Trauma Care",
            total_beds=40,
            available_beds=10,
            icu_beds=4,
            status="DIVERTING",
        ),
    ]
    db.add_all(hospitals)

    # 5. Nagpur City Smart Traffic Signals (Wardha Road & Central Arterial Corridor)
    signals = [
        Signal(
            id="sig-01",
            signal_code="SIG-NAG-01",
            name="Variety Chowk (Sitabuldi Central)",
            latitude=21.1458,
            longitude=79.0825,
            current_phase="GREEN",
            default_cycle_sec=30,
            phase_seconds_remaining=18,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-02",
            signal_code="SIG-NAG-02",
            name="Samvidhan Chowk (RBI / Civil Lines)",
            latitude=21.1526,
            longitude=79.0815,
            current_phase="RED",
            default_cycle_sec=30,
            phase_seconds_remaining=12,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-03",
            signal_code="SIG-NAG-03",
            name="Lokmat Square (Wardha Road)",
            latitude=21.1338,
            longitude=79.0772,
            current_phase="GREEN",
            default_cycle_sec=30,
            phase_seconds_remaining=25,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-04",
            signal_code="SIG-NAG-04",
            name="Rahate Colony Square (Wardha Road Corridor)",
            latitude=21.1215,
            longitude=79.0755,
            current_phase="RED",
            default_cycle_sec=30,
            phase_seconds_remaining=8,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-05",
            signal_code="SIG-NAG-05",
            name="Chhatrapati Square (South Ring Road)",
            latitude=21.1090,
            longitude=79.0645,
            current_phase="GREEN",
            default_cycle_sec=30,
            phase_seconds_remaining=20,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-06",
            signal_code="SIG-NAG-06",
            name="Medical Square (GMC Emergency Gate)",
            latitude=21.1305,
            longitude=79.0960,
            current_phase="GREEN",
            default_cycle_sec=30,
            phase_seconds_remaining=22,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-07",
            signal_code="SIG-NAG-07",
            name="Shankar Nagar Square (West Ambazari Road)",
            latitude=21.1352,
            longitude=79.0562,
            current_phase="RED",
            default_cycle_sec=30,
            phase_seconds_remaining=15,
            priority_status="NORMAL",
        ),
    ]
    db.add_all(signals)
    db.commit()

    # 6. Notifications & Initial Audit
    notif = Notification(
        recipient_role="ALL",
        title="Nagpur Smart City Traffic Grid Active",
        message="NexGen Intelligent Traffic Controller active across Nagpur City arterial corridors.",
        severity="INFO",
    )
    audit = AuditEvent(
        actor="SYSTEM",
        role="SYSTEM_ADMINISTRATOR",
        action="NAGPUR_GRID_INITIALIZATION",
        target_type="SYSTEM",
        target_id="nagpur-core",
        details="Seeded Nagpur City hospitals, Wardha Road corridor signals, and 108 EMS ambulance units.",
    )
    db.add_all([notif, audit])
    db.commit()
