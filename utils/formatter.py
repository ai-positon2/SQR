from models.data_models import OptimizerOutput, BudgetRecommendation

try:
    from tabulate import tabulate
    HAS_TABULATE = True
except ImportError:
    HAS_TABULATE = False


def _fmt_currency(v: float) -> str:
    return f"${v:,.2f}"


def _fmt_pct(v: float) -> str:
    if v is None or v != v:  # NaN check
        return "N/A"
    return f"{v:.1f}%"


def _fmt_num(v: float, decimals: int = 0) -> str:
    if v is None or v != v:
        return "N/A"
    return f"{v:,.{decimals}f}"


def _pacing_emoji(status: str) -> str:
    return {"On Track": "✅", "Underspending": "⬇️", "Overspending": "⬆️"}.get(status, "")


def _rec_emoji(rec: str) -> str:
    return {"Increase": "🟢", "Maintain": "🟡", "Reduce": "🔴"}.get(rec, "")


def format_report(output: OptimizerOutput) -> str:
    sections = []

    # ── Header ──────────────────────────────────────────────────────────────
    sections.append("=" * 80)
    sections.append("        GOOGLE ADS BUDGET OPTIMIZER — REPORT")
    sections.append(f"        Date: {output.report_date}  |  Account: {output.account_id}")
    sections.append("=" * 80)

    # ── 1. Account-Level Pacing Summary ─────────────────────────────────────
    sections.append("\n## 1. ACCOUNT-LEVEL BUDGET PACING SUMMARY\n")
    pacing_emoji = _pacing_emoji(output.account_pacing_status)
    rows = [
        ["Month Progress", f"Day {output.days_completed} of {output.days_in_month} ({output.days_remaining} days remaining)"],
        ["Total Monthly Budget", _fmt_currency(output.total_monthly_budget)],
        ["Spend To Date", _fmt_currency(output.total_spend_to_date)],
        ["Expected Spend To Date", _fmt_currency(output.total_expected_spend)],
        ["Pacing Difference", _fmt_currency(output.total_spend_to_date - output.total_expected_spend)],
        ["Account Pacing Status", f"{pacing_emoji} {output.account_pacing_status}"],
        ["Remaining Budget", _fmt_currency(output.total_remaining_budget)],
        ["Required Daily Spend (Remaining Days)", _fmt_currency(output.required_daily_spend)],
    ]
    sections.append(_render_table(rows, headers=["Metric", "Value"]))

    # ── 2. Campaign-Level Pacing Table ───────────────────────────────────────
    sections.append("\n## 2. CAMPAIGN-LEVEL BUDGET PACING\n")
    pacing_headers = [
        "Campaign", "Type", "Daily Budget", "Monthly Budget",
        "Spend To Date", "Expected Spend", "Pacing Diff", "Status",
        "Req. Daily Spend"
    ]
    pacing_rows = []
    for p in output.campaign_pacings:
        diff = p.spend_to_date - p.expected_spend_to_date
        pacing_rows.append([
            p.campaign_name,
            p.campaign_type,
            _fmt_currency(p.daily_budget),
            _fmt_currency(p.monthly_budget),
            _fmt_currency(p.spend_to_date),
            _fmt_currency(p.expected_spend_to_date),
            _fmt_currency(diff),
            f"{_pacing_emoji(p.pacing_status)} {p.pacing_status}",
            _fmt_currency(p.required_daily_spend),
        ])
    sections.append(_render_table(pacing_rows, headers=pacing_headers))

    # ── 3. Performance Metrics Table ─────────────────────────────────────────
    sections.append("\n## 3. CAMPAIGN PERFORMANCE METRICS\n")
    perf_headers = [
        "Campaign", "Type",
        "CPA (Curr)", "CPA (Prev)", "CPA Δ%",
        "Convs (Curr)", "Convs (Prev)",
        "Conv Rate%", "ROAS",
        "Search IS", "Lost IS (Budget)", "Lost IS (Rank)",
        "Top Impr%"
    ]
    perf_rows = []
    for p in output.campaign_performances:
        cpa_delta = ""
        if p.past_cpa and p.past_cpa > 0:
            delta = ((p.current_cpa - p.past_cpa) / p.past_cpa) * 100
            cpa_delta = f"{delta:+.1f}%"
        perf_rows.append([
            p.campaign_name,
            p.campaign_type,
            _fmt_currency(p.current_cpa),
            _fmt_currency(p.past_cpa),
            cpa_delta,
            _fmt_num(p.current_conversions, 1),
            _fmt_num(p.past_conversions, 1),
            _fmt_pct(p.current_conversion_rate * 100),
            _fmt_num(p.current_roas, 2),
            _fmt_pct(p.avg_search_is * 100),
            _fmt_pct(p.avg_lost_is_budget * 100),
            _fmt_pct(p.avg_lost_is_rank * 100),
            _fmt_pct(p.avg_top_impression_pct * 100),
        ])
    sections.append(_render_table(perf_rows, headers=perf_headers))

    # ── 4. Budget Recommendation Table ───────────────────────────────────────
    sections.append("\n## 4. RECOMMENDED BUDGET REALLOCATION\n")
    rec_headers = [
        "Campaign", "Curr Daily Budget", "Spend To Date", "Expected Spend",
        "Pacing", "Last Mo. Util%", "CPA", "Convs",
        "Search IS", "Lost IS (Bgt)", "Lost IS (Rnk)",
        "Recommendation", "Suggested Daily Budget", "Δ Budget"
    ]
    rec_rows = []

    # Map utilization by campaign_id
    util_map = {u.campaign_id: u for u in output.campaign_utilizations}

    for r in output.recommendations:
        util = util_map.get(r.campaign_id)
        util_pct = _fmt_pct(util.utilization_rate * 100) if util else "N/A"
        delta = r.suggested_daily_budget - r.current_daily_budget
        delta_str = f"{'+' if delta >= 0 else ''}{_fmt_currency(delta)}"
        rec_rows.append([
            r.campaign_name,
            _fmt_currency(r.current_daily_budget),
            _fmt_currency(r.spend_to_date),
            _fmt_currency(r.expected_spend_to_date),
            f"{_pacing_emoji(r.pacing_status)} {r.pacing_status}",
            util_pct,
            _fmt_currency(r.current_cpa),
            _fmt_num(r.current_conversions, 1),
            _fmt_pct(r.search_is * 100),
            _fmt_pct(r.lost_is_budget * 100),
            _fmt_pct(r.lost_is_rank * 100),
            f"{_rec_emoji(r.recommendation)} {r.recommendation}",
            _fmt_currency(r.suggested_daily_budget),
            delta_str,
        ])
    sections.append(_render_table(rec_rows, headers=rec_headers))

    # Budget reallocation summary
    total_current = sum(r.current_daily_budget for r in output.recommendations)
    total_suggested = sum(r.suggested_daily_budget for r in output.recommendations)
    sections.append(
        f"\n**Budget Summary:** Current total daily budget: {_fmt_currency(total_current)} → "
        f"Suggested: {_fmt_currency(total_suggested)} "
        f"({'+' if total_suggested >= total_current else ''}{_fmt_currency(total_suggested - total_current)}/day)"
    )
    projected_spend = output.total_spend_to_date + (total_suggested * output.days_remaining)
    sections.append(
        f"**Projected month-end spend:** {_fmt_currency(projected_spend)} "
        f"(budget: {_fmt_currency(output.total_monthly_budget)})"
    )

    # ── 5. Recommendation Reasons ────────────────────────────────────────────
    sections.append("\n## 5. RECOMMENDATION RATIONALE\n")
    for r in output.recommendations:
        emoji = _rec_emoji(r.recommendation)
        sections.append(
            f"**{r.campaign_name}** [{emoji} {r.recommendation}: "
            f"{_fmt_currency(r.current_daily_budget)} → {_fmt_currency(r.suggested_daily_budget)}/day]"
        )
        sections.append(f"  {r.reason}\n")

    # ── 6. Key Insights & Risks ──────────────────────────────────────────────
    if output.key_insights:
        sections.append("\n## 6. KEY INSIGHTS\n")
        for insight in output.key_insights:
            sections.append(f"  • {insight}")

    if output.risks:
        sections.append("\n### RISKS\n")
        for risk in output.risks:
            sections.append(f"  ⚠️  {risk}")

    # ── 7. Action Plan ───────────────────────────────────────────────────────
    if output.action_plan:
        sections.append("\n## 7. FINAL ACTION PLAN\n")
        for i, action in enumerate(output.action_plan, 1):
            sections.append(f"  {i}. {action}")

    sections.append("\n" + "=" * 80)
    return "\n".join(sections)


def _render_table(rows, headers=None) -> str:
    if not rows:
        return "  (no data)"
    if HAS_TABULATE:
        return tabulate(rows, headers=headers or [], tablefmt="github")
    # Fallback: simple pipe table
    all_rows = ([headers] if headers else []) + rows
    col_widths = [max(len(str(r[i])) for r in all_rows) for i in range(len(all_rows[0]))]
    lines = []
    for idx, row in enumerate(all_rows):
        line = " | ".join(str(cell).ljust(col_widths[i]) for i, cell in enumerate(row))
        lines.append(f"| {line} |")
        if idx == 0 and headers:
            lines.append("|" + "|".join("-" * (w + 2) for w in col_widths) + "|")
    return "\n".join(lines)
