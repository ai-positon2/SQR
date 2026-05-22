"""Agent A — Data Fetch Agent.

Fetches current-month and past-month Google Ads campaign data from Supermetrics.
"""

import json
from datetime import date
import anthropic
from agents.base_agent import BaseAgent
from utils.json_utils import extract_json as _extract_json
from tools.supermetrics import SupermetricsClient, CAMPAIGN_FIELDS, GEO_FIELDS
from tools.mock_data import generate_mock_data, generate_mock_geo_data
from utils.date_utils import (
    get_current_month_range,
    get_past_month_range,
    format_date,
)

SYSTEM_PROMPT = """You are the Data Fetch Agent for a Google Ads Budget Optimizer.

Your role is to retrieve all necessary Google Ads performance data using the available tools.
You must:
1. Fetch current-month campaign performance data (day-by-day).
2. Fetch past-month campaign performance data (day-by-day).
3. Optionally fetch location-level performance data.

Always call all three fetch tools, then return a JSON object with keys:
  - current_month_data: list of daily campaign records
  - past_month_data:    list of daily campaign records
  - geo_data:           list of location records (may be empty)
  - metadata:           { current_start, current_end, past_start, past_end }

Return ONLY the JSON object, no additional text."""


class DataFetchAgent(BaseAgent):
    def __init__(
        self,
        client: anthropic.Anthropic,
        model: str,
        supermetrics_client: SupermetricsClient | None,
        account_ids: list[str],
        use_mock: bool,
        today: date,
    ):
        super().__init__(client, model)
        self.sm_client = supermetrics_client
        self.account_ids = account_ids
        self.use_mock = use_mock
        self.today = today

        curr_start, curr_end = get_current_month_range(today)
        past_start, past_end = get_past_month_range(today)
        self._dates = {
            "current_start": format_date(curr_start),
            "current_end": format_date(curr_end),
            "past_start": format_date(past_start),
            "past_end": format_date(past_end),
        }

        # Pre-load mock data so handlers can serve it instantly
        if use_mock:
            self._mock_current, self._mock_past = generate_mock_data(today)
            self._mock_geo = generate_mock_geo_data(today)

    # ── Tool handlers ────────────────────────────────────────────────────────

    def _fetch_current_month(self) -> dict:
        if self.use_mock:
            return {"rows": self._mock_current, "row_count": len(self._mock_current)}
        rows = self.sm_client.fetch_campaign_data(
            self.account_ids,
            self._dates["current_start"],
            self._dates["current_end"],
        )
        return {"rows": rows, "row_count": len(rows)}

    def _fetch_past_month(self) -> dict:
        if self.use_mock:
            return {"rows": self._mock_past, "row_count": len(self._mock_past)}
        rows = self.sm_client.fetch_campaign_data(
            self.account_ids,
            self._dates["past_start"],
            self._dates["past_end"],
        )
        return {"rows": rows, "row_count": len(rows)}

    def _fetch_geo_data(self) -> dict:
        if self.use_mock:
            return {"rows": self._mock_geo, "row_count": len(self._mock_geo)}
        try:
            rows = self.sm_client.fetch_geo_data(
                self.account_ids,
                self._dates["current_start"],
                self._dates["current_end"],
            )
        except Exception:
            rows = []
        return {"rows": rows, "row_count": len(rows)}

    # ── Tool definitions ─────────────────────────────────────────────────────

    TOOLS = [
        {
            "name": "fetch_current_month_data",
            "description": (
                "Fetch day-wise campaign performance data for the current month "
                "(from the 1st to today). Returns Cost, Impressions, Clicks, CTR, CPC, "
                "Conversions, CPA, Conversion Rate, Conversion Value, ROAS, Daily Budget, "
                "Search IS, Lost IS Budget, Lost IS Rank, Top Impression %."
            ),
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "fetch_past_month_data",
            "description": (
                "Fetch day-wise campaign performance data for the full previous month. "
                "Used for trend analysis and historical utilization calculation."
            ),
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
        {
            "name": "fetch_geo_data",
            "description": (
                "Fetch location-level campaign performance data for the current month. "
                "Returns Cost, Clicks, Conversions, CPA broken down by geographic location."
            ),
            "input_schema": {"type": "object", "properties": {}, "required": []},
        },
    ]

    def run(self) -> dict:
        """Fetch all data and return structured dict."""
        user_msg = (
            f"Fetch all Google Ads performance data.\n"
            f"Current month: {self._dates['current_start']} to {self._dates['current_end']}\n"
            f"Past month:    {self._dates['past_start']} to {self._dates['past_end']}\n\n"
            "Call all three fetch tools and return the combined JSON."
        )

        handlers = {
            "fetch_current_month_data": self._fetch_current_month,
            "fetch_past_month_data": self._fetch_past_month,
            "fetch_geo_data": self._fetch_geo_data,
        }

        raw = self._run_loop(SYSTEM_PROMPT, user_msg, self.TOOLS, handlers)

        # Parse JSON from Claude's response (may include prose around the JSON)
        fallback = {
            "current_month_data": self._mock_current if self.use_mock else [],
            "past_month_data": self._mock_past if self.use_mock else [],
            "geo_data": self._mock_geo if self.use_mock else [],
            "metadata": self._dates,
        }
        data = _extract_json(raw, default=fallback)

        data.setdefault("metadata", self._dates)
        return data
