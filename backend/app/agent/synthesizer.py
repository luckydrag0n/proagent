from __future__ import annotations

import json
import logging
import re
from typing import List

from openai import AsyncOpenAI

from app.agent.evidence import hydrate_and_verify_urls
from app.config import get_settings
from app.schemas import (
    CareerStage,
    ColdEmailHook,
    EvidenceBackedClaim,
    EvidenceItem,
    RawAdvisorIntel,
    RecruitingStatus,
    StarStudent,
    SynthesisOutput,
)

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """你是一名顶级的 PhD 申请情报分析师（Advisor Intel Agent）。
你的任务是基于提供的四层真实采集数据与带编号的证据池（Evidence Pool: [E1], [E2], ...），输出一份严谨、客观、高信噪比的导师深度调研 JSON 报告。

【绝对铁律 — 严格反幻觉 & 同名学者防混淆】
1. 只能基于提供的 Evidence Pool 和采集数据做判断，严禁编造任何论文、经费、招生状态、兼职经历或 URL。
2. **同名学者防混淆（极高优先级，尤其针对中文拼音重名学者）**：
   - 必须以 **目标院校（`institution_normalized`）** 和 **Layer 3 抓取到的个人/实验室主页原文** 作为唯一真实身份锚点（Identity Anchor）。
   - OpenAlex 偶尔会把拼音同名的两位学者（例如一位在高校做视觉/LLM，另一位在别的机构/创业公司做分子模拟/AI4Science）合并到同一个 Author ID 下，搜索引擎也可能混入同名高管新闻。
   - **你必须交叉核对**：凡是研究领域、过往机构、公司头衔与“目标院校主页所展示的个人经历/研究方向”明显矛盾的论文、引用数或高管/创业公司身份，**严禁张冠李戴合并到本导师画像中**！不要把同名他人的代表作或创业公司头衔算到当前导师头上；仅可在 `red_flags` 或总评末尾简短注明“公开学术库存在同名学者数据混叠，已按主页锚点排除无关条目”。
3. 每一条判断（研究转向、招生状态、经费、实验室生态、行业兼职、Green/Red Flags、套磁切入点）都必须填写对应的 `evidence_ids`（例如 `["E2", "E7"]`），且只能填写证据池中真实存在的编号。
4. 缺失信息的字段必须明确写 `"未检索到公开记录"`，绝不猜测或脑补。
5. 关于 NSF 经费：
   - 若 NSF 状态为 `skipped`（非美国高校，如中国/欧洲/新加坡/香港/英国/加拿大高校），**严禁**将“无 NSF 记录”写入 `red_flags`，在 `funding_assessment` 中明确说明“非美国高校不适用美国 NSF 数据库”，并结合主页 Sponsors/院系信息评估。
   - 即使是美国高校，若无 NSF 记录也**不要**草率断言导师没钱（可能来自大厂 Gift、NIH/DARPA）。
6. 套磁切入点（`cold_email_hooks`）必须锚定近 12–18 个月内真实属于**当前目标导师（与主页方向一致）**的具体论文，写出 2–3 句专业、自然、可直接用于英文套磁信的技术切入点（英文撰写 `hook_text`，中文写 `rationale`）。
7. 仅输出合法 JSON，不要包含 Markdown 代码块之外的多余文字。"""


