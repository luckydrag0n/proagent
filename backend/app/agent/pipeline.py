from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import AsyncGenerator, Awaitable, Callable, List, Optional

from app.agent.evidence import build_evidence_pool
from app.agent.synthesizer import synthesize_report
from app.collectors.homepage import collect_homepage
from app.collectors.normalizer import normalize_institution
from app.collectors.nsf import collect_nsf_funding
from app.collectors.openalex import collect_academic
from app.collectors.web_signals import collect_web_signals
from app.config import get_settings
from app.db import CacheDB, make_advisor_key, make_report_id
from app.schemas import (
    AcademicData,
    AdvisorInput,
    AdvisorReport,
    FundingData,
    HomepageData,
    ProgressEvent,
    RawAdvisorIntel,
    WebSignalsData,
)


EmitFn = Callable[[ProgressEvent], Awaitable[None]]


async def run_advisor_pipeline(
    advisor: AdvisorInput,
    user_background: str = "",
    force_refresh: bool = False,
    db: Optional[CacheDB] = None,
    emit: Optional[EmitFn] = None,
) -> AdvisorReport:
    """
    Execute the 4-layer concurrent data pipeline + evidence pool + synthesis for a single advisor.
    Gracefully degrades per layer so no single API failure aborts the run.
    """
    cache_db = db or CacheDB()
    await cache_db.init()

    inst_norm = normalize_institution(advisor.institution)
    advisor_key = make_advisor_key(advisor.name, inst_norm)
    report_id = make_report_id(advisor_key, user_background)

    async def _emit(ev: ProgressEvent) -> None:
        if emit is not None:
            await emit(ev)

    await _emit(
        ProgressEvent(
            event_type="advisor_start",
            advisor_key=advisor_key,
            advisor_name=advisor.name,
            institution=inst_norm,
            message=f"开始调研 {advisor.name} ({inst_norm})",
        )
    )

    # Check exact report cache if not force_refresh and no explicit overrides
    has_override = bool((advisor.homepage_url or "").strip() or (advisor.openalex_id or "").strip())
    if not force_refresh and not has_override:
        cached_report = await cache_db.get_report(report_id)
        if cached_report is not None:
            # Verify underlying raw intel is still within TTL
            cached_raw = await cache_db.get_raw_intel(advisor_key)
            if cached_raw is not None:
                cached_report.from_cache = True
                for layer_name, st in cached_report.layer_statuses.items():
                    await _emit(
                        ProgressEvent(
                            event_type="layer_update",
                            advisor_key=advisor_key,
                            advisor_name=advisor.name,
                            institution=inst_norm,
                            layer=layer_name,
                            status=st,
                            message="命中本地 SQLite 缓存",
                        )
                    )
                await _emit(
                    ProgressEvent(
                        event_type="advisor_complete",
                        advisor_key=advisor_key,
                        advisor_name=advisor.name,
                        institution=inst_norm,
                        status="ok",
                        message="已从本地缓存秒速加载报告",
                        report=cached_report,
                    )
                )
                return cached_report

    # Try raw intel cache (allows instant re-synthesis when user changes background!)
    raw_intel: Optional[RawAdvisorIntel] = None
    from_raw_cache = False
    if not force_refresh and not has_override:
        raw_intel = await cache_db.get_raw_intel(advisor_key)
        if raw_intel is not None:
            from_raw_cache = True
            for layer_name, st in (
                ("academic", raw_intel.academic.status),
                ("funding", raw_intel.funding.status),
                ("homepage", raw_intel.homepage.status),
                ("web_signals", raw_intel.web_signals.status),
            ):
                await _emit(
                    ProgressEvent(
                        event_type="layer_update",
                        advisor_key=advisor_key,
                        advisor_name=advisor.name,
                        institution=inst_norm,
                        layer=layer_name,
                        status=st,
                        message="复用本地原始数据缓存，正在按新背景重新汇总",
                    )
                )

    if raw_intel is None:
        async def _run_academic() -> AcademicData:
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="academic",
                    status="running",
                    message="正在检索 OpenAlex / arXiv 论文与一作结构...",
                )
            )
            try:
                res = await collect_academic(advisor.name, advisor.institution, openalex_id=advisor.openalex_id)
            except Exception as exc:
                res = AcademicData(status="failed", message=f"学术层异常: {exc}")
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="academic",
                    status=res.status,
                    message=res.message,
                )
            )
            return res

        async def _run_funding() -> FundingData:
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="funding",
                    status="running",
                    message="正在检索 NSF Award Search Active Grants...",
                )
            )
            try:
                res = await collect_nsf_funding(advisor.name, advisor.institution)
            except Exception as exc:
                res = FundingData(status="failed", message=f"经费层异常: {exc}")
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="funding",
                    status=res.status,
                    message=res.message,
                )
            )
            return res

        async def _run_homepage() -> HomepageData:
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="homepage",
                    status="running",
                    message="正在定位并解析个人/实验室主页与 People/Alumni 页面...",
                )
            )
            try:
                res = await collect_homepage(
                    advisor.name,
                    advisor.institution,
                    homepage_url=advisor.homepage_url,
                )
            except Exception as exc:
                res = HomepageData(status="failed", message=f"主页层异常: {exc}")
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="homepage",
                    status=res.status,
                    message=res.message,
                )
            )
            return res

        async def _run_web_signals() -> WebSignalsData:
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="web_signals",
                    status="running",
                    message="正在排查工业界兼职、跳槽动态与社媒/Reddit 讨论...",
                )
            )
            try:
                res = await collect_web_signals(advisor.name, advisor.institution)
            except Exception as exc:
                res = WebSignalsData(status="failed", message=f"动态层异常: {exc}")
            await _emit(
                ProgressEvent(
                    event_type="layer_update",
                    advisor_key=advisor_key,
                    advisor_name=advisor.name,
                    institution=inst_norm,
                    layer="web_signals",
                    status=res.status,
                    message=res.message,
                )
            )
            return res

        academic, funding, homepage, web_signals = await asyncio.gather(
            _run_academic(),
            _run_funding(),
            _run_homepage(),
            _run_web_signals(),
        )

        raw_intel = RawAdvisorIntel(
            advisor_key=advisor_key,
            name=advisor.name.strip(),
            institution_input=advisor.institution.strip(),
            institution_normalized=inst_norm,
            homepage_url_input=advisor.homepage_url,
            collected_at=datetime.now(timezone.utc).isoformat(),
            academic=academic,
            funding=funding,
            homepage=homepage,
            web_signals=web_signals,
        )
        await cache_db.save_raw_intel(raw_intel)

    # Stage 2: Evidence Pool + Synthesis
    await _emit(
        ProgressEvent(
            event_type="synthesis_start",
            advisor_key=advisor_key,
            advisor_name=advisor.name,
            institution=inst_norm,
            layer="synthesis",
            status="running",
            message="正在构建编号证据池并生成结构化分析与套磁切入点...",
        )
    )

    evidence_pool = build_evidence_pool(raw_intel)
    synthesis = await synthesize_report(raw_intel, evidence_pool, user_background=user_background)

    layer_statuses = {
        "academic": raw_intel.academic.status,
        "funding": raw_intel.funding.status,
        "homepage": raw_intel.homepage.status,
        "web_signals": raw_intel.web_signals.status,
    }

    report = AdvisorReport(
        report_id=report_id,
        advisor_key=advisor_key,
        name=raw_intel.name,
        institution_input=raw_intel.institution_input,
        institution_normalized=raw_intel.institution_normalized,
        homepage_url=raw_intel.homepage.discovered_homepage_url or raw_intel.homepage_url_input,
        avatar_url=raw_intel.homepage.avatar_url,
        links=raw_intel.homepage.links,
        user_background=user_background.strip(),
        from_cache=from_raw_cache,
        generated_at=datetime.now(timezone.utc).isoformat(),
        layer_statuses=layer_statuses,
        raw_intel=raw_intel,
        evidence_pool=evidence_pool,
        synthesis=synthesis,
    )
    await cache_db.save_report(report)

    await _emit(
        ProgressEvent(
            event_type="advisor_complete",
            advisor_key=advisor_key,
            advisor_name=advisor.name,
            institution=inst_norm,
            status="ok",
            message=f"调研完成（模式: {synthesis.synthesis_mode}，证据数: {len(evidence_pool)}）",
            report=report,
        )
    )
    return report


