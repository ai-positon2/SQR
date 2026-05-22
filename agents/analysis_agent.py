"""Agent C — Spend & Metrics Analysis Agent.

Analyses current pacing, historical utilization, and key performance metrics
(CPA, conversion volume, impression share) for each campaign.
"""

import json
import statistics
from datetime import date
import anthropic
from agents.base_agent import BaseAgent
from models.data_models import (
    CampaignMetadata,
    CampaignPacing,
    CampaignUtilization,
    CampaignPerformance,
)
from utils.date_utils import days_in_month, days_elapsed, days_remaining

SYSTEM_PROMPT = """You are the Spend & Metrics Analysis Agent for a Google Ads Budget Optimizer.

You will receive pre-computed pacing, utilization, and performance data for each campaign.
Your job is to interpret these numbers and add qualitative pacing_status labels:
  - "Overspending"  if actual spend > expected spend by more than 5 %
  - "Underspending" if actual spend < expected spend by more than 5 %
  - "On Track"      otherwise

Then return the annotated JSON as-is. Return ONLY the JSON object, no extra text."""


class AnalysisAgent(BaseAgent):
    def __init__(self, client: anthropic.Anthropic, model: str, today: date):
        super().__init__(client, model)
        self.today = today

    # ── Pure Python calculation helpers ─────────────────────────────────────

    def _compute_pacing(
        self, campaign: CampaignMetadata, current_rows: list[dict]
    ) -> CampaignPacing:
        campaign_rows = [
            r for r in current_rows
            if str(r.get("CampaignID")) == campaign.campaign_id
        ]
        spend_to_date = sum(float(r.get("Cost", 0)) for r in campaign_rows)

        total_days = days_in_month(self.today.year, self.today.month)
        elapsed = days_elapsed(self.today)
        remaining = days_remaining(self.today)

        expected = campaign.monthly_budget * (elapsed / total_days)
        diff = spend_to_date - expected
        pct_diff = (diff / expected * 100) if expected > 0 else 0

        if pct_diff > 5:
            status = "Overspending"
        elif pct_diff < -5:
            status = "Underspending"
        else:
            status = "On Track"

        remaining_budget = max(0.0, campaign.monthly_budget - spend_to_date)
        req_daily = remaining_budget / remaining if remaining > 0 else 0

        return CampaignPacing(
            campaign_id=campaign.campaign_id,
            campaign_name=campaign.campaign_name,
            campaign_type=campaign.campaign_type,
            daily_budget=campaign.daily_budget,
            monthly_budget=campaign.monthly_budget,
            spend_to_date=spend_to_date,
            expected_spend_to_date=expected,
            pacing_diff=diff,
            pacing_status=status,
            required_daily_spend=req_daily,
            remaining_budget=remaining_budget,
        )

    def _compute_utilization(
        self, campaign: CampaignMetadata, past_rows: list[dict]
    ) -> CampaignUtilization:
        campaign_rows = [
            r for r in past_rows
            if str(r.get("CampaignID")) == campaign.campaign_id
        ]
        daily_spends = [float(r.get("Cost", 0)) for r in campaign_rows]

        if not daily_spends:
            return CampaignUtilization(
                campaign_id=campaign.campaign_id,
                campaign_name=campaign.campaign_name,
                avg_daily_spend=0.0,
                median_daily_spend=0.0,
                utilization_rate=0.0,
            )

        avg = sum(daily_spends) / len(daily_spends)
        med = statistics.median(daily_spends)
        util = avg / campaign.daily_budget if campaign.daily_budget > 0 else 0

        return CampaignUtilization(
            campaign_id=campaign.campaign_id,
            campaign_name=campaign.campaign_name,
            avg_daily_spend=avg,
            median_daily_spend=med,
            utilization_rate=util,
        )

    def _compute_performance(
        self,
        campaign: CampaignMetadata,
        current_rows: list[dict],
        past_rows: list[dict],
    ) -> CampaignPerformance:
        def aggregate(rows: list[dict], cid: str) -> dict:
            filtered = [r for r in rows if str(r.get("CampaignID")) == cid]
            if not filtered:
                return {}
            total_cost = sum(float(r.get("Cost", 0)) for r in filtered)
            total_conv = sum(float(r.get("Conversions", 0)) for r in filtered)
            total_clicks = sum(int(r.get("Clicks", 0)) for r in filtered)
            total_value = sum(float(r.get("ConversionValue", 0)) for r in filtered)

            cpa = total_cost / total_conv if total_conv > 0 else 0
            cvr = total_conv / total_clicks if total_clicks > 0 else 0
            roas = total_value / total_cost if total_cost > 0 else 0

            # Average impression share metrics (already percentages 0-1 in our data)
            def avg_field(field: str) -> float:
                vals = [float(r.get(field, 0)) for r in filtered if r.get(field) is not None]
                return sum(vals) / len(vals) if vals else 0.0

            return {
                "cost": total_cost,
                "conversions": total_conv,
                "conv_rate": cvr,
                "cpa": cpa,
                "roas": roas,
                "search_is": avg_field("SearchImpressionShare"),
                "lost_is_budget": avg_field("SearchBudgetLostImpressionShare"),
                "lost_is_rank": avg_field("SearchRankLostImpressionShare"),
                "top_impr": avg_field("TopImpressionPercentage"),
            }

        curr = aggregate(current_rows, campaign.campaign_id)
        past = aggregate(past_rows, campaign.campaign_id)

        return CampaignPerformance(
            campaign_id=campaign.campaign_id,
            campaign_name=campaign.campaign_name,
            campaign_type=campaign.campaign_type,
            current_cpa=curr.get("cpa", 0),
            current_conversions=curr.get("conversions", 0),
            current_conversion_rate=curr.get("conv_rate", 0),
            current_roas=curr.get("roas", 0),
            current_cost=curr.get("cost", 0),
            past_cpa=past.get("cpa", 0),
            past_conversions=past.get("conversions", 0),
            past_conversion_rate=past.get("conv_rate", 0),
            past_roas=past.get("roas", 0),
            past_cost=past.get("cost", 0),
            avg_search_is=curr.get("search_is", 0),
            avg_lost_is_budget=curr.get("lost_is_budget", 0),
            avg_lost_is_rank=curr.get("lost_is_rank", 0),
            avg_top_impression_pct=curr.get("top_impr", 0),
        )

    # ── Tool definitions (passed to Claude for interpretation) ───────────────

    TOOLS = [
        {
            "name": "classify_pacing_status",
            "description": (
                "Classify a campaign's pacing status based on the percentage difference "
                "between actual and expected spend. Returns 'Overspending', 'Underspending', "
                "or 'On Track'."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "spend_to_date": {"type": "number"},
                    "expected_spend": {"type": "number"},
                },
                "required": ["spend_to_date", "expected_spend"],
            },
        }
    ]

    @staticmethod
    def _classify_pacing(spend_to_date: float, expected_spend: float) -> dict:
        if expected_spend <= 0:
            return {"status": "On Track"}
        pct = (spend_to_date - expected_spend) / expected_spend * 100
        if pct > 5:
            return {"status": "Overspending", "pct_diff": round(pct, 2)}
        if pct < -5:
            return {"status": "Underspending", "pct_diff": round(pct, 2)}
        return {"status": "On Track", "pct_diff": round(pct, 2)}

    def run(
        self,
        campaigns: list[CampaignMetadata],
        raw_data: dict,
    ) -> tuple[list[CampaignPacing], list[CampaignUtilization], list[CampaignPerformance]]:
        current_rows = raw_data.get("current_month_data", [])
        past_rows = raw_data.get("past_month_data", [])

        pacings: list[CampaignPacing] = []
        utilizations: list[CampaignUtilization] = []
        performances: list[CampaignPerformance] = []

        for camp in campaigns:
            pacings.append(self._compute_pacing(camp, current_rows))
            utilizations.append(self._compute_utilization(camp, past_rows))
            performances.append(self._compute_performance(camp, current_rows, past_rows))

        # Use Claude to validate and annotate pacing statuses
        pacing_summary = [
            {
                "campaign_name": p.campaign_name,
                "spend_to_date": round(p.spend_to_date, 2),
                "expected_spend_to_date": round(p.expected_spend_to_date, 2),
                "pacing_diff": round(p.pacing_diff, 2),
                "computed_status": p.pacing_status,
            }
            for p in pacings
        ]

        handlers = {
            "classify_pacing_status": lambda spend_to_date, expected_spend: (
                self._classify_pacing(spend_to_date, expected_spend)
            )
        }

        user_msg = (
            "Validate and confirm the pacing status for each campaign. "
            "Use the classify_pacing_status tool if you need to verify any campaign. "
            "Return the validated pacing data as JSON array with fields: "
            "campaign_name, pacing_status.\n\n"
            f"```json\n{json.dumps(pacing_summary, indent=2)}\n```"
        )

        # Use Claude to confirm statuses (also validates our Python logic)
        self._run_loop(SYSTEM_PROMPT, user_msg, self.TOOLS, handlers)

        return pacings, utilizations, performances
