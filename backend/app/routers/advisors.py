from __future__ import annotations

import json
import re
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app.agent.pipeline import run_advisor_pipeline, stream_batch_pipeline
from app.config import get_settings
from app.db import CacheDB
from app.exporters import report_to_markdown, reports_to_csv
from app.rate_limit import rate_limiter
from app.schemas import AdvisorInput, AdvisorReport, BatchAnalyzeRequest

router = APIRouter(prefix="/api", tags=["advisors"])


class CsvExportRequest(BaseModel):
    report_ids: List[str] = Field(default_factory=list, description="Leave empty to export all saved reports")


@router.get("/health")
async def health_check() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "llm_configured": settings.is_llm_configured,
        "llm_model": settings.llm_model if settings.is_llm_configured else None,
        "rate_limit_per_hour": settings.rate_limit_per_hour,
        "max_batch_size": settings.max_batch_size,
        "providers": {
            "openalex_api_key": bool(settings.openalex_api_key.strip()),
            "tavily_api_key": bool(settings.tavily_api_key.strip()),
            "jina_api_key": bool(settings.jina_api_key.strip()),
            "firecrawl_api_key": bool(settings.firecrawl_api_key.strip()),
            "semantic_scholar_api_key": bool(settings.semantic_scholar_api_key.strip()),
        },
    }


@router.post("/analyze", response_model=AdvisorReport)
async def analyze_single(
    request: Request,
    advisor: AdvisorInput,
    user_background: str = Query(default=""),
    force_refresh: bool = Query(default=False),
) -> AdvisorReport:
    settings = get_settings()
    ip = rate_limiter.extract_client_ip(request)
    allowed, remaining = rate_limiter.check_and_consume(ip, cost=1, limit=settings.rate_limit_per_hour)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"当前小时查询配额已用完（每小时上限 {settings.rate_limit_per_hour} 位导师，剩余 {remaining}），请稍后再试。",
        )
    db = CacheDB()
    return await run_advisor_pipeline(
        advisor=advisor,
        user_background=user_background,
        force_refresh=force_refresh,
        db=db,
    )


@router.post("/analyze/stream")
async def analyze_batch_stream(request: Request, req: BatchAnalyzeRequest) -> StreamingResponse:
    settings = get_settings()
    if len(req.advisors) > settings.max_batch_size:
        raise HTTPException(
            status_code=400,
            detail=f"单次最多同时调研 {settings.max_batch_size} 位导师，请分批提交。",
        )
    ip = rate_limiter.extract_client_ip(request)
    allowed, remaining = rate_limiter.check_and_consume(
        ip,
        cost=len(req.advisors),
        limit=settings.rate_limit_per_hour,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"当前小时查询配额不足（每小时上限 {settings.rate_limit_per_hour} 位，剩余 {remaining} 位），请减少本批数量或稍后再试。",
        )
    db = CacheDB()

    async def event_generator():
        async for ev in stream_batch_pipeline(
            advisors=req.advisors,
            user_background=req.user_background,
            force_refresh=req.force_refresh,
            db=db,
        ):
            payload = ev.model_dump_json()
            yield f"event: {ev.event_type}\ndata: {payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/reports", response_model=List[AdvisorReport])
async def list_reports(limit: int = Query(default=100, ge=1, le=500)) -> List[AdvisorReport]:
    db = CacheDB()
    await db.init()
    return await db.list_reports(limit=limit)


@router.get("/reports/{report_id}", response_model=AdvisorReport)
async def get_report(report_id: str) -> AdvisorReport:
    db = CacheDB()
    await db.init()
    report = await db.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report


@router.delete("/reports/{report_id}")
async def delete_report(report_id: str) -> dict:
    db = CacheDB()
    await db.init()
    deleted = await db.delete_report(report_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Report not found")
    return {"deleted": True, "report_id": report_id}


@router.get("/reports/{report_id}/export/markdown")
async def export_report_markdown(report_id: str) -> Response:
    db = CacheDB()
    await db.init()
    report = await db.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    md = report_to_markdown(report)
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{report.name}_{report.institution_input}").strip("_")
    return PlainTextResponse(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}_intel.md"'},
    )


@router.post("/reports/export/csv")
async def export_reports_csv(req: CsvExportRequest) -> Response:
    db = CacheDB()
    await db.init()
    all_reports = await db.list_reports(limit=500)
    if req.report_ids:
        wanted = set(req.report_ids)
        selected = [r for r in all_reports if r.report_id in wanted]
    else:
        selected = all_reports
    csv_text = reports_to_csv(selected)
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="advisor_comparison_matrix.csv"'},
    )


@router.delete("/cache")
async def clear_cache(advisor_key: Optional[str] = Query(default=None)) -> dict:
    db = CacheDB()
    await db.init()
    await db.clear_raw_cache(advisor_key=advisor_key)
    return {"cleared": True, "advisor_key": advisor_key}


@router.get("/avatar-proxy")
async def avatar_proxy(url: str = Query(..., min_length=8, max_length=1000)) -> Response:
    """Safely proxy public professor avatar images so frontend PNG share cards avoid CORS canvas taint."""
    import ipaddress
    import socket
    from urllib.parse import urlparse

    import httpx

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Invalid image URL")

    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or host.endswith(".local"):
        raise HTTPException(status_code=400, detail="Blocked host")

    # Resolve hostname and reject private/loopback/link-local/metadata IPs (SSRF protection)
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip_obj = ipaddress.ip_address(info[4][0])
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
            ):
                raise HTTPException(status_code=400, detail="Blocked private IP")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Unresolvable host")

    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 AdvisorIntelAgent/1.0"},
            )
            if resp.status_code != 200:
                raise HTTPException(status_code=404, detail="Avatar unavailable")
            ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
            if not ctype.startswith("image/") or "svg" in ctype:
                raise HTTPException(status_code=415, detail="Not a supported raster image")
            content = resp.content
            if len(content) > 2 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Image too large")
            return Response(
                content=content,
                media_type=ctype,
                headers={
                    "Cache-Control": "public, max-age=86400",
                    "Access-Control-Allow-Origin": "*",
                },
            )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Failed to fetch avatar")
