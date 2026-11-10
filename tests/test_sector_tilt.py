import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import pytest

from sector_tilt import ASSETS, quarterly_backtest, tilt_targets
from strategy import SECTORS


def test_small_laggard_weights_limit_total_tilt_and_future_weights_are_ignored():
    prices = pd.DataFrame(
        [np.full(len(ASSETS), 100.0), np.arange(len(ASSETS)) + 100.0],
        index=pd.to_datetime(["2024-01-02", "2024-07-02"]),
        columns=ASSETS,
    )
    benchmark = pd.Series([0.02, 0.01, 0.00, *([0.97 / 8] * 8)], index=SECTORS)
    snapshots = pd.DataFrame(
        [benchmark, pd.Series(1 / 11, index=SECTORS)],
        index=pd.to_datetime(["2024-06-28", "2024-07-03"]),
    )

    targets = tilt_targets(prices, snapshots)

    assert targets.loc[SECTORS[:3], "target_weight"].tolist() == [0.0, 0.0, 0.0]
    assert targets.loc[SECTORS[-3:], "active_weight"].tolist() == pytest.approx([0.01] * 3)
    assert targets["target_weight"].sum() == pytest.approx(1.0)
    assert targets["active_weight"].sum() == pytest.approx(0.0)


def test_quarter_end_signal_executes_after_close_on_next_session():
    sessions = mcal.get_calendar("NYSE").schedule("2022-10-01", "2024-01-04").index
    steps = np.arange(len(sessions))[:, None]
    growth = np.linspace(0.0001, 0.001, len(ASSETS))
    prices = pd.DataFrame(100 * np.exp(steps * growth + np.sin(steps) * 0.001),
                          columns=ASSETS, index=sessions)
    benchmarks = pd.DataFrame(1 / 11, columns=SECTORS, index=pd.to_datetime(["2023-01-03"]))

    result = quarterly_backtest(prices, benchmarks, cost_bps=10)

    first = result["rebalances"][0]
    assert first["signal_date"] == "2023-12-29"
    assert first["execution_date"] == "2024-01-02"
    spy = prices["SPY"]
    assert result["metrics"]["SPY"]["total_return"] == pytest.approx(
        0.999 * spy.iloc[-1] / spy.loc["2024-01-02"] - 1
    )