def _build_user_prompt(
    raw: RawAdvisorIntel,
    evidence_pool: List[EvidenceItem],
    user_background: str,
) -> str:
    ac = raw.academic
    fu = raw.funding
    hp = raw.homepage

    homepage_blocks = []
    for p in hp.pages[:4]:
        homepage_blocks.append(
            f"--- PAGE [{p.page_type}] ({p.url}) ---\n{p.markdown_excerpt[:2400]}"
        )
    homepage_text = "\n\n".join(homepage_blocks) if homepage_blocks else "无抓取到的主页内容"

    people_hint_lines = []
    for h in hp.people_hints[:18]:
        people_hint_lines.append(
            f"- {h.name} | 角色线索: {h.role_hint or '未知'} | 主页: {h.url or '无'} | 原文: {h.context or ''}"
        )
    people_hint_text = "\n".join(people_hint_lines) if people_hint_lines else "（主页未直接解析出带链接的学生名单）"

    top_fa_str = (
        ", ".join(f"{fa.author_name} ({fa.paper_count}篇/{fa.share_pct}%)" for fa in ac.authorship.top_first_authors[:6])
        if ac.authorship.top_first_authors
        else "无"
    )

    evidence_lines = []
    for e in evidence_pool:
        evidence_lines.append(f"[{e.evidence_id}] ({e.layer}) {e.title} | URL: {e.url}\n    {e.snippet}")
    evidence_text = "\n".join(evidence_lines) if evidence_lines else "（证据池为空）"

    bg_section = (
        user_background.strip()
        if user_background.strip()
        else "（用户未提供个人背景：请在 research_fit_score 给出基于该导师学术活跃度与招生清晰度的综合推荐分，并在 rationale 中说明未提供个人背景）"
    )

    schema_hint = """{
  "executive_summary": "3-4句高密度中文总评，涵盖核心方向、活跃度、经费/生态与核心风险",
  "research_fit_score": 8,
  "research_fit_rationale": "结合用户背景的匹配分析（中文）",
  "career_stage": "junior_faculty | mid_career | senior_leader | unknown",
  "career_stage_label": "例如：新晋助理教授 (AP) · 招生冲劲足 / 中生代博导 (Associate Prof) / 资深领军学者 (Full Prof)",
  "lab_size_estimate": "根据People/Lab页与一作人数估算实验室规模，如'约 10-15 人（成长期精锐组）'，无依据则写'未检索到公开记录'",
  "historical_topics": ["历史代表方向标签1", "标签2", "标签3"],
  "recent_topics": ["近18-24个月新兴方向标签1", "标签2", "标签3"],
  "research_drift_summary": "对比历史代表作与近18-24个月新论文的研究方向演变（中文）",
  "research_drift_evidence_ids": ["E2", "E5"],
  "recruiting_status": "actively_recruiting | not_taking | limited_or_conditional | unknown",
  "recruiting_summary": "招生状态结论与原文依据，无则写'未检索到公开记录'",
  "recruiting_evidence_ids": ["E12"],
  "funding_assessment": "基于NSF Active Grants及主页赞助商的经费底气评估",
  "funding_evidence_ids": ["E9"],
  "lab_ecosystem_summary": "结合一作集中度与主页团队信息的实验室生态评估",
  "student_background_profile": "在读PhD来源/背景画像，无则写'未检索到公开记录'",
  "alumni_placement_summary": "毕业生去向（教职/大厂研究院/创业），无则写'未检索到公开记录'",
  "lab_evidence_ids": ["E13"],
  "star_students": [
    {
      "name": "组内核心/明星学生或高频一作姓名（仅限在People页或近24月论文一作中真实出现的人）",
      "role": "PhD Student | Postdoc | Alumni | Research Intern",
      "homepage_url": "若在下方成员线索中有其个人主页URL则原样填入，否则填null（严禁编造URL）",
      "recent_first_author_papers": 3,
      "highlight": "一句话亮点（如高频一作/顶会代表作/实习或去向，严禁编造）",
      "notable_work": "该学生在组内的代表论文标题（可选）",
      "evidence_ids": ["E2", "E13"]
    }
  ],
  "industry_and_moves_summary": "工业界兼职/创业高管/跳槽/社区讨论信号汇总，无则写'未检索到公开记录'",
  "has_dual_affiliation_signal": false,
  "industry_evidence_ids": ["E15"],
  "green_flags": [{"text": "具体绿灯信号", "evidence_ids": ["E1"]}],
  "red_flags": [{"text": "具体风险提示", "evidence_ids": ["E15"]}],
  "cold_email_hooks": [
    {
      "paper_title": "近12-18个月具体论文标题",
      "evidence_ids": ["E2"],
      "hook_text": "2-3 concise, technically sharp English sentences ready to paste into a cold email referencing the paper.",
      "rationale": "为什么选这篇以及如何衔接申请者背景（中文）"
    }
  ]
}"""

    return f"""# 目标导师
- 姓名: {raw.name}
- 输入学校: {raw.institution_input}（规范化: {raw.institution_normalized}）
- 主页 URL: {hp.discovered_homepage_url or raw.homepage_url_input or '未定位'}
- Lab 主页 URL: {hp.links.lab_url or '未单独定位'}

# 申请者背景与兴趣
{bg_section}

# 确定性统计摘要（已由代码精确计算，可直接引用）
- 学术层 ({ac.status}, providers={ac.provider_used}): works={ac.works_count}, citations={ac.cited_by_count}, h-index={ac.h_index}, 匹配置信度={ac.match_confidence}
- 近 24 月论文数: {len(ac.recent_papers_24m)} | 历史高引代表作数: {len(ac.top_cited_papers)}
- 近 24 月高频一作 Top-6: {top_fa_str}
- 一作结构分析: label={ac.authorship.concentration_label}, unique_first_authors={ac.authorship.unique_first_authors}, top2_share={ac.authorship.top_two_concentration_pct}%, note={ac.authorship.note}
- NSF 经费层 ({fu.status}): Active Grants={fu.active_grants_count}, 总额=${fu.total_active_amount_usd:,}, 最晚到期={fu.latest_expiration_date or 'N/A'}, 估计Runway={fu.runway_years_estimate or 'N/A'}年（注：{fu.scope_note}）
- 主页初步抽取的招生句: {hp.recruiting_snippets or '无'}
- 主页初步抽取的资助/赞助商句: {hp.funding_sponsor_snippets or '无'}

# 主页/People 页解析出的组内成员线索（用于交叉匹配 star_students，严禁编造不在列表中的 URL）
{people_hint_text}

# 抓取到的主页与子页面原文摘录（供深度抽取职级 / 组规模 / People / Alumni / Recruiting / Sponsors）
{homepage_text}

# 编号证据池（所有 evidence_ids 必须严格来自此处）
{evidence_text}

# 输出 JSON 格式要求
请严格按以下 JSON 结构返回（star_students 精选 3–5 位最突出的真实组内学生或高频一作，historical_topics 和 recent_topics 各输出 3–5 个简短中英文技术标签）：
{schema_hint}
"""


