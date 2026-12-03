from __future__ import annotations

import csv
import io
from typing import List

from app.schemas import AdvisorReport


RECRUITING_LABELS = {
    "actively_recruiting": "明确招生中",
    "not_taking": "暂不招生",
    "limited_or_conditional": "有限/有条件招生",
    "unknown": "未明确说明",
}

CONCENTRATION_LABELS = {
    "diverse": "百花齐放",
    "balanced": "相对均衡",
    "concentrated": "高度集中",
    "alphabetical_or_na": "字母序署名(跳过)",
    "insufficient_data": "样本不足",
}


def _fmt_links(urls: List[str]) -> str:
    if not urls:
        return ""
    return " " + " ".join(f"[来源{i+1}]({u})" for i, u in enumerate(urls))


def report_to_markdown(report: AdvisorReport) -> str:
    s = report.synthesis
    ac = report.raw_intel.academic
    fu = report.raw_intel.funding
    hp = report.raw_intel.homepage
    ws = report.raw_intel.web_signals

    lines: List[str] = []
    lines.append(f"# {report.name} — {report.institution_normalized} 深度情报调研报告")
    lines.append("")
    lines.append(f"- **生成时间**: {report.generated_at}")
    lines.append(
        f"- **职级阶段**: `{s.career_stage_label}` | **实验室规模**: `{s.lab_size_estimate}` | "
        f"**Research Fit 评分**: **{s.research_fit_score or 'N/A'} / 10**"
    )
    links = report.links or hp.links
    lines.append(f"- **个人主页**: {report.homepage_url or '未检索到公开记录'}")
    if links.lab_url:
        lines.append(f"- **Lab 主页**: {links.lab_url}")
    if links.google_scholar_url:
        lines.append(f"- **Google Scholar**: {links.google_scholar_url}")
    if links.github_url:
        lines.append(f"- **GitHub**: {links.github_url}")
    if links.twitter_url:
        lines.append(f"- **X / Twitter**: {links.twitter_url}")
    if links.email:
        lines.append(f"- **公开邮箱**: `{links.email}`")
    if ac.profile_url:
        lines.append(f"- **学者档案**: [{ac.author_display_name or report.name}]({ac.profile_url})（置信度: `{ac.match_confidence}`）")
    if report.user_background:
        lines.append(f"- **申请者背景**: {report.user_background}")
    lines.append("")

    lines.append("## 一、核心总评与 Research Fit")
    lines.append(s.executive_summary or "未生成总评")
    lines.append("")
    lines.append(f"**匹配理由 ({s.research_fit_score or 'N/A'}/10)**: {s.research_fit_rationale}")
    lines.append("")

    lines.append("## 二、绿灯信号 (Green Flags) 与风险提示 (Red Flags)")
    lines.append("### Green Flags")
    if s.green_flags:
        for item in s.green_flags:
            lines.append(f"- ✅ {item.text}{_fmt_links(item.urls)}")
    else:
        lines.append("- 暂无显著绿灯记录")
    lines.append("")
    lines.append("### Red Flags")
    if s.red_flags:
        for item in s.red_flags:
            lines.append(f"- ⚠️ {item.text}{_fmt_links(item.urls)}")
    else:
        lines.append("- 暂未发现显著公开风险")
    lines.append("")

    lines.append("## 三、学术活跃度、研究转向与一作结构")
    lines.append(
        f"- **学术指标**: 总论文 `{ac.works_count if ac.works_count is not None else 'N/A'}` | "
        f"总引用 `{ac.cited_by_count if ac.cited_by_count is not None else 'N/A'}` | "
        f"h-index `{ac.h_index if ac.h_index is not None else 'N/A'}` | "
        f"近 24 个月新论文 `{len(ac.recent_papers_24m)}` 篇"
    )
    if s.historical_topics or s.recent_topics:
        lines.append(
            f"- **方向演变标签**: `{' · '.join(s.historical_topics) or 'N/A'}` → `{' · '.join(s.recent_topics) or 'N/A'}`"
        )
    lines.append(f"- **研究方向漂移 (Research Drift)**: {s.research_drift_summary}{_fmt_links(s.research_drift_urls)}")
    lines.append(
        f"- **学生一作结构**: `{CONCENTRATION_LABELS.get(ac.authorship.concentration_label, ac.authorship.concentration_label)}` — {ac.authorship.note}"
    )
    if ac.authorship.top_first_authors:
        top_str = ", ".join(
            f"{fa.author_name} ({fa.paper_count}篇 / {fa.share_pct}%)"
            for fa in ac.authorship.top_first_authors[:5]
        )
        lines.append(f"  - 高频一作分布: {top_str}")
    lines.append("")

    if ac.recent_papers_24m:
        lines.append("### 近 24 个月代表论文（前 10 篇）")
        for p in ac.recent_papers_24m[:10]:
            fa = f"一作: {p.first_author}" if p.first_author else ""
            lines.append(f"- [{p.publication_date or p.year or 'N/A'}] [{p.title}]({p.url}) — {p.venue or p.source} {fa}")
        lines.append("")

    lines.append("## 四、科研经费与 Funding Runway")
    lines.append(f"> {fu.scope_note}")
    lines.append("")
    lines.append(f"- **综合评估**: {s.funding_assessment}{_fmt_links(s.funding_evidence_ids and s.funding_urls or [])}")
    lines.append(
        f"- **NSF Active 统计**: `{fu.active_grants_count}` 项 | "
        f"总额 `${fu.total_active_amount_usd:,}` | "
        f"最晚到期 `{fu.latest_expiration_date or 'N/A'}`"
    )
    for g in fu.active_grants:
        lines.append(
            f"  - [{g.role}] [{g.title}]({g.url}) — `${g.estimated_total_amt:,}` ({g.start_date} ~ {g.exp_date}, {g.awardee_name or 'N/A'})"
        )
    lines.append("")

    lines.append("## 五、实验室生态、组内核心学生与招生状态")
    lines.append(
        f"- **招生状态**: `{RECRUITING_LABELS.get(s.recruiting_status, s.recruiting_status)}` — {s.recruiting_summary}{_fmt_links(s.recruiting_urls)}"
    )
    lines.append(f"- **实验室生态**: {s.lab_ecosystem_summary}{_fmt_links(s.lab_urls)}")
    lines.append(f"- **在读学生画像**: {s.student_background_profile}")
    lines.append(f"- **毕业生去向**: {s.alumni_placement_summary}")
    if s.star_students:
        lines.append("")
        lines.append("### 组内核心 / 明星学生")
        for st in s.star_students:
            name_md = f"[{st.name}]({st.homepage_url})" if st.homepage_url else st.name
            work_str = f"；代表作：《{st.notable_work}》" if st.notable_work else ""
            lines.append(f"- **{name_md}**（{st.role}，近24月一作 {st.recent_first_author_papers} 篇）：{st.highlight}{work_str}{_fmt_links(st.urls)}")
    if hp.pages:
        lines.append("- **已抓取页面**: " + ", ".join(f"[{p.page_type}]({p.url})" for p in hp.pages))
    lines.append("")

    lines.append("## 六、暗流动态、双聘信息与社区讨论")
    lines.append(
        f"- **疑似工业界兼职/双聘信号**: `{'是' if s.has_dual_affiliation_signal else '未检出明确信号'}`"
    )
    lines.append(f"- **动态汇总**: {s.industry_and_moves_summary}{_fmt_links(s.industry_urls)}")
    if ws.signals:
        for sig in ws.signals[:6]:
            lines.append(f"  - `[{sig.category}]` [{sig.title}]({sig.url})")
    lines.append("")

    lines.append("## 七、套磁切入点 (Cold Email Hooks)")
    if s.cold_email_hooks:
        for idx, hook in enumerate(s.cold_email_hooks, 1):
            paper_ref = f"[{hook.paper_title}]({hook.paper_url})" if hook.paper_url else hook.paper_title
            lines.append(f"### Hook {idx}: {paper_ref}")
            lines.append(f"> {hook.hook_text}")
            lines.append("")
            lines.append(f"*切入理由*: {hook.rationale}")
            lines.append("")
    else:
        lines.append("未检索到足够的新论文以生成套磁切入点。")
        lines.append("")

    lines.append("## 八、完整证据链索引 (Evidence Pool)")
    for ev in report.evidence_pool:
        lines.append(f"- **[{ev.evidence_id}]** `({ev.layer})` [{ev.title}]({ev.url})")

    return "\n".join(lines) + "\n"


