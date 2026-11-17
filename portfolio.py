"""All-eleven-sector research portfolio, with a $100,000 starting budget."""
from pathlib import Path
import numpy as np
import pandas as pd
from sector_tilt import ASSETS, _read_daily_csv, tilt_targets, quarterly_backtest
from compare_backtests import compare_saved_backtest
from strategy import SECTORS
from rates import rate_signal


def load_benchmarks():
    return _read_daily_csv(Path(__file__).parent / 'data/benchmark-weights.csv', SECTORS, positive=True)


def build_portfolio(history, benchmarks, *, treasury_spread, available_on=None, initial_investment=100_000):
    if not np.isfinite(initial_investment) or initial_investment <= 0:
        raise ValueError('Initial investment must be positive and finite')
    if list(history.columns) != ASSETS:
        history = history.loc[:, ASSETS]
    if not np.isfinite(history.to_numpy()).all() or (history <= 0).any().any():
        raise ValueError('Need complete positive finite adjusted prices')
    cutoff = pd.Timestamp(available_on) if available_on is not None else history.index[-1]
    signal = rate_signal(treasury_spread, history.index[-1])
    cap = signal['relative_tilt_cap']
    targets = tilt_targets(history, benchmarks, cap, benchmark_as_of=cutoff)
    # Round the dollar budget once, distributing residual cents deterministically.
    cents = targets.target_weight * initial_investment * 100
    rounded = np.floor(cents).astype(int)
    remainder = int(round(initial_investment * 100)) - int(rounded.sum())
    for ticker in (cents - rounded).sort_values(ascending=False, kind='stable').index[:remainder]:
        rounded.loc[ticker] += 1
    targets['target_dollars'] = rounded / 100
    backtest = quarterly_backtest(history, benchmarks, initial_investment=initial_investment, treasury_spread=treasury_spread)
    comparison = compare_saved_backtest(backtest)
    comparison['metrics'] = {name: comparison['metrics'][name] for name in ('quarterly_tilt_with_rates', 'quarterly_tilt', 'SPY')}
    for metrics in comparison['metrics'].values():
        metrics['ending_value'] = initial_investment * (1 + metrics['total_return'])
    comparison.update(cost_bps=backtest['cost_bps'], initial_investment=initial_investment,
                      rebalance_frequency='quarterly')
    return {'as_of': str(history.index[-1].date()), 'mode': 'DRY_RUN',
            'initial_investment': initial_investment, 'relative_tilt': cap, 'rate_signal': signal,
            'allocation_method': 'relative_tilt_balanced',
            'benchmark_available_date': str(benchmarks.loc[:cutoff].index[-1].date()),
            'benchmark_note': 'Latest bundled index snapshot: November 16, 2026, first observed November 17. Earlier historical snapshots use an assumed 30-day availability lag and include SPY proxies. Weights are dated snapshots, not a live index feed.',
            'weights': targets.target_weight.to_dict(),
            'factors': targets.reset_index().to_dict(orient='records'),
            'benchmark_comparison': comparison}
