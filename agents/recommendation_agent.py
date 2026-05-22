"""Agent D — Budget Recommendation Agent.

Uses analysis outputs to recommend optimal daily budget adjustments for each
campaign for the remaining days of the month.

Primary metric: Cost Per Conversion (CPA). Lower CPA = better efficiency.
"""

import json
from datetime import date
import anthropic
from agents.base_agent import BaseAgent
from utils.json_utils import extract_json as _extract_json
from models.data_models import (
    CampaignMetadata,
    CampaignPacing,
    CampaignUtilization,
    CampaignPerformance,
    BudgetRecommendation,
    OptimizerOutput,
)
from utils.date_utils import days_in_month, days_elapsed, days_remaining

SYSTEM_PROMPT = """You are the Budget Recommendation Agent for a Google Ads Budget Optimizer.

Your role is to recommend daily budget adjustments for Google Ads campaigns to maximise
conversions and minimise Cost Per Acquisition (CPA).

## Decision Framework

### INCREASE budget when ALL of:
- CPA is at or below target (or significantly better than past month)
- Lost IS due to budget is high (≥ 20%) — indicates untapped opportunity
- Historical utilization is high (≥ 85%) — campaign can spend more

### MAINTAIN budget when:
- Campaign is on track or pacing is close
- CPA is acceptable and there's limited budget-driven lost IS
- No strong signal to change

### REDUCE budget when ANY of:
- CPA is significantly worse than past month (> 15% increase)
- Very low utilization (< 60%) AND low conversions — demand-limited
- Severely overspending with poor CPA

## Budget Constraints
- Total suggested daily spend across ALL campaigns MUST NOT exceed
  `remaining_budget_total / days_remaining`
- Redistribute freed budget from reduced campaigns to high-performers

## Scoring Guide (for tie-breaking)
- Conversion Efficiency (CPA vs target): 30%
- Budget Opportunity (Lost IS due to budget): 25%
- Historical Spend Utilization: 20%
- Current Month Pacing: 15%
- Conversion Volume: 10%

## Output Format
Return a JSON object with:
{
  "recommendations": [
    {
      "campaign_id": "...",
      "campaign_name": "...",
      "campaign_type": "...",
      "recommendation": "Increase|Maintain|Reduce",
      "suggested_daily_budget": <number>,
      "reason": "<1-2 sentence explanation>"
    }
  ],
  "key_insights": ["insight1", "insight2", ...],
  "risks": ["risk1", ...],
  "action_plan": ["step1", "step2", ...]
}

Return ONLY the JSON object."""


