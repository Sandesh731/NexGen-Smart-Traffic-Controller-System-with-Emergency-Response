"""
NexGen Smart Traffic Controller Platform
Supabase Operational Client & Data Hub Engine
Handles cloud storage, real-time sync, and historical telemetry retrieval.
"""

import asyncio
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("nexgen.supabase")


def serialize_for_json(obj: Any) -> Any:
    """Helper to ensure datetime objects and UUIDs are JSON serializable."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: serialize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [serialize_for_json(item) for item in obj]
    return obj


class SupabaseOperationalClient:
    def __init__(
        self,
        supabase_url: Optional[str] = None,
        service_role_key: Optional[str] = None,
        anon_key: Optional[str] = None,
    ):
        self.url = (supabase_url or os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.service_role_key = service_role_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        self.anon_key = anon_key or os.getenv("SUPABASE_ANON_KEY", "")
        self.active_key = self.service_role_key or self.anon_key

        self.last_sync_time: Optional[datetime] = None
        self.is_configured = bool(self.url and self.active_key)
        self.last_health_check: Optional[Dict[str, Any]] = None

    def _get_headers(self, prefer_return: bool = False, upsert: bool = False) -> Dict[str, str]:
        headers = {
            "apikey": self.active_key,
            "Authorization": f"Bearer {self.active_key}",
            "Content-Type": "application/json",
        }
        if prefer_return and upsert:
            headers["Prefer"] = "return=representation,resolution=merge-duplicates"
        elif prefer_return:
            headers["Prefer"] = "return=representation"
        elif upsert:
            headers["Prefer"] = "resolution=merge-duplicates"
        return headers

    async def check_health(self) -> Dict[str, Any]:
        """
        Pings Supabase REST API to determine connectivity, latency, and available tables.
        """
        if not self.is_configured:
            return {
                "status": "UNCONFIGURED",
                "connected": False,
                "url": self.url or "Not set",
                "latency_ms": 0,
                "tables": {},
                "message": "Supabase URL or API keys not provided in environment.",
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

        start_time = time.perf_counter()
        table_counts: Dict[str, int] = {}
        tables_to_probe = ["trips", "audit_events", "signals", "hospitals", "incident_reports"]

        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                # Probe root REST endpoint
                resp = await client.get(
                    f"{self.url}/rest/v1/",
                    headers=self._get_headers(),
                )
                latency = round((time.perf_counter() - start_time) * 1000, 2)

                if resp.status_code == 200:
                    status_str = "ONLINE"
                    connected = True
                    message = "Connected to Supabase operational cluster."

                    # Probe table counts
                    for tbl in tables_to_probe:
                        try:
                            count_resp = await client.get(
                                f"{self.url}/rest/v1/{tbl}?select=id",
                                headers={**self._get_headers(), "Range": "0-0", "Prefer": "count=exact"},
                            )
                            content_range = count_resp.headers.get("Content-Range", "")
                            if "/" in content_range:
                                total = content_range.split("/")[-1]
                                table_counts[tbl] = int(total) if total.isdigit() else 0
                            else:
                                table_counts[tbl] = len(count_resp.json()) if count_resp.status_code == 200 else 0
                        except Exception:
                            table_counts[tbl] = 0

                elif resp.status_code == 401:
                    status_str = "INVALID_CREDENTIALS"
                    connected = False
                    message = "Supabase rejected API key. Double check SUPABASE_SERVICE_ROLE_KEY or SUPABASE_ANON_KEY."
                else:
                    status_str = "WARNING"
                    connected = False
                    message = f"Supabase responded with HTTP {resp.status_code}: {resp.text[:100]}"

        except httpx.ConnectError:
            latency = round((time.perf_counter() - start_time) * 1000, 2)
            status_str = "UNREACHABLE"
            connected = False
            message = "Unable to reach Supabase host. Network offline or host resolution failed."
        except Exception as e:
            latency = round((time.perf_counter() - start_time) * 1000, 2)
            status_str = "ERROR"
            connected = False
            message = f"Connection error: {str(e)}"

        result = {
            "status": status_str,
            "connected": connected,
            "url": self.url,
            "latency_ms": latency,
            "tables": table_counts,
            "message": message,
            "last_sync": self.last_sync_time.isoformat() if self.last_sync_time else None,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        self.last_health_check = result
        return result

    # -------------------------------------------------------------------------
    # Operational Record Storage Operations (PostgREST)
    # -------------------------------------------------------------------------
    async def insert_record(self, table: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self.is_configured:
            return None
        cleaned_data = serialize_for_json(data)
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"{self.url}/rest/v1/{table}",
                    headers=self._get_headers(prefer_return=True),
                    json=cleaned_data,
                )
                if resp.status_code in (200, 201):
                    res_json = resp.json()
                    return res_json[0] if isinstance(res_json, list) and res_json else cleaned_data
                else:
                    logger.warning(f"Supabase insert to {table} returned {resp.status_code}: {resp.text[:150]}")
                    return None
        except Exception as e:
            logger.debug(f"Failed to post record to Supabase table {table}: {e}")
            return None

    async def upsert_record(self, table: str, data: Dict[str, Any], on_conflict: str = "id") -> Optional[Dict[str, Any]]:
        if not self.is_configured:
            return None
        cleaned_data = serialize_for_json(data)
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(
                    f"{self.url}/rest/v1/{table}?on_conflict={on_conflict}",
                    headers=self._get_headers(prefer_return=True, upsert=True),
                    json=cleaned_data,
                )
                if resp.status_code in (200, 201):
                    res_json = resp.json()
                    return res_json[0] if isinstance(res_json, list) and res_json else cleaned_data
                else:
                    logger.warning(f"Supabase upsert to {table} returned {resp.status_code}: {resp.text[:150]}")
                    return None
        except Exception as e:
            logger.debug(f"Failed to upsert to Supabase table {table}: {e}")
            return None

    async def update_record(self, table: str, filter_col: str, filter_val: str, data: Dict[str, Any]) -> bool:
        if not self.is_configured:
            return False
        cleaned_data = serialize_for_json(data)
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.patch(
                    f"{self.url}/rest/v1/{table}?{filter_col}=eq.{filter_val}",
                    headers=self._get_headers(),
                    json=cleaned_data,
                )
                return resp.status_code in (200, 204)
        except Exception as e:
            logger.debug(f"Failed to update record in Supabase table {table}: {e}")
            return False

    # -------------------------------------------------------------------------
    # Domain Storage Helpers
    # -------------------------------------------------------------------------
    async def store_trip(self, trip_dict: Dict[str, Any]) -> None:
        """Store or update trip record in Supabase."""
        await self.upsert_record("trips", trip_dict, on_conflict="id")

    async def store_gps_point(self, gps_dict: Dict[str, Any]) -> None:
        """Store GPS breadcrumb in Supabase."""
        await self.insert_record("gps_points", gps_dict)

    async def store_audit_event(self, audit_dict: Dict[str, Any]) -> None:
        """Store immutable audit event in Supabase."""
        await self.insert_record("audit_events", audit_dict)

    async def store_signal_priority_event(self, event_dict: Dict[str, Any]) -> None:
        """Store signal priority / green corridor event in Supabase."""
        await self.insert_record("signal_priority_events", event_dict)

    async def store_incident_report(self, incident_dict: Dict[str, Any]) -> None:
        """Store field officer incident report in Supabase."""
        await self.upsert_record("incident_reports", incident_dict, on_conflict="id")

    # -------------------------------------------------------------------------
    # Operational History Retrieval Operations
    # -------------------------------------------------------------------------
    async def query_records(
        self,
        table: str,
        filters: Optional[Dict[str, str]] = None,
        order_by: str = "created_at.desc",
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Generic query against Supabase PostgREST endpoint."""
        if not self.is_configured:
            return []
        params = [f"order={order_by}", f"limit={limit}", f"offset={offset}"]
        if filters:
            for col, val in filters.items():
                if val is not None:
                    params.append(f"{col}=eq.{val}")

        query_str = "&".join(params)
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(
                    f"{self.url}/rest/v1/{table}?{query_str}",
                    headers=self._get_headers(),
                )
                if resp.status_code == 200:
                    return resp.json()
                logger.warning(f"Query {table} error: {resp.status_code} {resp.text[:100]}")
                return []
        except Exception as e:
            logger.debug(f"Error querying Supabase {table}: {e}")
            return []

    async def get_trip_history(
        self,
        status: Optional[str] = None,
        emergency_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        filters = {}
        if status:
            filters["status"] = status
        if emergency_type:
            filters["emergency_type"] = emergency_type
        return await self.query_records("trips", filters=filters, order_by="start_time.desc", limit=limit, offset=offset)

    async def get_audit_history(
        self,
        actor: Optional[str] = None,
        action: Optional[str] = None,
        role: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        filters = {}
        if actor:
            filters["actor"] = actor
        if action:
            filters["action"] = action
        if role:
            filters["role"] = role
        return await self.query_records("audit_events", filters=filters, order_by="created_at.desc", limit=limit, offset=offset)

    async def get_signal_history(
        self,
        trip_id: Optional[str] = None,
        signal_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        filters = {}
        if trip_id:
            filters["trip_id"] = trip_id
        if signal_id:
            filters["signal_id"] = signal_id
        return await self.query_records("signal_priority_events", filters=filters, order_by="requested_at.desc", limit=limit)

    async def get_incident_history(
        self,
        status: Optional[str] = None,
        incident_type: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        filters = {}
        if status:
            filters["status"] = status
        if incident_type:
            filters["incident_type"] = incident_type
        return await self.query_records("incident_reports", filters=filters, order_by="created_at.desc", limit=limit)

    async def get_gps_history(self, trip_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        """Retrieve chronological GPS tracking breadcrumbs for an emergency run."""
        return await self.query_records(
            "gps_points",
            filters={"trip_id": trip_id},
            order_by="timestamp.asc",
            limit=limit,
        )


# Singleton instance for platform-wide usage
supabase_client = SupabaseOperationalClient()