def reports_to_csv(reports: List[AdvisorReport]) -> str:
    buf = io.StringIO()
    # Add UTF-8 BOM for clean Chinese display in Excel
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Advisor Name",
            "Institution",
            "Fit Score (1-10)",
            "Recruiting Status",
            "Recent Papers (24m)",
            "Total Citations",
            "h-index",
            "First-Author Structure",
            "Top-2 First Author Share (%)",
            "Active NSF Grants",
            "Active NSF Amount (USD)",
            "Latest NSF Expiration",
            "Dual Affiliation Signal",
            "Match Confidence",
            "Homepage URL",
            "Green Flags",
            "Red Flags",
            "Executive Summary",
        ]
    )
    for r in reports:
        ac = r.raw_intel.academic
        fu = r.raw_intel.funding
        s = r.synthesis
        writer.writerow(
            [
                r.name,
                r.institution_normalized,
                s.research_fit_score if s.research_fit_score is not None else "",
                RECRUITING_LABELS.get(s.recruiting_status, s.recruiting_status),
                len(ac.recent_papers_24m),
                ac.cited_by_count if ac.cited_by_count is not None else "",
                ac.h_index if ac.h_index is not None else "",
                CONCENTRATION_LABELS.get(ac.authorship.concentration_label, ac.authorship.concentration_label),
                ac.authorship.top_two_concentration_pct,
                fu.active_grants_count,
                fu.total_active_amount_usd,
                fu.latest_expiration_date or "",
                "Yes" if s.has_dual_affiliation_signal else "No",
                ac.match_confidence,
                r.homepage_url or "",
                " | ".join(g.text for g in s.green_flags),
                " | ".join(rf.text for rf in s.red_flags),
                s.executive_summary,
            ]
        )
    return buf.getvalue()
