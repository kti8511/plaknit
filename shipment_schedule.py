"""User-approved dispatch calendar, distinct from WMS-observed movement dates."""
from datetime import date, timedelta


def dispatch_date(order_date):
    day = date.fromisoformat(order_date)
    days = 7 - day.weekday() if day.weekday() >= 5 else 1
    return (day + timedelta(days=days)).isoformat()
