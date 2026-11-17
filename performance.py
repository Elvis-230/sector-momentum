"""Research comparison adapted from Brandon8886's refresh2.py (7d9cdc2).

Monthly original-strategy signals, next-session close fills, no broker orders.
"""
import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
from strategy import SECTORS, calculate_factors, allocate_weights


def compute_spy_comparison(portfolio_history_df, spy_history_df, risk_free_rate=0.03):
    """Common-date equity curves, including the pre-trade starting value."""
    if not np.isfinite(risk_free_rate) or risk_free_rate <= -1:
        raise ValueError('Invalid annual risk-free rate')
    curves = []
    for frame in (portfolio_history_df, spy_history_df):
        curve = frame.set_index('date')['price'].sort_index().astype(float)
        if (len(curve) < 2 or not isinstance(curve.index, pd.DatetimeIndex)
                or curve.index.has_duplicates or curve.index.hasnans
                or not np.isfinite(curve).all() or (curve <= 0).any()):
            raise ValueError('Need unique dated positive finite equity values')
        curves.append(curve)
    if not curves[0].index.equals(curves[1].index):
        raise ValueError('Portfolio and SPY must use identical dates')
    results = {}
    for name, curve in zip(('Portfolio', 'SPY'), curves):
        total_return = float(curve.iloc[-1] / curve.iloc[0] - 1)
        years = (curve.index[-1] - curve.index[0]).days / 365.25
        if years <= 0:
            raise ValueError('Comparison must span at least one day')
        returns = curve.pct_change(fill_method=None).dropna()
        volatility = float(returns.std() * np.sqrt(252)) if len(returns) > 1 else 0.0
        daily_rf = (1 + risk_free_rate) ** (1 / 252) - 1
        results[name] = {
            'total_return': total_return,
            'cagr': float((1 + total_return) ** (1 / years) - 1),
            'volatility': volatility,
            'sharpe_ratio': float((returns.mean() - daily_rf) * 252 / volatility)
                            if volatility > 1e-12 else None,
            'max_drawdown': float((curve / curve.cummax() - 1).min()),
        }
    return results


def traded_fraction(current, target):
    """Gross security buys plus sells / pre-cost equity; cash is not a trade."""
    return float((target.drop('CASH') - current.drop('CASH')).abs().sum())


def benchmark_comparison(prices, spy, cost_bps=10, risk_free_rate=0.03):
    if not np.isfinite(cost_bps) or not 0 <= cost_bps < 5000:
        raise ValueError('Trading cost must be in [0, 5000) basis points')
    calculate_factors(prices)
    if not prices.index.equals(spy.index):
        raise ValueError('SPY and sector dates must match exactly')
    sessions = mcal.get_calendar('NYSE').schedule(prices.index[0], prices.index[-1]).index
    if not prices.index.equals(sessions):
        raise ValueError('Prices must include every NYSE session')
    data = prices.assign(SPY=spy).astype(float)
    if not np.isfinite(data.to_numpy()).all() or (data <= 0).any().any():
        raise ValueError('Reject missing, nonfinite, or nonpositive historical prices')
    months = data.index.to_period('M')
    targets = {}
    for i in range(252, len(data) - 1):
        if months[i] != months[i + 1]:
            targets[i + 1] = allocate_weights(calculate_factors(prices.iloc[:i + 1]))
    if not targets:
        raise ValueError('Need a month-end signal after warm-up and a next-session close')
    assets = [*SECTORS, 'SPY', 'CASH']
    holdings = pd.DataFrame(0.0, index=['Portfolio', 'SPY'], columns=assets)
    holdings['CASH'] = 1.0
    turnover = {'Portfolio': 0.0, 'SPY': 0.0}
    start = min(targets)
    curve = [{'date': data.index[start - 1], 'Portfolio': 1.0, 'SPY': 1.0}]
    trades = []
    growth = data.pct_change(fill_method=None).add(1).assign(CASH=1.0)
    for i in range(start, len(data)):
        holdings *= growth.iloc[i]
        if i in targets:
            portfolios = {'Portfolio': targets[i]}
            if i == start:
                portfolios['SPY'] = {'SPY': 1.0}
            record = {'signal_date': str(data.index[i - 1].date()),
                      'execution_date': str(data.index[i].date()),
                      'weights': targets[i], 'traded_fraction': {}}
            for name, weights in portfolios.items():
                value = float(holdings.loc[name].sum())
                target = pd.Series(weights).reindex(assets, fill_value=0.0)
                traded = traded_fraction(holdings.loc[name] / value, target)
                turnover[name] += traded
                holdings.loc[name] = value * (1 - traded * cost_bps / 10000) * target
                record['traded_fraction'][name] = traded
            trades.append(record)
        curve.append({'date': data.index[i], **holdings.sum(axis=1).to_dict()})
    history = pd.DataFrame(curve)
    metrics = compute_spy_comparison(
        history[['date', 'Portfolio']].rename(columns={'Portfolio': 'price'}),
        history[['date', 'SPY']].rename(columns={'SPY': 'price'}), risk_free_rate)
    for name in metrics:
        metrics[name]['cumulative_traded_fraction'] = turnover[name]
    return {'metrics': metrics, 'start_date': str(history.date.iloc[0].date()),
            'end_date': str(history.date.iloc[-1].date()), 'cost_bps': cost_bps,
            'risk_free_rate': risk_free_rate, 'rebalance_frequency': 'monthly',
            'turnover_definition': 'Cumulative security buys plus sells / pre-cost equity; includes initial purchases',
            'cost_model': 'Cost applied to pre-cost weight changes; cash earns zero',
            'rebalances': trades}
