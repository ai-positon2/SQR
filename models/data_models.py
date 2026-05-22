from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DailyRecord:
    date: str
    campaign_name: str
    campaign_id: str
    campaign_status: str
    campaign_type: str
    cost: float
    impressions: int
    clicks: int
    ctr: float
    cpc: float
    conversions: float
    conversion_rate: float
    cpa: float
    conversion_value: float
    roas: float
    daily_budget: float
    search_impression_share: float
    lost_is_budget: float
    lost_is_rank: float
    top_impression_pct: float


@dataclass
class CampaignMetadata:
    campaign_id: str
    campaign_name: str
    campaign_type: str
    campaign_status: str
    daily_budget: float
    monthly_budget: float


@dataclass
class CampaignPacing:
    campaign_id: str
    campaign_name: str
    campaign_type: str
    daily_budget: float
    monthly_budget: float
    spend_to_date: float
    expected_spend_to_date: float
    pacing_diff: float
    pacing_status: str          # "On Track" | "Underspending" | "Overspending"
    required_daily_spend: float
    remaining_budget: float


@dataclass
class CampaignUtilization:
    campaign_id: str
    campaign_name: str
    avg_daily_spend: float
    median_daily_spend: float
    utilization_rate: float     # avg_daily_spend / daily_budget


@dataclass
class CampaignPerformance:
    campaign_id: str
    campaign_name: str
    campaign_type: str
    # Current month
    current_cpa: float
    current_conversions: float
    current_conversion_rate: float
    current_roas: float
    current_cost: float
    # Past month
    past_cpa: float
    past_conversions: float
    past_conversion_rate: float
    past_roas: float
    past_cost: float
    # Impression share
    avg_search_is: float
    avg_lost_is_budget: float
    avg_lost_is_rank: float
    avg_top_impression_pct: float


@dataclass
class CampaignScore:
    campaign_id: str
    campaign_name: str
    conversion_efficiency_score: float
    budget_opportunity_score: float
    utilization_score: float
    pacing_score: float
    volume_score: float
    total_score: float


@dataclass
class BudgetRecommendation:
    campaign_id: str
    campaign_name: str
    campaign_type: str
    current_daily_budget: float
    spend_to_date: float
    expected_spend_to_date: float
    pacing_status: str
    last_month_utilization: float
    current_cpa: float
    current_conversions: float
    search_is: float
    lost_is_budget: float
    lost_is_rank: float
    recommendation: str          # "Increase" | "Maintain" | "Reduce"
    suggested_daily_budget: float
    reason: str


@dataclass
class OptimizerOutput:
    report_date: str
    account_id: str
    days_in_month: int
    days_completed: int
    days_remaining: int
    total_monthly_budget: float
    total_spend_to_date: float
    total_expected_spend: float
    account_pacing_status: str
    total_remaining_budget: float
    required_daily_spend: float
    campaign_pacings: list[CampaignPacing] = field(default_factory=list)
    campaign_performances: list[CampaignPerformance] = field(default_factory=list)
    campaign_utilizations: list[CampaignUtilization] = field(default_factory=list)
    recommendations: list[BudgetRecommendation] = field(default_factory=list)
    key_insights: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    action_plan: list[str] = field(default_factory=list)