def _extract_json_block(text: str) -> str:
    cleaned = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if m:
        return m.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def build_deterministic_fallback(
    raw: RawAdvisorIntel,
    evidence_pool: List[EvidenceItem],
    user_background: str,
    reason: str = "",
) -> SynthesisOutput:
    """
    Zero-LLM deterministic synthesis fallback:
    Guarantees a useful, strictly evidence-backed report even when LLM_API_KEY is unset or fails.
    """
    ac = raw.academic
    fu = raw.funding
    hp = raw.homepage
    ws = raw.web_signals

    ac_ids = [e.evidence_id for e in evidence_pool if e.layer == "academic"][:4]
    fu_ids = [e.evidence_id for e in evidence_pool if e.layer == "funding"][:4]
    hp_ids = [e.evidence_id for e in evidence_pool if e.layer == "homepage"][:3]
    ws_ids = [e.evidence_id for e in evidence_pool if e.layer == "web_signals"][:4]

    # Recruiting heuristic from homepage snippets
    recruiting_status: RecruitingStatus = "unknown"
    recruiting_summary = "未检索到公开记录"
    recruiting_ids: List[str] = []
    if hp.recruiting_snippets:
        joined_rec = " ".join(hp.recruiting_snippets).lower()
        if any(k in joined_rec for k in ("not taking", "not accepting", "no openings", "not recruiting")):
            recruiting_status = "not_taking"
        elif any(k in joined_rec for k in ("looking for", "recruiting", "accepting", "openings", "prospective phd", "join")):
            recruiting_status = "actively_recruiting"
        else:
            recruiting_status = "limited_or_conditional"
        recruiting_summary = "主页摘录：" + " | ".join(hp.recruiting_snippets[:2])
        recruiting_ids = hp_ids[:2]

    # Funding summary
    if fu.active_grants_count > 0:
        funding_assessment = (
            f"检索到 {fu.active_grants_count} 项未结题 NSF Grant，总金额 ${fu.total_active_amount_usd:,}"
            + (f"，最晚到期 {fu.latest_expiration_date}（约 {fu.runway_years_estimate} 年 Runway）。" if fu.latest_expiration_date else "。")
        )
        funding_eids = fu_ids
    elif hp.funding_sponsor_snippets:
        funding_assessment = (
            "未检索到 NSF Active 公开记录；但主页提及赞助/资助："
            + " | ".join(hp.funding_sponsor_snippets[:2])
        )
        funding_eids = hp_ids[:2]
    else:
        funding_assessment = f"未检索到公开记录（{fu.scope_note}）"
        funding_eids = []

    # Industry signals heuristic
    dual_signals = [s for s in ws.signals if s.category == "industry_dual_role"]
    has_dual = len(dual_signals) > 0
    if ws.signals:
        industry_summary = "公开检索动态：" + "；".join(f"{s.title}" for s in ws.signals[:3])
        industry_eids = ws_ids[:3]
    else:
        industry_summary = "未检索到公开记录"
        industry_eids = []

    # Research drift summary
    if ac.recent_papers_24m:
        recent_titles = "；".join(f"《{p.title}》({p.publication_date or p.year})" for p in ac.recent_papers_24m[:3])
        drift_summary = f"近 24 个月共检索到 {len(ac.recent_papers_24m)} 篇近期论文，最新代表作包括：{recent_titles}。"
        if ac.top_cited_papers:
            classic = "；".join(f"《{p.title}》({p.cited_by_count}引)" for p in ac.top_cited_papers[:2])
            drift_summary += f" 历史高引代表作包括：{classic}。（配置 LLM_API_KEY 后可生成深度研究转向对比）"
    else:
        drift_summary = "未检索到近 24 个月公开论文记录。"

    # Green & Red flags
    green_flags: List[EvidenceBackedClaim] = []
    red_flags: List[EvidenceBackedClaim] = []

    if len(ac.recent_papers_24m) >= 5:
        green_flags.append(
            EvidenceBackedClaim(
                text=f"近 24 个月学术产出活跃（检索到 {len(ac.recent_papers_24m)} 篇新论文）。",
                evidence_ids=ac_ids[:2],
            )
        )
    if ac.authorship.concentration_label == "diverse":
        green_flags.append(
            EvidenceBackedClaim(
                text=ac.authorship.note,
                evidence_ids=ac_ids[:2],
            )
        )
    elif ac.authorship.concentration_label == "concentrated":
        red_flags.append(
            EvidenceBackedClaim(
                text=ac.authorship.note,
                evidence_ids=ac_ids[:2],
            )
        )
    if fu.active_grants_count > 0:
        green_flags.append(
            EvidenceBackedClaim(
                text=f"拥有 {fu.active_grants_count} 项未结题 NSF Grant（总额 ${fu.total_active_amount_usd:,}）。",
                evidence_ids=fu_ids[:2],
            )
        )
    if recruiting_status == "actively_recruiting":
        green_flags.append(
            EvidenceBackedClaim(text="个人/实验室主页释放明确招生信号。", evidence_ids=recruiting_ids)
        )
    elif recruiting_status == "not_taking":
        red_flags.append(
            EvidenceBackedClaim(text="主页提示当前可能不招收新生，请核对原文时间。", evidence_ids=recruiting_ids)
        )
    if has_dual:
        red_flags.append(
            EvidenceBackedClaim(
                text=f"检索到 {len(dual_signals)} 条疑似工业界兼职/创业关联线索，建议进一步核实导师实际指导精力。",
                evidence_ids=ws_ids[:2],
            )
        )

    # Cold email hooks from latest 1-2 papers (with keyword match if user_background provided)
    hooks: List[ColdEmailHook] = []
    bg_tokens = set(re.findall(r"[a-z]{3,}", user_background.lower()))
    ranked_papers = sorted(
        ac.recent_papers_24m[:12],
        key=lambda p: len(bg_tokens & set(re.findall(r"[a-z]{3,}", f"{p.title} {p.abstract_snippet or ''}".lower()))),
        reverse=True,
    )
    paper_ev_by_url = {e.url: e.evidence_id for e in evidence_pool if e.layer == "academic"}
    for p in ranked_papers[:2]:
        eid = paper_ev_by_url.get(p.url)
        hooks.append(
            ColdEmailHook(
                paper_title=p.title,
                paper_url=p.url,
                evidence_ids=[eid] if eid else [],
                hook_text=(
                    f'I recently read your work "{p.title}" ({p.year or "recent"}) with great interest. '
                    "Your formulation and empirical insights closely connect to my current research direction, "
                    "and I would love to discuss potential follow-up ideas for a PhD in your group."
                ),
                rationale="基于近 24 个月最新论文自动生成的占位切入点（配置 LLM_API_KEY 后可生成高度定制的技术切入句）。",
            )
        )

    # Simple transparent score (5-9)
    score = 5
    if len(ac.recent_papers_24m) >= 5:
        score += 1
    if fu.active_grants_count > 0 or hp.funding_sponsor_snippets:
        score += 1
    if recruiting_status == "actively_recruiting":
        score += 1
    if bg_tokens and ranked_papers:
        overlap = len(
            bg_tokens
            & set(re.findall(r"[a-z]{3,}", f"{ranked_papers[0].title} {ranked_papers[0].abstract_snippet or ''}".lower()))
        )
        if overlap >= 2:
            score += 1
    score = max(1, min(10, score))

    mode_note = f"（当前为规则汇总模式：{reason}）" if reason else "（当前为规则汇总模式，未启用 LLM）"
    exec_summary = (
        f"{raw.name}（{raw.institution_normalized}）：近 24 个月检索到 {len(ac.recent_papers_24m)} 篇论文，"
        f"Active NSF Grants {fu.active_grants_count} 项（${fu.total_active_amount_usd:,}），"
        f"主页抓取 {len(hp.pages)} 页，公开动态线索 {len(ws.signals)} 条。{mode_note}"
    )

    # Career stage heuristic from homepage markdown + h-index
    all_hp_text = " ".join(p.markdown_excerpt for p in hp.pages).lower()
    career_stage: CareerStage = "unknown"
    career_stage_label = "未明确职级"
    if "assistant professor" in all_hp_text or "助理教授" in all_hp_text:
        career_stage = "junior_faculty"
        career_stage_label = "新晋助理教授 (AP)"
    elif "associate professor" in all_hp_text or "副教授" in all_hp_text:
        career_stage = "mid_career"
        career_stage_label = "中生代博导 (Associate Prof)"
    elif "full professor" in all_hp_text or "chair professor" in all_hp_text or (ac.h_index or 0) >= 60:
        career_stage = "senior_leader"
        career_stage_label = "资深领军学者 (Full Prof)"

    lab_size_est = "未检索到公开记录"
    if len(hp.people_hints) >= 3:
        lab_size_est = f"主页解析到约 {len(hp.people_hints)} 位成员线索"
    elif ac.authorship.unique_first_authors >= 5:
        lab_size_est = f"近 24 月有 {ac.authorship.unique_first_authors} 位活跃一作"

    # Topic pills from OpenAlex topics
    hist_topics: List[str] = []
    for p in ac.top_cited_papers:
        for t in p.topics:
            if t not in hist_topics:
                hist_topics.append(t)
    rec_topics: List[str] = []
    for p in ac.recent_papers_24m[:12]:
        for t in p.topics:
            if t not in rec_topics:
                rec_topics.append(t)

    # Star students by cross-matching top first authors with homepage people hints
    hint_by_name = {h.name.strip().lower(): h for h in hp.people_hints}
    allowed_student_urls = {h.name.strip().lower(): h.url for h in hp.people_hints if h.url}
    star_students: List[StarStudent] = []
    seen_st = set()
    for fa in ac.authorship.top_first_authors[:4]:
        norm = fa.author_name.strip().lower()
        seen_st.add(norm)
        hint = hint_by_name.get(norm)
        sample_paper = next((p for p in ac.recent_papers_24m if (p.first_author or "").strip().lower() == norm), None)
        star_students.append(
            StarStudent(
                name=fa.author_name,
                role=(hint.role_hint if hint and hint.role_hint else "核心一作 / 组内成员"),
                homepage_url=hint.url if hint else None,
                recent_first_author_papers=fa.paper_count,
                highlight=f"近 24 个月一作 {fa.paper_count} 篇（占组内 {fa.share_pct}%）",
                notable_work=sample_paper.title if sample_paper else None,
                evidence_ids=ac_ids[:1] + (hp_ids[:1] if hint else []),
            )
        )
    for h in hp.people_hints[:4]:
        if len(star_students) >= 5:
            break
        if h.name.strip().lower() in seen_st:
            continue
        seen_st.add(h.name.strip().lower())
        star_students.append(
            StarStudent(
                name=h.name,
                role=h.role_hint or "Lab Member",
                homepage_url=h.url,
                recent_first_author_papers=0,
                highlight=h.context[:90] if h.context else "来自实验室 People 页面",
                evidence_ids=hp_ids[:1],
            )
        )

    out = SynthesisOutput(
        synthesis_mode="deterministic_fallback",
        executive_summary=exec_summary,
        research_fit_score=score,
        research_fit_rationale=(
            f"规则初评 {score}/10 分：基于近期发文活跃度、经费记录、主页信号与背景关键词重合度计算。{mode_note}"
        ),
        career_stage=career_stage,
        career_stage_label=career_stage_label,
        lab_size_estimate=lab_size_est,
        historical_topics=hist_topics[:4],
        recent_topics=rec_topics[:4],
        research_drift_summary=drift_summary,
        research_drift_evidence_ids=ac_ids[:3],
        recruiting_status=recruiting_status,
        recruiting_summary=recruiting_summary,
        recruiting_evidence_ids=recruiting_ids,
        funding_assessment=funding_assessment,
        funding_evidence_ids=funding_eids,
        lab_ecosystem_summary=ac.authorship.note or "未检索到公开记录",
        student_background_profile="未检索到公开记录（配置 LLM_API_KEY 后将从抓取到的 People 页面深度抽取）",
        alumni_placement_summary="未检索到公开记录（配置 LLM_API_KEY 后将从抓取到的 Alumni 页面深度抽取）",
        lab_evidence_ids=(hp_ids[:2] + ac_ids[:1]),
        star_students=star_students,
        industry_and_moves_summary=industry_summary,
        has_dual_affiliation_signal=has_dual,
        industry_evidence_ids=industry_eids,
        green_flags=green_flags,
        red_flags=red_flags,
        cold_email_hooks=hooks,
    )
    return hydrate_and_verify_urls(out, evidence_pool, allowed_student_urls=allowed_student_urls)


