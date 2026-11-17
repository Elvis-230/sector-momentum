import json
import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import pytest
import performance
from strategy import SECTORS


def sample():
    dates = mcal.get_calendar('NYSE').schedule('2023-01-01', '2024-08-30').index
    rng = np.random.default_rng(87)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(
        rng.normal(.0004, .01, (len(dates), 11)), axis=0)), index=dates, columns=SECTORS)
    return prices, pd.Series(100 * np.exp(np.arange(len(dates)) * .0005), index=dates)


def test_real_strategy_differs_from_spy_and_serializes():
    prices, spy = sample()
    result = performance.benchmark_comparison(prices, spy)
    assert result['metrics']['Portfolio']['total_return'] != result['metrics']['SPY']['total_return']
    assert result['metrics']['SPY']['cumulative_traded_fraction'] == pytest.approx(1)
    assert result['metrics']['Portfolio']['cumulative_traded_fraction'] >= 1
    json.dumps(result, allow_nan=False)


def test_execution_lag_and_initial_cost(monkeypatch):
    prices, spy = sample()
    monkeypatch.setattr(performance, 'allocate_weights', lambda _: {'XLK': 1.0})
    original = performance.benchmark_comparison(prices, spy, cost_bps=10)
    trade = original['rebalances'][0]
    signal = pd.Timestamp(trade['signal_date'])
    fill = pd.Timestamp(trade['execution_date'])
    assert prices.index.get_loc(fill) == prices.index.get_loc(signal) + 1
    # The fill-day jump cannot be earned by a position bought at that day's close.
    prices.loc[fill:, 'XLK'] *= 2
    changed = performance.benchmark_comparison(prices, spy, cost_bps=10)
    assert changed['metrics']['Portfolio']['total_return'] == pytest.approx(original['metrics']['Portfolio']['total_return'])
    expected = .999 * prices.XLK.iloc[-1] / prices.loc[fill, 'XLK'] - 1
    assert changed['metrics']['Portfolio']['total_return'] == pytest.approx(expected)


def test_cash_and_undefined_sharpe(monkeypatch):
    prices, spy = sample()
    monkeypatch.setattr(performance, 'allocate_weights', lambda _: {'CASH': 1.0})
    result = performance.benchmark_comparison(prices, spy)
    metrics = result['metrics']['Portfolio']
    assert metrics['total_return'] == 0
    assert metrics['cumulative_traded_fraction'] == 0
    assert metrics['sharpe_ratio'] is None
    json.dumps(result, allow_nan=False)


def test_turnover_counts_switches_and_drift():
    current = pd.Series({'A': .6, 'B': .4, 'CASH': 0.})
    target = pd.Series({'A': .5, 'B': .5, 'CASH': 0.})
    assert performance.traded_fraction(current, target) == pytest.approx(.2)
    assert performance.traded_fraction(pd.Series({'A': 1., 'B': 0., 'CASH': 0.}),
                                       pd.Series({'A': 0., 'B': 1., 'CASH': 0.})) == 2


@pytest.mark.parametrize('kind', ['missing_session', 'nan', 'misaligned_spy'])
def test_incomplete_history_rejected(kind):
    prices, spy = sample()
    if kind == 'missing_session':
        prices = prices.drop(prices.index[10]); spy = spy.reindex(prices.index)
    elif kind == 'nan':
        prices.iloc[0, 0] = np.nan
    else:
        spy = spy.iloc[1:]
    with pytest.raises(ValueError):
        performance.benchmark_comparison(prices, spy)


def test_metrics_known_curve():
    dates = pd.bdate_range('2024-01-01', periods=3)
    frame = pd.DataFrame({'date': dates, 'price': [100., 120., 90.]})
    metrics = performance.compute_spy_comparison(frame, frame)['Portfolio']
    assert metrics['total_return'] == pytest.approx(-.1)
    assert metrics['max_drawdown'] == pytest.approx(-.25)
