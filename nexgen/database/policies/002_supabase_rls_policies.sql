-- ==============================================================================
-- NexGen Smart Traffic Controller Platform
-- Supabase Row Level Security (RLS) Policies
-- ==============================================================================

-- Enable RLS on all operational tables
ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.vehicles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hospitals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.signals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.trips ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gps_points ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.signal_priority_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.incident_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_metrics ENABLE ROW LEVEL SECURITY;

-- 1. Service Role Bypass: full read/write for backend API service role key
CREATE POLICY "Service Role Full Access: Organizations" ON public.organizations FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Users" ON public.users FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Vehicles" ON public.vehicles FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Hospitals" ON public.hospitals FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Signals" ON public.signals FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Trips" ON public.trips FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: GPS Points" ON public.gps_points FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Priority Events" ON public.signal_priority_events FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Notifications" ON public.notifications FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Audit Events" ON public.audit_events FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Incident Reports" ON public.incident_reports FOR ALL TO service_role USING (true) WITH CHECK (true);
CREATE POLICY "Service Role Full Access: Metrics" ON public.system_metrics FOR ALL TO service_role USING (true) WITH CHECK (true);

-- 2. Read-only access for authenticated & operational observers (Hospitals, Signals, Vehicles)
CREATE POLICY "Public Read: Hospitals" ON public.hospitals FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Public Read: Signals" ON public.signals FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Public Read: Vehicles" ON public.vehicles FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Public Read: System Metrics" ON public.system_metrics FOR SELECT TO anon, authenticated USING (true);

-- 3. Operational Trips & Real-time History Access
CREATE POLICY "Authenticated Read: Trips" ON public.trips FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Authenticated Insert: Trips" ON public.trips FOR INSERT TO anon, authenticated WITH CHECK (true);
CREATE POLICY "Authenticated Update: Trips" ON public.trips FOR UPDATE TO anon, authenticated USING (true) WITH CHECK (true);

-- 4. GPS Tracking Breadcrumbs
CREATE POLICY "Authenticated Read: GPS" ON public.gps_points FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Authenticated Insert: GPS" ON public.gps_points FOR INSERT TO anon, authenticated WITH CHECK (true);

-- 5. Field Incidents & Audit
CREATE POLICY "Authenticated Read: Incidents" ON public.incident_reports FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Authenticated Insert: Incidents" ON public.incident_reports FOR INSERT TO anon, authenticated WITH CHECK (true);
CREATE POLICY "Authenticated Read: Audit" ON public.audit_events FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "Authenticated Insert: Audit" ON public.audit_events FOR INSERT TO anon, authenticated WITH CHECK (true);