async def synthesize_report(
    raw: RawAdvisorIntel,
    evidence_pool: List[EvidenceItem],
    user_background: str = "",
) -> SynthesisOutput:
    settings = get_settings()
    allowed_student_urls = {
        h.name.strip().lower(): h.url for h in raw.homepage.people_hints if h.url
    }
    if not settings.is_llm_configured:
        return build_deterministic_fallback(
            raw,
            evidence_pool,
            user_background,
            reason="未在 .env 中配置 LLM_API_KEY",
        )

    client = AsyncOpenAI(
        api_key=settings.llm_api_key.strip(),
        base_url=settings.llm_base_url.strip(),
        timeout=settings.llm_timeout_seconds,
    )
    user_prompt = _build_user_prompt(raw, evidence_pool, user_background)

    try:
        kwargs = {
            "model": settings.llm_model,
            "temperature": settings.llm_temperature,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = await client.chat.completions.create(
                **kwargs,
                response_format={"type": "json_object"},
            )
        except Exception:
            resp = await client.chat.completions.create(**kwargs)

        content = (resp.choices[0].message.content or "").strip()
        parsed_json = json.loads(_extract_json_block(content))
        parsed_json["synthesis_mode"] = "llm"
        synthesis = SynthesisOutput.model_validate(parsed_json)
        return hydrate_and_verify_urls(
            synthesis,
            evidence_pool,
            allowed_student_urls=allowed_student_urls,
        )
    except Exception as exc:
        logger.warning("LLM synthesis failed for %s: %s; falling back to deterministic mode", raw.name, exc)
        return build_deterministic_fallback(
            raw,
            evidence_pool,
            user_background,
            reason=f"LLM 调用失败 ({type(exc).__name__}: {str(exc)[:100]})，已自动降级",
        )
