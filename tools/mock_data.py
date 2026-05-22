"""Generates realistic mock Google Ads data for testing the budget optimizer."""

import random
import math
from datetime import date, timedelta

random.seed(42)


def _daily_spend_pattern(base: float, d: date, utilization: float) -> float:
    """Simulate realistic daily spend with weekday/weekend variation and noise."""
    weekday = d.weekday()  # 0=Mon, 6=Sun
    if weekday >= 5:  # weekend
        factor = 0.75
    elif weekday in (0, 4):  # Mon/Fri
        factor = 0.95
    else:  # Tue-Thu peak
        factor = 1.05
    noise = random.gauss(1.0, 0.08)
    return max(0.0, base * utilization * factor * noise)


# Campaign definitions
CAMPAIGNS = [
    {
        "id": "111111111",
        "name": "Brand - Search",
        "type": "Search",
        "status": "ENABLED",
        "daily_budget": 250.0,
        "utilization": 0.87,   # won't always hit budget
        "base_cpa": 34.0,
        "base_conv_rate": 0.052,
        "base_roas": 4.2,
        "search_is": 0.82,
        "lost_is_budget": 0.04,
        "lost_is_rank": 0.12,
        "top_impr_pct": 0.71,
        "cpa_trend": -0.03,    # improving CPA month-over-month
    },
    {
        "id": "222222222",
        "name": "Generic - Search",
        "type": "Search",
        "status": "ENABLED",
        "daily_budget": 500.0,
        "utilization": 0.96,
        "base_cpa": 65.0,
        "base_conv_rate": 0.028,
        "base_roas": 2.1,
        "search_is": 0.44,
        "lost_is_budget": 0.38,
        "lost_is_rank": 0.09,
        "top_impr_pct": 0.35,
        "cpa_trend": 0.08,     # slightly worsening
    },
    {
        "id": "333333333",
        "name": "Competitor - Search",
        "type": "Search",
        "status": "ENABLED",
        "daily_budget": 200.0,
        "utilization": 0.79,
        "base_cpa": 120.0,
        "base_conv_rate": 0.018,
        "base_roas": 1.2,
        "search_is": 0.55,
        "lost_is_budget": 0.09,
        "lost_is_rank": 0.28,
        "top_impr_pct": 0.20,
        "cpa_trend": 0.12,     # worsening CPA
    },
    {
        "id": "444444444",
        "name": "Performance Max - Sales",
        "type": "Performance Max",
        "status": "ENABLED",
        "daily_budget": 400.0,
        "utilization": 0.995,
        "base_cpa": 28.0,
        "base_conv_rate": 0.068,
        "base_roas": 5.1,
        "search_is": 0.0,      # PMax doesn't have traditional SearchIS
        "lost_is_budget": 0.42,
        "lost_is_rank": 0.05,
        "top_impr_pct": 0.58,
        "cpa_trend": -0.05,    # improving
    },
    {
        "id": "555555555",
        "name": "Display - Retargeting",
        "type": "Display",
        "status": "ENABLED",
        "daily_budget": 150.0,
        "utilization": 0.56,   # constrained by audience size, not budget
        "base_cpa": 95.0,
        "base_conv_rate": 0.012,
        "base_roas": 1.5,
        "search_is": 0.0,
        "lost_is_budget": 0.07,
        "lost_is_rank": 0.32,
        "top_impr_pct": 0.0,
        "cpa_trend": 0.15,
    },
]


