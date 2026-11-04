"""Adapted from the professor's Sector Momentum Strategies baseline."""
import numpy as np
import pandas as pd

SECTORS = ['XLK', 'XLF', 'XLV', 'XLE', 'XLI', 'XLP', 'XLY', 'XLC', 'XLRE', 'XLB', 'XLU']


def calculate_factors(prices):
    """Use 253 completed sessions; never fill absent prices implicitly."""
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise ValueError('Prices must have a DatetimeIndex')
    if prices.index.has_duplicates or not prices.index.is_monotonic_increasing:
        raise ValueError('Dates must be unique and increasing')
    if prices.columns.has_duplicates or set(prices.columns) != set(SECTORS):
        raise ValueError('All eleven sector tickers are required exactly once')
    if len(prices) < 253:
        raise ValueError('At least 253 trading sessions are required')
    window = prices.iloc[-253:].astype(float)
    if not np.isfinite(window.to_numpy()).all() or (window <= 0).any().any():
        raise ValueError('Reject missing, nonfinite, or nonpositive prices')
    raw = pd.DataFrame(index=prices.columns)
    raw['momentum_12_1'] = window.iloc[-22] / window.iloc[-253] - 1
    vol = window.pct_change(fill_method=None).iloc[-60:].std() * np.sqrt(252)
    if (vol <= 1e-12).any():
        raise ValueError('Zero volatility cannot produce inverse-volatility scores')
    raw['inv_volatility'] = 1 / vol
    sma = window.iloc[-200:].mean()
    raw['trend_200d'] = window.iloc[-1] / sma - 1
    std = raw.std().replace(0, 1)
    normalized = (raw - raw.mean()) / std
    raw['composite_score'] = normalized.mean(axis=1)
    raw['is_qualified'] = window.iloc[-1] > sma
    raw.loc[~raw.is_qualified, 'composite_score'] = -999.0
    return raw


def allocate_weights(factors, top_n=3):
    """Professor's proportional allocation; all cash when no sectors qualify."""
    if not isinstance(top_n, int) or not 1 <= top_n <= len(SECTORS):
        raise ValueError('top_n must be an integer from 1 to 11')
    eligible = factors.loc[factors.is_qualified, 'composite_score']
    eligible = eligible[np.isfinite(eligible)].sort_index().sort_values(ascending=False, kind='stable').head(top_n)
    if eligible.empty:
        return {'CASH': 1.0}
    positive = eligible - eligible.min() + 0.01
    return {**(positive / positive.sum()).to_dict(), 'CASH': 0.0}
