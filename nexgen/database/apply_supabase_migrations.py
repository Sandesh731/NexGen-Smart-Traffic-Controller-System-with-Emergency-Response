"""
NexGen Smart Traffic Controller Platform
Supabase Migration & Diagnostics Utility
Verifies Supabase connectivity, executes SQL schema definitions where direct postgres is available,
or probes PostgREST API table readiness.
"""

import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment
load_dotenv()

from nexgen.database.supabase_client import supabase_client


def print_banner(text: str):
    print("\n" + "=" * 70)
    print(f" {text}")
    print("=" * 70)


async def main():
    print_banner("NexGen Traffic Controller - Supabase Operational Setup Diagnostic")

    url = os.getenv("SUPABASE_URL")
    anon_key = os.getenv("SUPABASE_ANON_KEY")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

    print(f"Supabase Target URL : {url}")
    print(f"Anon Key Configured  : {'YES (' + anon_key[:12] + '...)' if anon_key else 'NO'}")
    print(f"Service Key Configured: {'YES (' + service_key[:12] + '...)' if service_key else 'NO'}")

    # Inspect Migration Files
    migrations_dir = Path(__file__).resolve().parent / "migrations"
    policies_dir = Path(__file__).resolve().parent / "policies"
    seeds_dir = Path(__file__).resolve().parent / "seeds"

    print("\n[Schema Files Registered]")
    for m in migrations_dir.glob("*.sql"):
        print(f" - Migration: {m.name} ({m.stat().st_size} bytes)")
    for p in policies_dir.glob("*.sql"):
        print(f" - Security : {p.name} ({p.stat().st_size} bytes)")
    for s in seeds_dir.glob("*.sql"):
        print(f" - Seed Data: {s.name} ({s.stat().st_size} bytes)")

    print("\n[Probing Supabase Cloud Connectivity]")
    health = await supabase_client.check_health()
    print(f"Connection Status: {health.get('status')}")
    print(f"Reachable        : {health.get('connected')}")
    print(f"Latency          : {health.get('latency_ms')} ms")
    print(f"Diagnostics      : {health.get('message')}")

    if health.get("tables"):
        print("\n[Operational Table Counts in Supabase]")
        for tbl, count in health["tables"].items():
            print(f" - {tbl:25}: {count} records")

    print_banner("Diagnostic Complete")


if __name__ == "__main__":
    asyncio.run(main())
