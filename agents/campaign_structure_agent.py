"""Agent B — Campaign Structure Agent.

Processes raw Google Ads data to extract campaign metadata:
name, ID, type, status, daily/monthly budget, and budget history.
"""

import json
from datetime import date
import anthropic
from agents.base_agent import BaseAgent
from utils.json_utils import extract_json as _extract_json
from models.data_models import CampaignMetadata
from utils.date_utils import days_in_month

SYSTEM_PROMPT = """You are the Campaign Structure Agent for a Google Ads Budget Optimizer.

Your role is to extract and organise campaign metadata from raw performance data.
For each unique campaign, produce:
  - campaign_id
  - campaign_name
  - campaign_type   (Search, Display, Performance Max, Video, Shopping, etc.)
  - campaign_status (ENABLED, PAUSED, REMOVED)
  - daily_budget    (most recent daily budget seen in the data, in dollars)
  - monthly_budget  (daily_budget × days_in_month)

Rules:
- Use the most recent daily_budget value if it varies across dates.
- Ignore campaigns with status = REMOVED unless they had spend this month.
- Return a JSON array of campaign objects. No extra text."""


class CampaignStructureAgent(BaseAgent):
    def __init__(self, client: anthropic.Anthropic, model: str, today: date):
        super().__init__(client, model)
        self.today = today
        self._days_in_month = days_in_month(today.year, today.month)

    TOOLS = [
        {
            "name": "get_campaign_budget_history",
            "description": (
                "Given a list of daily campaign records, returns the budget history "
                "for a specific campaign_id: a list of {date, daily_budget} objects."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "campaign_id": {"type": "string", "description": "Campaign ID to look up"},
                    "records": {
                        "type": "array",
                        "items": {"type": "object"},
                        "description": "Raw daily performance records",
                    },
                },
                "required": ["campaign_id", "records"],
            },
        }
    ]

    @staticmethod
    def _get_campaign_budget_history(campaign_id: str, records: list[dict]) -> dict:
        history = [
            {"date": r["Date"], "daily_budget": r.get("dailybudget", 0)}
            for r in records
            if str(r.get("CampaignID")) == str(campaign_id)
        ]
        history.sort(key=lambda x: x["date"])
        return {"history": history}

    def run(self, raw_data: dict) -> list[CampaignMetadata]:
        current_rows = raw_data.get("current_month_data", [])
        past_rows = raw_data.get("past_month_data", [])
        all_rows = current_rows + past_rows

        handlers = {
            "get_campaign_budget_history": lambda campaign_id, records: (
                self._get_campaign_budget_history(campaign_id, records)
            )
        }

        # Build a compact summary of unique campaigns for Claude
        seen: dict[str, dict] = {}
        for r in all_rows:
            cid = str(r.get("CampaignID", ""))
            if cid not in seen or r.get("Date", "") > seen[cid].get("Date", ""):
                seen[cid] = r

        compact = [
            {
                "CampaignID": v["CampaignID"],
                "Campaignname": v["Campaignname"],
                "AdvertisingChannelType": v.get("AdvertisingChannelType", ""),
                "Campaignstatus": v.get("Campaignstatus", ""),
                "dailybudget": v.get("dailybudget", 0),
                "Date": v.get("Date", ""),
            }
            for v in seen.values()
        ]

        user_msg = (
            f"Extract campaign metadata from the following latest records "
            f"(one per campaign). Days in current month: {self._days_in_month}.\n\n"
            f"```json\n{json.dumps(compact, indent=2)}\n```\n\n"
            "Return a JSON array with one object per campaign."
        )

        raw = self._run_loop(SYSTEM_PROMPT, user_msg, self.TOOLS, handlers)

        campaigns_raw = _extract_json(raw, default=None)
        if not isinstance(campaigns_raw, list):
            # Fallback: build directly from compact
            campaigns_raw = [
                {
                    "campaign_id": c["CampaignID"],
                    "campaign_name": c["Campaignname"],
                    "campaign_type": c["AdvertisingChannelType"],
                    "campaign_status": c["Campaignstatus"],
                    "daily_budget": c["dailybudget"],
                    "monthly_budget": c["dailybudget"] * self._days_in_month,
                }
                for c in compact
            ]

        result = []
        for c in campaigns_raw:
            daily = float(c.get("daily_budget", 0))
            result.append(
                CampaignMetadata(
                    campaign_id=str(c.get("campaign_id", "")),
                    campaign_name=c.get("campaign_name", ""),
                    campaign_type=c.get("campaign_type", ""),
                    campaign_status=c.get("campaign_status", ""),
                    daily_budget=daily,
                    monthly_budget=daily * self._days_in_month,
                )
            )
        return result
