"""FRED Treasury-spread overlay: inverted curve halves the relative tilt."""
from io import StringIO
import numpy as np
import pandas as pd
import requests

FRED_URL = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=T10Y2Y'


def parse_treasury_spread(text):
    frame = pd.read_csv(StringIO(text), na_values=['.'])
    date_column = 'observation_date' if 'observation_date' in frame else 'date'
    dates = pd.to_datetime(frame[date_column], errors='raise')
    values = pd.to_numeric(frame['T10Y2Y'], errors='raise')
    result = pd.Series(values.to_numpy(), index=pd.DatetimeIndex(dates)).dropna()
    if (result.empty or result.index.hasnans or result.index.has_duplicates
            or not result.index.is_monotonic_increasing or not np.isfinite(result).all()):
        raise ValueError('Invalid Treasury spread history')
    return result


def fetch_treasury_spread():
    response = requests.get(FRED_URL, timeout=30)
    response.raise_for_status()
    return parse_treasury_spread(response.text)


def rate_signal(spread, signal_date):
    day = pd.Timestamp(signal_date)
    # Exclude the signal date because publication time is not recorded in this CSV.
    available = spread.loc[spread.index < day]
    if available.empty or day - available.index[-1] > pd.Timedelta(days=7):
        raise ValueError(f'No recent Treasury spread available before {day.date()}')
    value = float(available.iloc[-1])
    if not np.isfinite(value):
        raise ValueError('Invalid Treasury spread value')
    scale = .5 if value < 0 else 1.
    return {'observation_date': str(available.index[-1].date()), 'spread_pp': value,
            'tilt_multiplier': scale, 'relative_tilt_cap': .1 * scale}
