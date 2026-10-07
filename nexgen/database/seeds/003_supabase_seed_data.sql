-- ==============================================================================
-- NexGen Smart Traffic Controller Platform
-- Supabase Database Baseline Operational Seeds - Nagpur City, Maharashtra
-- ==============================================================================

-- Seed Organizations
INSERT INTO public.organizations (name, type, contact_email)
VALUES
    ('108 Maharashtra Emergency Medical Services (Nagpur Division)', 'EMS', 'dispatch.nagpur@ems108.gov.in'),
    ('Government Medical College & Hospital (GMC Nagpur) Trauma Care', 'HOSPITAL', 'er@gmcnagpur.edu.in'),
    ('Nagpur Smart City & Municipal Corporation (NMC Traffic Cell)', 'TRAFFIC_OPS', 'traffic.control@nmcnagpur.gov.in'),
    ('Nagpur City Police - Traffic Branch', 'POLICE', 'trafficbranch@nagpurpolice.gov.in')
ON CONFLICT (name) DO NOTHING;

-- Seed Nagpur Premier Hospitals
INSERT INTO public.hospitals (name, address, latitude, longitude, trauma_level, total_beds, available_beds, icu_beds, status)
VALUES
    ('GMC Hospital & Apex Trauma Center', 'Medical Square, Hanuman Nagar, Nagpur, MH 440003', 21.1306, 79.0963, 'Level 1 State Apex Trauma Center', 60, 18, 6, 'RECEIVING'),
    ('Kingsway Multispecialty Hospital', 'Near Kasturchand Park & Railway Station, Mohan Nagar, Nagpur 440001', 21.1528, 79.0887, 'Level 1 Multispecialty Trauma Center', 45, 12, 4, 'RECEIVING'),
    ('AIIMS Nagpur Super Specialty Hospital', 'Plot No. 2, Sector 20, MIHAN, Nagpur, MH 441108', 21.0560, 79.0280, 'Comprehensive National Trauma Center', 75, 22, 8, 'RECEIVING'),
    ('Wockhardt Super Speciality Hospital', '1643, North Ambazari Road, Shankar Nagar Square, Nagpur 440010', 21.1345, 79.0565, 'Level 2 Comprehensive Cardiac Care', 35, 8, 3, 'RECEIVING'),
    ('Alexis Multispeciality Hospital', 'Survey No. 232, Koradi Road, Mankapur, Nagpur 440030', 21.1895, 79.0760, 'Level 2 Emergency Trauma Care', 40, 10, 4, 'DIVERTING')
ON CONFLICT DO NOTHING;

-- Seed Nagpur Emergency Vehicles
INSERT INTO public.vehicles (vehicle_code, plate_number, vehicle_type, status)
VALUES
    ('MEDIC-1', 'MH-31-EM-1081', 'Advanced Cardiac Life Support (ACLS)', 'IDLE'),
    ('MEDIC-2', 'MH-31-EM-1082', 'Rapid Trauma Response Unit', 'IDLE'),
    ('MEDIC-3', 'MH-31-EM-1083', 'Neonatal & Pediatric Mobile ICU', 'IDLE')
ON CONFLICT (vehicle_code) DO NOTHING;

-- Seed Nagpur City Smart Traffic Signals
INSERT INTO public.signals (signal_code, name, latitude, longitude, current_phase, default_cycle_sec, phase_seconds_remaining, priority_status)
VALUES
    ('SIG-NAG-01', 'Variety Chowk (Sitabuldi Central)', 21.1458, 79.0825, 'GREEN', 30, 18, 'NORMAL'),
    ('SIG-NAG-02', 'Samvidhan Chowk (RBI / Civil Lines)', 21.1526, 79.0815, 'RED', 30, 12, 'NORMAL'),
    ('SIG-NAG-03', 'Lokmat Square (Wardha Road)', 21.1338, 79.0772, 'GREEN', 30, 25, 'NORMAL'),
    ('SIG-NAG-04', 'Rahate Colony Square (Wardha Road Corridor)', 21.1215, 79.0755, 'RED', 30, 8, 'NORMAL'),
    ('SIG-NAG-05', 'Chhatrapati Square (South Ring Road)', 21.1090, 79.0645, 'GREEN', 30, 20, 'NORMAL'),
    ('SIG-NAG-06', 'Medical Square (GMC Emergency Gate)', 21.1305, 79.0960, 'GREEN', 30, 22, 'NORMAL'),
    ('SIG-NAG-07', 'Shankar Nagar Square (West Ambazari Road)', 21.1352, 79.0562, 'RED', 30, 15, 'NORMAL')
ON CONFLICT (signal_code) DO NOTHING;