async def stream_batch_pipeline(
    advisors: List[AdvisorInput],
    user_background: str = "",
    force_refresh: bool = False,
    db: Optional[CacheDB] = None,
) -> AsyncGenerator[ProgressEvent, None]:
    """Run batch advisor analysis concurrently with bounded parallelism and yield SSE ProgressEvents."""
    settings = get_settings()
    queue: asyncio.Queue[Optional[ProgressEvent]] = asyncio.Queue()
    sem = asyncio.Semaphore(max(1, settings.max_concurrent_advisors))
    cache_db = db or CacheDB()
    await cache_db.init()

    async def emit(ev: ProgressEvent) -> None:
        await queue.put(ev)

    async def worker(adv: AdvisorInput) -> None:
        async with sem:
            try:
                await run_advisor_pipeline(
                    advisor=adv,
                    user_background=user_background,
                    force_refresh=force_refresh,
                    db=cache_db,
                    emit=emit,
                )
            except Exception as exc:
                inst_norm = normalize_institution(adv.institution)
                await emit(
                    ProgressEvent(
                        event_type="advisor_error",
                        advisor_key=make_advisor_key(adv.name, inst_norm),
                        advisor_name=adv.name,
                        institution=inst_norm,
                        status="failed",
                        message=f"流程异常: {exc}",
                    )
                )

    async def runner() -> None:
        await asyncio.gather(*(worker(a) for a in advisors))
        await queue.put(
            ProgressEvent(
                event_type="batch_complete",
                message=f"全部 {len(advisors)} 位导师调研已完成",
                data={"total": len(advisors)},
            )
        )
        await queue.put(None)

    runner_task = asyncio.create_task(runner())
    try:
        while True:
            ev = await queue.get()
            if ev is None:
                break
            yield ev
    finally:
        if not runner_task.done():
            runner_task.cancel()
