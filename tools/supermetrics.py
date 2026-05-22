"""Supermetrics REST API client for Google Ads data."""

import time
import requests
from typing import Any


# Supermetrics field IDs for Google Ads (Campaign report type)
CAMPAIGN_FIELDS = [
    "Date",
    "Campaignname",
    "CampaignID",
    "Campaignstatus",
    "AdvertisingChannelType",
    "Cost",
    "Impressions",
    "Clicks",
    "Ctr",
    "CPC",
    "Conversions",
    "ConversionRate",
    "CostPerConversion",
    "ConversionValue",
    "ROAS",
    "dailybudget",
    "SearchImpressionShare",
    "SearchBudgetLostImpressionShare",
    "SearchRankLostImpressionShare",
    "TopImpressionPercentage",
]

# Geographic report fields for location breakdown
GEO_FIELDS = [
    "Date",
    "Campaignname",
    "CampaignID",
    "Cost",
    "Clicks",
    "Conversions",
    "CostPerConversion",
]


class SupermetricsError(Exception):
    pass


class SupermetricsClient:
    """Wraps the Supermetrics Enterprise v2 REST API."""

    BASE_URL = "https://api.supermetrics.com/enterprise/v2"
    POLL_INTERVAL = 3  # seconds between polls
    MAX_POLLS = 60     # 3 minutes max wait

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()

    def _post(self, payload: dict) -> dict:
        url = f"{self.BASE_URL}/query/data/json"
        resp = self.session.post(
            url,
            params={"api_key": self.api_key},
            json={"json": payload},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def _poll(self, schedule_id: str) -> dict:
        url = f"{self.BASE_URL}/query/data/json"
        for attempt in range(self.MAX_POLLS):
            resp = self.session.get(
                url,
                params={"api_key": self.api_key, "schedule_id": schedule_id},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            status = data.get("meta", {}).get("status", "")
            if status == "success":
                return data
            if status in ("error", "failed"):
                msg = data.get("meta", {}).get("error_message", "Unknown error")
                raise SupermetricsError(f"Query failed: {msg}")
            time.sleep(self.POLL_INTERVAL)
        raise SupermetricsError("Timed out waiting for Supermetrics query results")

    def query(
        self,
        ds_accounts: list[str],
        fields: list[str],
        start_date: str,
        end_date: str,
        report_type: str = "Campaign",
        extra_settings: dict | None = None,
    ) -> list[dict]:
        """Submit a query and poll until results are returned."""
        settings: dict[str, Any] = {"report_type": report_type}
        if extra_settings:
            settings.update(extra_settings)

        payload = {
            "ds_id": "AW",
            "ds_accounts": ds_accounts,
            "fields": fields,
            "settings": settings,
            "date_range_type": "custom",
            "start_date": start_date,
            "end_date": end_date,
            "max_rows": 10000,
        }

        result = self._post(payload)
        meta = result.get("meta", {})

        # Synchronous response (some queries return data immediately)
        if meta.get("status") == "success":
            return result.get("data", [])

        # Async – poll for completion
        schedule_id = meta.get("id") or meta.get("schedule_id")
        if not schedule_id:
            raise SupermetricsError(f"No schedule_id in response: {result}")
        result = self._poll(schedule_id)
        return result.get("data", [])

    def fetch_campaign_data(
        self, ds_accounts: list[str], start_date: str, end_date: str
    ) -> list[dict]:
        return self.query(
            ds_accounts=ds_accounts,
            fields=CAMPAIGN_FIELDS,
            start_date=start_date,
            end_date=end_date,
            report_type="Campaign",
        )

    def fetch_geo_data(
        self, ds_accounts: list[str], start_date: str, end_date: str
    ) -> list[dict]:
        return self.query(
            ds_accounts=ds_accounts,
            fields=GEO_FIELDS,
            start_date=start_date,
            end_date=end_date,
            report_type="GeographicView",
        )
