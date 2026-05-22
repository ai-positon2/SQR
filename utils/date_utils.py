from datetime import date, timedelta
import calendar


def get_current_month_range(today: date) -> tuple[date, date]:
    start = today.replace(day=1)
    return start, today


def get_past_month_range(today: date) -> tuple[date, date]:
    first_of_current = today.replace(day=1)
    last_of_past = first_of_current - timedelta(days=1)
    first_of_past = last_of_past.replace(day=1)
    return first_of_past, last_of_past


def days_in_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def days_elapsed(today: date) -> int:
    return today.day


def days_remaining(today: date) -> int:
    total = days_in_month(today.year, today.month)
    return total - today.day


def format_date(d: date) -> str:
    return d.strftime("%Y-%m-%d")
