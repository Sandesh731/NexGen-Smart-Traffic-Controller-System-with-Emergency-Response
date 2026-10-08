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
    # Check if already seeded with all 15 Nagpur hospitals and 12 signals
    if db.query(Hospital).count() >= 15 and db.query(Signal).count() >= 12:
        return

    # Clear old partial data to re-seed comprehensive municipal dataset
    db.query(Hospital).delete()
    db.query(Signal).delete()
    db.query(Vehicle).delete()
    db.commit()

    # 1. Organizations (Nagpur City Municipal & Emergency Services Jurisdiction)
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
            name="Government Medical College & Hospital (GMC Nagpur) Apex Trauma Care",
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
            name="Nagpur City Police - Traffic Branch (Headquarters)",
            type="POLICE",
            contact_email="trafficbranch@nagpurpolice.gov.in",
        )
        db.add(org_police)
    db.commit()

    # 2. Users (Operational Personnel Across All Agencies)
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

    # 3. Emergency & Patrol Vehicles (Nagpur Regional Transport Division)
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
        Vehicle(
            id="veh-104",
            vehicle_code="POLICE-PATROL-1",
            plate_number="MH-31-TR-9142",
            vehicle_type="Traffic Police Quick Interceptor Unit",
            organization_id="org-police-01",
            status="IDLE",
        ),
        Vehicle(
            id="veh-105",
            vehicle_code="POLICE-PATROL-2",
            plate_number="MH-31-TR-9145",
            vehicle_type="Highway & Arterial Patrol Cruiser",
            organization_id="org-police-01",
            status="IDLE",
        ),
    ]
    db.add_all(vehicles)

    # 4. Premier Nagpur City Hospitals (Complete Comprehensive Database)
    hospitals = [
        Hospital(
            id="hosp-01",
            name="Government Medical College & Hospital (GMC) Apex Trauma Center",
            address="Medical Square, Hanuman Nagar, Nagpur, MH 440003",
            latitude=21.1306,
            longitude=79.0963,
            trauma_level="Level 1 State Apex Trauma Center",
            total_beds=85,
            available_beds=24,
            icu_beds=8,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-02",
            name="Kingsway Multispecialty Hospital",
            address="Near Kasturchand Park & Railway Station, Mohan Nagar, Nagpur 440001",
            latitude=21.1528,
            longitude=79.0887,
            trauma_level="Level 1 Multispecialty Trauma Center",
            total_beds=55,
            available_beds=16,
            icu_beds=5,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-03",
            name="AIIMS Nagpur Super Specialty Hospital",
            address="Plot No. 2, Sector 20, MIHAN, Nagpur, MH 441108",
            latitude=21.0560,
            longitude=79.0280,
            trauma_level="Comprehensive National Trauma Center",
            total_beds=95,
            available_beds=32,
            icu_beds=12,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-04",
            name="Wockhardt Super Speciality Hospital",
            address="1643, North Ambazari Road, Shankar Nagar Square, Nagpur 440010",
            latitude=21.1345,
            longitude=79.0565,
            trauma_level="Level 2 Comprehensive Cardiac Care",
            total_beds=40,
            available_beds=11,
            icu_beds=4,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-05",
            name="Alexis Multispeciality Hospital",
            address="Survey No. 232, Koradi Road, Mankapur, Nagpur 440030",
            latitude=21.1895,
            longitude=79.0760,
            trauma_level="Level 2 Emergency Trauma Care",
            total_beds=45,
            available_beds=13,
            icu_beds=4,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-06",
            name="Orange City Hospital & Research Institute",
            address="19, Khamla Road, Veer Savarkar Chowk, Nagpur 440015",
            latitude=21.1158,
            longitude=79.0620,
            trauma_level="Level 2 Multi-Disciplinary Trauma Unit",
            total_beds=50,
            available_beds=14,
            icu_beds=6,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-07",
            name="Care Hospital",
            address="3, Farmland, Panchsheel Square, Wardha Road, Nagpur 440012",
            latitude=21.1408,
            longitude=79.0805,
            trauma_level="Level 2 Emergency Critical Care",
            total_beds=48,
            available_beds=12,
            icu_beds=5,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-08",
            name="Seven Star Multispecialty Hospital",
            address="Jagnade Chowk, Great Nag Road, Nandanvan, Nagpur 440009",
            latitude=21.1332,
            longitude=79.1125,
            trauma_level="Level 2 Trauma & Stroke Center",
            total_beds=55,
            available_beds=18,
            icu_beds=7,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-09",
            name="Platina Heart Hospital",
            address="Opp. Sitabuldi Police Station, Sitabuldi, Nagpur 440012",
            latitude=21.1445,
            longitude=79.0842,
            trauma_level="Specialized Emergency Cardiac Care",
            total_beds=35,
            available_beds=9,
            icu_beds=4,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-10",
            name="Sengupta Hospital & Research Institute",
            address="Ravinder Nagar, Near Hingna T-Point, Nagpur 440022",
            latitude=21.1278,
            longitude=79.0682,
            trauma_level="Level 3 General Emergency Care",
            total_beds=32,
            available_beds=8,
            icu_beds=3,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-11",
            name="Suretech Hospital & Research Centre",
            address="13-A, Banerjee Marg, Dhantoli, Nagpur 440012",
            latitude=21.1362,
            longitude=79.0828,
            trauma_level="Level 2 Multi-Speciality Trauma",
            total_beds=42,
            available_beds=10,
            icu_beds=4,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-12",
            name="Arneja Institute of Cardiology",
            address="Central Bazar Road, Ramdaspeth, Nagpur 440010",
            latitude=21.1350,
            longitude=79.0718,
            trauma_level="Dedicated Apex Cardiology & Emergency",
            total_beds=36,
            available_beds=7,
            icu_beds=4,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-13",
            name="Spandan Heart & Brain Institute",
            address="Wardha Road, Dhantoli, Nagpur 440012",
            latitude=21.1340,
            longitude=79.0850,
            trauma_level="Level 2 Stroke & Cardiac Intervention",
            total_beds=30,
            available_beds=6,
            icu_beds=3,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-14",
            name="Lata Mangeshkar Hospital & NKP Salve Medical Institute",
            address="Digdoh Hills, Hingna Road, Nagpur 440019",
            latitude=21.1065,
            longitude=78.9880,
            trauma_level="Comprehensive Rural Apex Trauma Center",
            total_beds=75,
            available_beds=26,
            icu_beds=9,
            status="RECEIVING",
        ),
        Hospital(
            id="hosp-15",
            name="Indira Gandhi Govt Medical College (Mayo Hospital)",
            address="Central Avenue, Near Railway Station, Mominpura, Nagpur 440018",
            latitude=21.1565,
            longitude=79.1025,
            trauma_level="Level 1 State Apex Trauma Center",
            total_beds=70,
            available_beds=21,
            icu_beds=8,
            status="RECEIVING",
        ),
    ]
    db.add_all(hospitals)

    # 5. Nagpur City Arterial Traffic Signals (With Diverse Cycle Timings)
    signals = [
        Signal(
            id="sig-01",
            signal_code="SIG-NAG-01",
            name="Variety Chowk (Sitabuldi Central)",
            latitude=21.1458,
            longitude=79.0825,
            current_phase="GREEN",
            default_cycle_sec=60,
            phase_seconds_remaining=24,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-02",
            signal_code="SIG-NAG-02",
            name="Samvidhan Chowk (RBI / Civil Lines)",
            latitude=21.1526,
            longitude=79.0815,
            current_phase="RED",
            default_cycle_sec=55,
            phase_seconds_remaining=18,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-03",
            signal_code="SIG-NAG-03",
            name="Lokmat Square (Wardha Road Arterial)",
            latitude=21.1338,
            longitude=79.0772,
            current_phase="GREEN",
            default_cycle_sec=50,
            phase_seconds_remaining=15,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-04",
            signal_code="SIG-NAG-04",
            name="Rahate Colony Square (Wardha Road Corridor)",
            latitude=21.1215,
            longitude=79.0755,
            current_phase="RED",
            default_cycle_sec=45,
            phase_seconds_remaining=11,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-05",
            signal_code="SIG-NAG-05",
            name="Chhatrapati Square (South Ring Road)",
            latitude=21.1090,
            longitude=79.0645,
            current_phase="GREEN",
            default_cycle_sec=55,
            phase_seconds_remaining=31,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-06",
            signal_code="SIG-NAG-06",
            name="Medical Square (GMC Emergency Gate)",
            latitude=21.1305,
            longitude=79.0960,
            current_phase="GREEN",
            default_cycle_sec=40,
            phase_seconds_remaining=19,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-07",
            signal_code="SIG-NAG-07",
            name="Shankar Nagar Square (West Ambazari Road)",
            latitude=21.1352,
            longitude=79.0562,
            current_phase="RED",
            default_cycle_sec=48,
            phase_seconds_remaining=14,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-08",
            signal_code="SIG-NAG-08",
            name="Law College Square (Dharampeth Arterial)",
            latitude=21.1420,
            longitude=79.0585,
            current_phase="RED",
            default_cycle_sec=44,
            phase_seconds_remaining=16,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-09",
            signal_code="SIG-NAG-09",
            name="Panchsheel Square (Wardha Road Junction)",
            latitude=21.1405,
            longitude=79.0810,
            current_phase="GREEN",
            default_cycle_sec=46,
            phase_seconds_remaining=21,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-10",
            signal_code="SIG-NAG-10",
            name="Khamla Square (South-West Corridor)",
            latitude=21.1155,
            longitude=79.0615,
            current_phase="RED",
            default_cycle_sec=42,
            phase_seconds_remaining=13,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-11",
            signal_code="SIG-NAG-11",
            name="Mankapur Sports Complex Square (Koradi Highway)",
            latitude=21.1870,
            longitude=79.0750,
            current_phase="GREEN",
            default_cycle_sec=52,
            phase_seconds_remaining=27,
            priority_status="NORMAL",
        ),
        Signal(
            id="sig-12",
            signal_code="SIG-NAG-12",
            name="Zero Mile Freedom Park Square (Civil Lines Arterial)",
            latitude=21.1495,
            longitude=79.0855,
            current_phase="RED",
            default_cycle_sec=58,
            phase_seconds_remaining=22,
            priority_status="NORMAL",
        ),
    ]
    db.add_all(signals)
    db.commit()

    # 6. Notifications & Initial Audit
    notif = Notification(
        recipient_role="ALL",
        title="Nagpur Municipal Smart Traffic & Emergency Grid Active",
        message="NexGen Intelligent Traffic Controller operating live across Nagpur City arterial corridors.",
        severity="INFO",
    )
    audit = AuditEvent(
        actor="SYSTEM",
        role="SYSTEM_ADMINISTRATOR",
        action="NAGPUR_GRID_INITIALIZATION",
        target_type="SYSTEM",
        target_id="nagpur-core",
        details="Seeded complete Nagpur City hospitals directory (15 facilities), 12 smart intersections with varied cycle timings, and 108 EMS & Police units.",
    )
    db.add_all([notif, audit])
    db.commit()
