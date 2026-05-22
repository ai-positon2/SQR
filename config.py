import os
from dataclasses import dataclass, field
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass
class Config:
    # Anthropic
    anthropic_api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))
    model: str = "claude-sonnet-4-6"

    # Supermetrics
    supermetrics_api_key: str = field(default_factory=lambda: os.environ.get("SUPERMETRICS_API_KEY", ""))
    supermetrics_base_url: str = "https://api.supermetrics.com/enterprise/v2"

    # Google Ads
    google_ads_account_id: str = field(default_factory=lambda: os.environ.get("GOOGLE_ADS_ACCOUNT_ID", ""))

    # Account-level monthly budget cap (0 = auto-derive from sum of campaign budgets)
    total_monthly_budget: float = field(
        default_factory=lambda: float(os.environ.get("TOTAL_MONTHLY_BUDGET", "0"))
    )

    # Use mock data (for demo/testing without Supermetrics credentials)
    use_mock_data: bool = field(
        default_factory=lambda: os.environ.get("USE_MOCK_DATA", "false").lower() == "true"
    )

    def validate(self) -> list[str]:
        errors = []
        if not self.use_mock_data:
            if not self.supermetrics_api_key:
                errors.append("SUPERMETRICS_API_KEY is required (or set USE_MOCK_DATA=true)")
            if not self.google_ads_account_id:
                errors.append("GOOGLE_ADS_ACCOUNT_ID is required (or set USE_MOCK_DATA=true)")
        # ANTHROPIC_API_KEY may be injected by the runtime — only warn if absent
        # The anthropic SDK will raise its own error if auth fails at call time.
        return errors