def _generate_daily_rows(campaign: dict, start: date, end: date, cpa_multiplier: float = 1.0) -> list[dict]:
    rows = []
    current = start

    # Base CPC by campaign type (realistic ranges)
    base_cpc_map = {
        "Search": 2.5,
        "Display": 0.45,
        "Performance Max": 1.8,
        "Video": 0.12,
    }
    base_cpc = base_cpc_map.get(campaign["type"], 2.0)

    while current <= end:
        spend = _daily_spend_pattern(campaign["daily_budget"], current, campaign["utilization"])
        cpa = campaign["base_cpa"] * cpa_multiplier * random.gauss(1.0, 0.10)
        cpa = max(1.0, cpa)
        conversions = spend / cpa

        cpc = base_cpc * random.gauss(1.0, 0.12)
        cpc = max(0.01, cpc)
        clicks = max(0, int(spend / cpc))

        # CTR is typically 2-8% for search, lower for display
        base_ctr_map = {"Search": 0.045, "Display": 0.005, "Performance Max": 0.035, "Video": 0.003}
        base_ctr = base_ctr_map.get(campaign["type"], 0.03)
        ctr = base_ctr * random.gauss(1.0, 0.15)
        ctr = max(0.001, min(0.30, ctr))

        impressions = max(clicks, int(clicks / ctr)) if clicks > 0 else 0
        conv_rate = conversions / clicks if clicks > 0 else 0
        conv_value = conversions * cpa * campaign["base_roas"]
        roas = conv_value / spend if spend > 0 else 0

        noise = random.gauss(1.0, 0.05)
        rows.append({
            "Date": current.strftime("%Y-%m-%d"),
            "Campaignname": campaign["name"],
            "CampaignID": campaign["id"],
            "Campaignstatus": campaign["status"],
            "AdvertisingChannelType": campaign["type"],
            "Cost": round(spend, 2),
            "Impressions": impressions,
            "Clicks": clicks,
            "Ctr": round(ctr * 100, 4),
            "CPC": round(cpc, 4),
            "Conversions": round(conversions, 2),
            "ConversionRate": round(conv_rate * 100, 4),
            "CostPerConversion": round(cpa, 2),
            "ConversionValue": round(conv_value, 2),
            "ROAS": round(roas, 4),
            "dailybudget": campaign["daily_budget"],
            "SearchImpressionShare": round(max(0, campaign["search_is"] * noise), 4),
            "SearchBudgetLostImpressionShare": round(max(0, campaign["lost_is_budget"] * noise), 4),
            "SearchRankLostImpressionShare": round(max(0, campaign["lost_is_rank"] * noise), 4),
            "TopImpressionPercentage": round(max(0, campaign["top_impr_pct"] * noise), 4),
        })
        current += timedelta(days=1)
    return rows


def generate_mock_data(today: date) -> tuple[list[dict], list[dict]]:
    """Returns (current_month_rows, past_month_rows)."""
    # Current month: first of month to today
    curr_start = today.replace(day=1)
    curr_end = today

    # Past month
    past_end = curr_start - timedelta(days=1)
    past_start = past_end.replace(day=1)

    current_rows = []
    past_rows = []

    for camp in CAMPAIGNS:
        # Past month: baseline CPA
        past_rows.extend(_generate_daily_rows(camp, past_start, past_end, cpa_multiplier=1.0))
        # Current month: apply trend
        curr_mult = 1.0 + camp.get("cpa_trend", 0.0)
        current_rows.extend(_generate_daily_rows(camp, curr_start, curr_end, cpa_multiplier=curr_mult))

    return current_rows, past_rows


def generate_mock_geo_data(today: date) -> list[dict]:
    """Returns location-level data for the current month."""
    curr_start = today.replace(day=1)
    locations = [
        ("United States", 0.55),
        ("United Kingdom", 0.18),
        ("Canada", 0.12),
        ("Australia", 0.09),
        ("Other", 0.06),
    ]
    rows = []
    for camp in CAMPAIGNS:
        for loc_name, frac in locations:
            current = curr_start
            while current <= today:
                spend = _daily_spend_pattern(camp["daily_budget"], current, camp["utilization"]) * frac
                cpa = camp["base_cpa"] * (1.0 + camp.get("cpa_trend", 0)) * random.gauss(1.0, 0.15)
                conversions = spend / max(1.0, cpa)
                rows.append({
                    "Date": current.strftime("%Y-%m-%d"),
                    "Campaignname": camp["name"],
                    "CampaignID": camp["id"],
                    "Location": loc_name,
                    "Cost": round(spend, 2),
                    "Clicks": int(spend / 2.5),
                    "Conversions": round(conversions, 2),
                    "CostPerConversion": round(cpa, 2),
                })
                current += timedelta(days=1)
    return rows
