from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

import aiosqlite

from app.config import get_settings
from app.schemas import AdvisorReport, RawAdvisorIntel


def make_advisor_key(name: str, institution_normalized: str) -> str:
    raw = f"{name.strip().lower()}::{institution_normalized.strip().lower()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def make_report_id(advisor_key: str, user_background: str) -> str:
    bg_hash = hashlib.sha1(user_background.strip().lower().encode("utf-8")).hexdigest()[:10]
    return f"{advisor_key}_{bg_hash}"


class CacheDB:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        settings = get_settings()
        self.db_path = db_path or settings.resolved_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_hours = settings.cache_ttl_hours

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS raw_intel_cache (
                    advisor_key TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    institution_normalized TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    collected_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS advisor_reports (
                    report_id TEXT PRIMARY KEY,
                    advisor_key TEXT NOT NULL,
                    name TEXT NOT NULL,
                    institution_normalized TEXT NOT NULL,
                    user_background TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    generated_at TEXT NOT NULL
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_reports_generated_at ON advisor_reports(generated_at DESC)"
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS search_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    searched_at TEXT NOT NULL,
                    client_ip TEXT NOT NULL,
                    advisor_name TEXT NOT NULL,
                    institution_input TEXT NOT NULL,
                    institution_normalized TEXT NOT NULL,
                    homepage_url_provided TEXT NOT NULL DEFAULT '',
                    user_background_preview TEXT NOT NULL DEFAULT '',
                    from_cache INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'ok',
                    duration_ms INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            await db.execute(
                "CREATE INDEX IF NOT EXISTS idx_search_logs_at ON search_logs(searched_at DESC)"
            )
            await db.commit()

    async def get_raw_intel(self, advisor_key: str) -> Optional[RawAdvisorIntel]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT payload_json, collected_at FROM raw_intel_cache WHERE advisor_key = ?",
                (advisor_key,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                payload_json, collected_at_str = row
                try:
                    collected_at = datetime.fromisoformat(collected_at_str)
                    if collected_at.tzinfo is None:
                        collected_at = collected_at.replace(tzinfo=timezone.utc)
                    if datetime.now(timezone.utc) - collected_at > timedelta(hours=self.ttl_hours):
                        return None
                except ValueError:
                    pass
                return RawAdvisorIntel.model_validate_json(payload_json)

    async def save_raw_intel(self, raw_intel: RawAdvisorIntel) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO raw_intel_cache (advisor_key, name, institution_normalized, payload_json, collected_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(advisor_key) DO UPDATE SET
                    name = excluded.name,
                    institution_normalized = excluded.institution_normalized,
                    payload_json = excluded.payload_json,
                    collected_at = excluded.collected_at
                """,
                (
                    raw_intel.advisor_key,
                    raw_intel.name,
                    raw_intel.institution_normalized,
                    raw_intel.model_dump_json(),
                    raw_intel.collected_at,
                ),
            )
            await db.commit()

    async def get_report(self, report_id: str) -> Optional[AdvisorReport]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT payload_json FROM advisor_reports WHERE report_id = ?",
                (report_id,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                return AdvisorReport.model_validate_json(row[0])

    async def save_report(self, report: AdvisorReport) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO advisor_reports (
                    report_id, advisor_key, name, institution_normalized,
                    user_background, payload_json, generated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(report_id) DO UPDATE SET
                    name = excluded.name,
                    institution_normalized = excluded.institution_normalized,
                    user_background = excluded.user_background,
                    payload_json = excluded.payload_json,
                    generated_at = excluded.generated_at
                """,
                (
                    report.report_id,
                    report.advisor_key,
                    report.name,
                    report.institution_normalized,
                    report.user_background,
                    report.model_dump_json(),
                    report.generated_at,
                ),
            )
            await db.commit()

    async def list_reports(self, limit: int = 100) -> List[AdvisorReport]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT payload_json FROM advisor_reports ORDER BY generated_at DESC LIMIT ?",
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()
                results: List[AdvisorReport] = []
                for (payload_json,) in rows:
                    try:
                        results.append(AdvisorReport.model_validate_json(payload_json))
                    except Exception:
                        continue
                return results

    async def delete_report(self, report_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "DELETE FROM advisor_reports WHERE report_id = ?",
                (report_id,),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def clear_raw_cache(self, advisor_key: Optional[str] = None) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            if advisor_key:
                await db.execute("DELETE FROM raw_intel_cache WHERE advisor_key = ?", (advisor_key,))
            else:
                await db.execute("DELETE FROM raw_intel_cache")
            await db.commit()

    async def log_search(
        self,
        *,
        client_ip: str,
        advisor_name: str,
        institution_input: str,
        institution_normalized: str,
        homepage_url_provided: str = "",
        user_background_preview: str = "",
        from_cache: bool = False,
        status: str = "ok",
        duration_ms: int = 0,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO search_logs (
                    searched_at, client_ip, advisor_name, institution_input,
                    institution_normalized, homepage_url_provided, user_background_preview,
                    from_cache, status, duration_ms
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    client_ip[:64],
                    advisor_name.strip()[:120],
                    institution_input.strip()[:120],
                    institution_normalized.strip()[:160],
                    (homepage_url_provided or "").strip()[:300],
                    (user_background_preview or "").strip()[:240],
                    1 if from_cache else 0,
                    status[:32],
                    max(0, int(duration_ms)),
                ),
            )
            await db.commit()

    async def get_search_analytics(self, limit: int = 200) -> dict:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT client_ip), SUM(from_cache) FROM search_logs"
            ) as cur:
                row = await cur.fetchone()
                total_searches = int((row[0] if row else 0) or 0)
                unique_ips = int((row[1] if row else 0) or 0)
                cache_hits = int((row[2] if row else 0) or 0)

            async with db.execute(
                """
                SELECT advisor_name, institution_normalized, COUNT(*) as cnt
                FROM search_logs
                GROUP BY LOWER(advisor_name), LOWER(institution_normalized)
                ORDER BY cnt DESC
                LIMIT 20
                """
            ) as cur:
                top_rows = await cur.fetchall()
                top_advisors = [
                    {"advisor_name": r[0], "institution": r[1], "count": int(r[2])}
                    for r in top_rows
                ]

            async with db.execute(
                """
                SELECT id, searched_at, client_ip, advisor_name, institution_input,
                       institution_normalized, homepage_url_provided, user_background_preview,
                       from_cache, status, duration_ms
                FROM search_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ) as cur:
                log_rows = await cur.fetchall()
                logs = [
                    {
                        "id": r[0],
                        "searched_at": r[1],
                        "client_ip": r[2],
                        "advisor_name": r[3],
                        "institution_input": r[4],
                        "institution_normalized": r[5],
                        "homepage_url_provided": r[6],
                        "user_background_preview": r[7],
                        "from_cache": bool(r[8]),
                        "status": r[9],
                        "duration_ms": int(r[10]),
                    }
                    for r in log_rows
                ]

        return {
            "summary": {
                "total_searches": total_searches,
                "unique_ips": unique_ips,
                "cache_hits": cache_hits,
            },
            "top_advisors": top_advisors,
            "logs": logs,
        }
