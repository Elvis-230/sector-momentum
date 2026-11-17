"""Compare saved quarterly simulations with SPY, without synthetic fallbacks.

Integrates Brandon8886's comparison/turnover work from commit f764c17.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
from performance import compute_spy_comparison


def compare_saved_backtest(result, risk_free_rate=0.03):
    """Read sector_tilt.py output; turnover is its cumulative gross traded fraction."""
    history = pd.DataFrame(result['equity_curve'])
    history['date'] = pd.to_datetime(history['date'], errors='raise')
    if history.empty or history['date'].duplicated().any() or not history['date'].is_monotonic_increasing:
        raise ValueError('Equity curve must have unique ascending dates')
    first_trade = result['rebalances'][0]
    first_fill = pd.Timestamp(first_trade['execution_date'])
    start = pd.Timestamp(first_trade['signal_date'])
    if history.date.iloc[0] != first_fill or start >= first_fill:
        raise ValueError('Curve must start at the first execution; signal must precede execution')
    # quarterly_backtest records post-cost equity beginning at the first fill.
    # Restore its initial 1.0 observation to include the initial trading cost.
    columns = list(history.columns.drop('date'))
    if 'SPY' not in columns or len(columns) < 2:
        raise ValueError('Need SPY and at least one strategy')
    history = pd.concat([pd.DataFrame([{'date': start, **dict.fromkeys(columns, 1.0)}]), history], ignore_index=True)
    expected = mcal.get_calendar('NYSE').schedule(start, history.date.iloc[-1]).index
    if not pd.DatetimeIndex(history.date).equals(expected):
        raise ValueError('Equity curves must cover every NYSE session from signal through end date')
    spy = history[['date', 'SPY']].rename(columns={'SPY': 'price'})
    comparisons = {}
    for name in columns:
        frame = history[['date', name]].rename(columns={name: 'price'})
        metrics = compute_spy_comparison(frame, spy, risk_free_rate)['Portfolio']
        turnover = float(result['metrics'][name]['cumulative_traded_fraction'])
        if not np.isfinite(turnover) or turnover < 0:
            raise ValueError('Cumulative traded fraction must be finite and nonnegative')
        metrics['cumulative_traded_fraction'] = turnover
        comparisons[name] = metrics
    return {'start_date': str(start.date()), 'end_date': str(history.date.iloc[-1].date()),
            'risk_free_rate': risk_free_rate,
            'turnover_definition': 'Cumulative security buys plus sells / pre-cost equity; includes initial purchases; not annualized',
            'metrics': comparisons}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backtest-json', required=True, help='JSON produced by sector_tilt.py --backtest')
    parser.add_argument('--output', default='strategy_vs_spy_comparison.csv')
    parser.add_argument('--risk-free-rate', type=float, default=.03)
    args = parser.parse_args()
    try:
        result = compare_saved_backtest(json.loads(Path(args.backtest_json).read_text()), args.risk_free_rate)
        fields = ['strategy', 'start_date', 'end_date', 'total_return', 'cagr', 'volatility',
                  'sharpe_ratio', 'max_drawdown', 'cumulative_traded_fraction']
        with Path(args.output).open('w', newline='') as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            for name, metrics in result['metrics'].items():
                writer.writerow({'strategy': name, 'start_date': result['start_date'],
                                 'end_date': result['end_date'], **metrics})
    except (OSError, KeyError, IndexError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
