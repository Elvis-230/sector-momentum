"""NYSE session selection shared by the updater and dashboard status."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import pandas as pd
import pandas_market_calendars as mcal


@lru_cache(maxsize=32)
def session_schedule(day):
    return mcal.get_calendar('NYSE').schedule(
        start_date=day-timedelta(days=30), end_date=day)


def latest_completed_session(now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('Current time must include a timezone')
    day = now.astimezone(__import__('zoneinfo').ZoneInfo('America/New_York')).date()
    schedule = session_schedule(day)
    eligible = schedule[schedule.market_close + pd.Timedelta(hours=1) <= pd.Timestamp(now)]
    if eligible.empty:
        raise ValueError('No completed session found')
    return eligible.index[-1].date()
