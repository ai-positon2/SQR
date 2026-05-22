#!/usr/bin/env python3
"""Google Ads Budget Optimizer — multi-agent AI workflow entry point."""

import argparse
import sys
from config import Config
from agents.orchestrator import BudgetOptimizerOrchestrator


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Google Ads Budget Optimizer — AI-powered budget reallocation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run with mock data (no credentials needed):
  python main.py --mock

  # Run against real Google Ads account:
  python main.py --account-id 123-456-7890 --monthly-budget 50000

  # Run with env vars set in .env file:
  python main.py
""",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        default=False,
        help="Use mock Google Ads data (overrides USE_MOCK_DATA env var)",
    )
    parser.add_argument(
        "--account-id",
        metavar="ID",
        help="Google Ads account ID (overrides GOOGLE_ADS_ACCOUNT_ID env var)",
    )
    parser.add_argument(
        "--monthly-budget",
        type=float,
        metavar="USD",
        help="Total account monthly budget cap in USD (overrides TOTAL_MONTHLY_BUDGET env var)",
    )
    parser.add_argument(
        "--model",
        default=None,
        metavar="MODEL",
        help="Claude model ID to use (default: claude-sonnet-4-6)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    config = Config()

    if args.mock:
        config.use_mock_data = True
    if args.account_id:
        config.google_ads_account_id = args.account_id
    if args.monthly_budget:
        config.total_monthly_budget = args.monthly_budget
    if args.model:
        config.model = args.model

    print("=" * 60, file=sys.stderr)
    print("  Google Ads Budget Optimizer", file=sys.stderr)
    print(f"  Mode: {'MOCK DATA' if config.use_mock_data else 'LIVE DATA'}", file=sys.stderr)
    print(f"  Model: {config.model}", file=sys.stderr)
    print("=" * 60, file=sys.stderr)

    orchestrator = BudgetOptimizerOrchestrator(config)

    try:
        report = orchestrator.run()
        print(report)
    except ValueError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