class RecommendationAgent(BaseAgent):
    def __init__(self, client: anthropic.Anthropic, model: str, today: date):
        super().__init__(client, model)
        self.today = today

    TOOLS = [
        {
            "name": "calculate_campaign_score",
            "description": (
                "Calculate a weighted budget priority score for a campaign (0-100). "
                "Higher score = higher priority for budget increase."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "current_cpa": {"type": "number", "description": "Current month CPA"},
                    "past_cpa": {"type": "number", "description": "Past month CPA"},
                    "lost_is_budget": {"type": "number", "description": "Lost IS due to budget (0-1)"},
                    "utilization_rate": {"type": "number", "description": "Historical spend utilization (0-1)"},
                    "pacing_status": {"type": "string", "description": "On Track|Underspending|Overspending"},
                    "current_conversions": {"type": "number"},
                    "past_conversions": {"type": "number"},
                },
                "required": ["current_cpa", "past_cpa", "lost_is_budget", "utilization_rate",
                              "pacing_status", "current_conversions", "past_conversions"],
            },
        },
        {
            "name": "validate_budget_constraint",
            "description": (
                "Validate that the total suggested daily budgets do not exceed "
                "the maximum allowed daily spend for remaining days."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "suggested_budgets": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "campaign_name": {"type": "string"},
                                "suggested_daily_budget": {"type": "number"},
                            },
                        },
                    },
                    "max_daily_spend": {"type": "number"},
                },
                "required": ["suggested_budgets", "max_daily_spend"],
            },
        },
    ]

    @staticmethod
    def _calculate_score(
        current_cpa: float,
        past_cpa: float,
        lost_is_budget: float,
        utilization_rate: float,
        pacing_status: str,
        current_conversions: float,
        past_conversions: float,
    ) -> dict:
        # Conversion efficiency (30%): lower CPA relative to past = better
        if past_cpa > 0 and current_cpa > 0:
            cpa_ratio = past_cpa / current_cpa  # >1 means improving
            efficiency = min(1.0, max(0.0, (cpa_ratio - 0.5) / 1.5))
        else:
            efficiency = 0.5
        efficiency_score = efficiency * 30

        # Budget opportunity (25%): high lost IS from budget = big opportunity
        opportunity_score = min(1.0, lost_is_budget) * 25

        # Historical utilization (20%): high util = can spend budget
        utilization_score = min(1.0, utilization_rate) * 20

        # Pacing (15%): underspending is ok, overspending with bad CPA is risky
        pacing_map = {"On Track": 1.0, "Underspending": 0.7, "Overspending": 0.4}
        pacing_score = pacing_map.get(pacing_status, 0.7) * 15

        # Volume (10%): more conversions = more proven value
        if past_conversions > 0:
            vol_ratio = min(1.5, current_conversions / past_conversions)
            vol_score = (vol_ratio / 1.5) * 10
        else:
            vol_score = 5.0 if current_conversions > 0 else 0.0

        total = efficiency_score + opportunity_score + utilization_score + pacing_score + vol_score

        return {
            "total_score": round(total, 2),
            "breakdown": {
                "conversion_efficiency": round(efficiency_score, 2),
                "budget_opportunity": round(opportunity_score, 2),
                "utilization": round(utilization_score, 2),
                "pacing": round(pacing_score, 2),
                "volume": round(vol_score, 2),
            },
        }

    @staticmethod
    def _validate_constraint(suggested_budgets: list[dict], max_daily_spend: float) -> dict:
        total = sum(b.get("suggested_daily_budget", 0) for b in suggested_budgets)
        return {
            "total_suggested_daily": round(total, 2),
            "max_daily_spend": round(max_daily_spend, 2),
            "within_constraint": total <= max_daily_spend * 1.02,  # 2% tolerance
            "overage": max(0.0, round(total - max_daily_spend, 2)),
        }

    def run(
        self,
        campaigns: list[CampaignMetadata],
        pacings: list[CampaignPacing],
        utilizations: list[CampaignUtilization],
        performances: list[CampaignPerformance],
        total_monthly_budget: float,
        total_spend_to_date: float,
    ) -> tuple[list[BudgetRecommendation], list[str], list[str], list[str]]:

        remaining_budget = max(0.0, total_monthly_budget - total_spend_to_date)
        remaining_days = days_remaining(self.today)
        max_daily = remaining_budget / remaining_days if remaining_days > 0 else 0

        # Index lookups
        pacing_map = {p.campaign_id: p for p in pacings}
        util_map = {u.campaign_id: u for u in utilizations}
        perf_map = {p.campaign_id: p for p in performances}

        # Build combined context for Claude
        context_rows = []
        for camp in campaigns:
            p = pacing_map.get(camp.campaign_id)
            u = util_map.get(camp.campaign_id)
            perf = perf_map.get(camp.campaign_id)
            if not (p and u and perf):
                continue
            context_rows.append({
                "campaign_id": camp.campaign_id,
                "campaign_name": camp.campaign_name,
                "campaign_type": camp.campaign_type,
                "current_daily_budget": camp.daily_budget,
                "monthly_budget": camp.monthly_budget,
                "spend_to_date": round(p.spend_to_date, 2),
                "expected_spend_to_date": round(p.expected_spend_to_date, 2),
                "pacing_status": p.pacing_status,
                "remaining_budget": round(p.remaining_budget, 2),
                "required_daily_spend": round(p.required_daily_spend, 2),
                "utilization_rate": round(u.utilization_rate, 4),
                "avg_daily_spend": round(u.avg_daily_spend, 2),
                "current_cpa": round(perf.current_cpa, 2),
                "past_cpa": round(perf.past_cpa, 2),
                "current_conversions": round(perf.current_conversions, 1),
                "past_conversions": round(perf.past_conversions, 1),
                "current_conversion_rate": round(perf.current_conversion_rate * 100, 4),
                "current_roas": round(perf.current_roas, 2),
                "avg_search_is": round(perf.avg_search_is * 100, 2),
                "avg_lost_is_budget": round(perf.avg_lost_is_budget * 100, 2),
                "avg_lost_is_rank": round(perf.avg_lost_is_rank * 100, 2),
            })

        handlers = {
            "calculate_campaign_score": self._calculate_score,
            "validate_budget_constraint": self._validate_constraint,
        }

        user_msg = (
            f"Generate budget recommendations for the remaining {remaining_days} days of this month.\n"
            f"Account remaining budget: ${remaining_budget:,.2f}\n"
            f"Maximum total daily spend allowed: ${max_daily:,.2f}/day\n\n"
            "Campaign data:\n"
            f"```json\n{json.dumps(context_rows, indent=2)}\n```\n\n"
            "Use calculate_campaign_score for each campaign to help prioritise, "
            "then use validate_budget_constraint before finalising. "
            "Return JSON as specified."
        )

        raw = self._run_loop(SYSTEM_PROMPT, user_msg, self.TOOLS, handlers)

        # Parse Claude's output — find JSON object regardless of surrounding prose
        parsed = _extract_json(raw, default={"recommendations": [], "key_insights": [], "risks": [], "action_plan": []})

        # Map parsed recommendations back to BudgetRecommendation objects
        rec_list: list[BudgetRecommendation] = []
        for item in parsed.get("recommendations", []):
            cid = str(item.get("campaign_id", ""))
            p = pacing_map.get(cid)
            u = util_map.get(cid)
            perf = perf_map.get(cid)
            camp = next((c for c in campaigns if c.campaign_id == cid), None)
            if not (p and u and perf and camp):
                continue
            rec_list.append(
                BudgetRecommendation(
                    campaign_id=cid,
                    campaign_name=camp.campaign_name,
                    campaign_type=camp.campaign_type,
                    current_daily_budget=camp.daily_budget,
                    spend_to_date=p.spend_to_date,
                    expected_spend_to_date=p.expected_spend_to_date,
                    pacing_status=p.pacing_status,
                    last_month_utilization=u.utilization_rate,
                    current_cpa=perf.current_cpa,
                    current_conversions=perf.current_conversions,
                    search_is=perf.avg_search_is,
                    lost_is_budget=perf.avg_lost_is_budget,
                    lost_is_rank=perf.avg_lost_is_rank,
                    recommendation=item.get("recommendation", "Maintain"),
                    suggested_daily_budget=float(item.get("suggested_daily_budget", camp.daily_budget)),
                    reason=item.get("reason", ""),
                )
            )

        return (
            rec_list,
            parsed.get("key_insights", []),
            parsed.get("risks", []),
            parsed.get("action_plan", []),
        )
