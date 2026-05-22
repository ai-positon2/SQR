"""Main orchestrator — coordinates all four agents in sequence."""

import sys
from datetime import date
import anthropic
from config import Config
from agents.data_fetch_agent import DataFetchAgent
from agents.campaign_structure_agent import CampaignStructureAgent
from agents.analysis_agent import AnalysisAgent
from agents.recommendation_agent import RecommendationAgent
from models.data_models import OptimizerOutput
from tools.supermetrics import SupermetricsClient
from utils.date_utils import (
    days_in_month,
    days_elapsed,
    days_remaining,
    format_date,
    get_current_month_range,
    get_past_month_range,
)
from utils.formatter import format_report


class BudgetOptimizerOrchestrator:
    def __init__(self, config: Config):
        self.config = config
        self.today = date.today()

    def _print_step(self, step: int, name: str) -> None:
        print(f"\n[Step {step}/4] {name}...", file=sys.stderr, flush=True)

    def run(self) -> str:
        config = self.config
        today = self.today

        # Validate configuration
        errors = config.validate()
        if errors:
            lines = "\n".join(f"  • {e}" for e in errors)
            raise ValueError(f"Configuration errors:\n{lines}")

        # Build Anthropic client
        # 1. Prefer explicit API key from config
        # 2. Fall back to Claude Code session ingress token (cloud environment)
        api_key = config.anthropic_api_key or None
        auth_token = None
        if not api_key:
            import os
            session_token_file = os.environ.get(
                "CLAUDE_SESSION_INGRESS_TOKEN_FILE", ""
            )
            if session_token_file:
                try:
                    with open(session_token_file) as f:
                        token = f.read().strip()
                    if token.startswith("sk-ant-si-"):
                        auth_token = token
                except OSError:
                    pass

        if auth_token:
            anthropic_client = anthropic.Anthropic(auth_token=auth_token)
        else:
            anthropic_client = anthropic.Anthropic(api_key=api_key)

        # Build Supermetrics client (None if using mock data)
        sm_client = None
        if not config.use_mock_data:
            sm_client = SupermetricsClient(config.supermetrics_api_key)

        account_ids = [config.google_ads_account_id] if config.google_ads_account_id else []

        # ── Step 1: Data Fetch ───────────────────────────────────────────────
        self._print_step(1, "Data Fetch Agent — fetching Google Ads data")
        data_agent = DataFetchAgent(
            client=anthropic_client,
            model=config.model,
            supermetrics_client=sm_client,
            account_ids=account_ids,
            use_mock=config.use_mock_data,
            today=today,
        )
        raw_data = data_agent.run()

        print(
            f"         Fetched {len(raw_data.get('current_month_data', []))} current-month rows, "
            f"{len(raw_data.get('past_month_data', []))} past-month rows.",
            file=sys.stderr,
        )

        # ── Step 2: Campaign Structure ───────────────────────────────────────
        self._print_step(2, "Campaign Structure Agent — extracting campaign metadata")
        structure_agent = CampaignStructureAgent(
            client=anthropic_client,
            model=config.model,
            today=today,
        )
        campaigns = structure_agent.run(raw_data)
        print(f"         Found {len(campaigns)} campaigns.", file=sys.stderr)

        # ── Step 3: Spend & Metrics Analysis ────────────────────────────────
        self._print_step(3, "Analysis Agent — pacing, utilization, and performance analysis")
        analysis_agent = AnalysisAgent(
            client=anthropic_client,
            model=config.model,
            today=today,
        )
        pacings, utilizations, performances = analysis_agent.run(campaigns, raw_data)

        # ── Compute account-level budget totals ──────────────────────────────
        total_monthly_budget = config.total_monthly_budget
        if total_monthly_budget <= 0:
            # Derive from sum of campaign monthly budgets
            total_monthly_budget = sum(c.monthly_budget for c in campaigns)

        total_spend_to_date = sum(p.spend_to_date for p in pacings)
        total_expected = total_monthly_budget * (days_elapsed(today) / days_in_month(today.year, today.month))
        pacing_diff = total_spend_to_date - total_expected

        if pacing_diff / max(1, total_expected) * 100 > 5:
            account_pacing = "Overspending"
        elif pacing_diff / max(1, total_expected) * 100 < -5:
            account_pacing = "Underspending"
        else:
            account_pacing = "On Track"

        remaining_budget = max(0.0, total_monthly_budget - total_spend_to_date)
        remaining_days = days_remaining(today)
        required_daily = remaining_budget / remaining_days if remaining_days > 0 else 0

        # ── Step 4: Budget Recommendations ───────────────────────────────────
        self._print_step(4, "Recommendation Agent — generating budget recommendations")
        rec_agent = RecommendationAgent(
            client=anthropic_client,
            model=config.model,
            today=today,
        )
        recommendations, key_insights, risks, action_plan = rec_agent.run(
            campaigns=campaigns,
            pacings=pacings,
            utilizations=utilizations,
            performances=performances,
            total_monthly_budget=total_monthly_budget,
            total_spend_to_date=total_spend_to_date,
        )

        # ── Assemble final output ────────────────────────────────────────────
        output = OptimizerOutput(
            report_date=format_date(today),
            account_id=config.google_ads_account_id or "mock-account",
            days_in_month=days_in_month(today.year, today.month),
            days_completed=days_elapsed(today),
            days_remaining=remaining_days,
            total_monthly_budget=total_monthly_budget,
            total_spend_to_date=total_spend_to_date,
            total_expected_spend=total_expected,
            account_pacing_status=account_pacing,
            total_remaining_budget=remaining_budget,
            required_daily_spend=required_daily,
            campaign_pacings=pacings,
            campaign_performances=performances,
            campaign_utilizations=utilizations,
            recommendations=recommendations,
            key_insights=key_insights,
            risks=risks,
            action_plan=action_plan,
        )

        return format_report(output)
