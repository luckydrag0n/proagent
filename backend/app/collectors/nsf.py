from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.collectors.normalizer import (
    institution_similarity,
    is_likely_non_us_institution,
    normalize_institution,
    person_name_matches,
)
from app.config import get_settings
from app.schemas import FundingData, GrantRecord

logger = logging.getLogger(__name__)

NSF_API_URL = "https://api.nsf.gov/services/v1/awards.json"
NSF_PRINT_FIELDS = (
    "id,title,agency,awardeeName,date,startDate,expDate,activeAwd,"
    "estimatedTotalAmt,fundsObligatedAmt,pdPIName,coPDPI,fundProgramName,abstractText"
)


def _parse_nsf_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date_str.strip(), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _parse_int_amount(val: Any) -> int:
    if val is None:
        return 0
    try:
        cleaned = str(val).replace(",", "").replace("$", "").strip()
        return int(float(cleaned))
    except (ValueError, TypeError):
        return 0


def _to_grant_record(raw: Dict[str, Any], role: str) -> GrantRecord:
    award_id = str(raw.get("id") or "").strip()
    exp_dt = _parse_nsf_date(raw.get("expDate"))
    now = datetime.now(timezone.utc)
    active_flag = str(raw.get("activeAwd") or "").lower() == "true"
    is_active = active_flag or (exp_dt is not None and exp_dt >= now)
    # If expDate is strictly in the past, trust the date
    if exp_dt is not None and exp_dt < now:
        is_active = False

    abstract = (raw.get("abstractText") or "").strip()
    if abstract:
        abstract = " ".join(abstract.split())[:350]

    return GrantRecord(
        award_id=award_id,
        title=(raw.get("title") or "Untitled NSF Award").strip(),
        agency=(raw.get("agency") or "NSF").strip(),
        role="PI" if role == "PI" else "Co-PI",
        awardee_name=raw.get("awardeeName"),
        program_name=raw.get("fundProgramName"),
        start_date=raw.get("startDate"),
        exp_date=raw.get("expDate"),
        is_active=is_active,
        estimated_total_amt=_parse_int_amount(raw.get("estimatedTotalAmt")),
        funds_obligated_amt=_parse_int_amount(raw.get("fundsObligatedAmt")),
        url=f"https://www.nsf.gov/awardsearch/showAward?AWD_ID={award_id}",
        abstract_snippet=abstract or None,
    )


async def _query_nsf(client: httpx.AsyncClient, param_name: str, name: str) -> List[Dict[str, Any]]:
    params = {
        param_name: name,
        "printFields": NSF_PRINT_FIELDS,
        "rpp": "25",
    }
    resp = await client.get(NSF_API_URL, params=params, headers={"User-Agent": "AdvisorIntelAgent/1.0"})
    resp.raise_for_status()
    payload = resp.json() or {}
    return (payload.get("response") or {}).get("award") or []


async def collect_nsf_funding(
    name: str,
    institution: str,
    timeout: Optional[float] = None,
) -> FundingData:
    settings = get_settings()
    eff_timeout = timeout or settings.collector_timeout_seconds
    inst_norm = normalize_institution(institution)

    if is_likely_non_us_institution(inst_norm):
        return FundingData(
            status="skipped",
            message=f"目标机构 {inst_norm} 为非美国高校，自动跳过美国 NSF 经费检索（请重点参考主页 Sponsors/Grants 及院系奖学金政策）。",
            scope_note=f"目标高校 {inst_norm} 位于美国以外，不适用美国 NSF 联邦资助数据库。",
        )

    try:
        async with httpx.AsyncClient(timeout=eff_timeout, follow_redirects=True) as client:
            pi_res, copi_res = await asyncio.gather(
                _query_nsf(client, "pdPIName", name),
                _query_nsf(client, "coPDPI", name),
                return_exceptions=True,
            )

        raw_pi = pi_res if isinstance(pi_res, list) else []
        raw_copi = copi_res if isinstance(copi_res, list) else []

        if isinstance(pi_res, Exception) and isinstance(copi_res, Exception):
            return FundingData(
                status="failed",
                message=f"NSF API 请求失败: {pi_res}",
            )

        merged: Dict[str, GrantRecord] = {}
        for item in raw_pi:
            aid = str(item.get("id") or "").strip()
            pi_name = str(item.get("pdPIName") or "")
            if not aid or (pi_name and not person_name_matches(name, pi_name)):
                continue
            merged[aid] = _to_grant_record(item, "PI")

        for item in raw_copi:
            aid = str(item.get("id") or "").strip()
            if not aid or aid in merged:
                continue
            copis = item.get("coPDPI") or []
            if isinstance(copis, str):
                copis = [copis]
            if copis and not any(person_name_matches(name, str(c)) for c in copis):
                continue
            merged[aid] = _to_grant_record(item, "Co-PI")

        all_grants = list(merged.values())
        if not all_grants:
            return FundingData(
                status="empty",
                message="NSF 公开数据库中未检索到该导师作为 PI/Co-PI 的资助记录（可能依赖工业界赞助、NIH/DARPA 或非美基金）。",
            )

        # Disambiguate common names by institution when institution-matched grants exist
        inst_matched = [
            g for g in all_grants if institution_similarity(inst_norm, g.awardee_name or "") >= 0.5
        ]
        # Only filter strictly if there are awards from multiple distinct institutions and at least one matches target
        distinct_awardees = {g.awardee_name for g in all_grants if g.awardee_name}
        filtered_note = ""
        if inst_matched and len(distinct_awardees) > 1:
            # Keep matched awards (handles namesake professors at unrelated universities)
            selected = inst_matched
            filtered_note = f"（已按机构 {inst_norm} 消歧过滤同名学者）"
        else:
            selected = all_grants
            if not inst_matched and distinct_awardees:
                filtered_note = f"（注意：NSF 记录机构为 {', '.join(list(distinct_awardees)[:2])}，可能因近期换校或同名，请核对链接）"

        active_grants = [g for g in selected if g.is_active]
        historical_grants = [g for g in selected if not g.is_active]

        active_grants.sort(key=lambda g: _parse_nsf_date(g.exp_date) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        historical_grants.sort(key=lambda g: _parse_nsf_date(g.exp_date) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

        total_active_amt = sum(g.estimated_total_amt or g.funds_obligated_amt for g in active_grants)
        exp_dates = [d for d in (_parse_nsf_date(g.exp_date) for g in active_grants) if d is not None]
        latest_exp_dt = max(exp_dates) if exp_dates else None
        latest_exp_str = latest_exp_dt.strftime("%Y-%m-%d") if latest_exp_dt else None
        runway_years: Optional[float] = None
        if latest_exp_dt:
            delta_days = (latest_exp_dt - datetime.now(timezone.utc)).days
            runway_years = round(max(0.0, delta_days / 365.25), 1)

        msg = (
            f"检索到 {len(active_grants)} 项 Active NSF Grants（总额 ${total_active_amt:,}）"
            f"及 {len(historical_grants)} 项历史资助{filtered_note}"
        )

        return FundingData(
            status="ok",
            message=msg,
            active_grants_count=len(active_grants),
            total_active_amount_usd=total_active_amt,
            latest_expiration_date=latest_exp_str,
            runway_years_estimate=runway_years,
            active_grants=active_grants[:12],
            historical_grants=historical_grants[:8],
        )
    except Exception as exc:
        logger.warning("NSF collector error for %s: %s", name, exc)
        return FundingData(
            status="failed",
            message=f"NSF API 采集异常: {exc}",
        )
