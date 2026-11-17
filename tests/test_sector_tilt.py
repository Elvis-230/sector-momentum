import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import pytest

from sector_tilt import ASSETS, quarterly_backtest, tilt_targets
from strategy import SECTORS


def test_relative_tilts_keep_all_sectors_and_ignore_future_weights():
    prices = pd.DataFrame(
        [np.full(len(ASSETS), 100.0), np.arange(len(ASSETS)) + 100.0],
        index=pd.to_datetime(["2024-01-02", "2024-07-02"]),
        columns=ASSETS,
    )
    benchmark = pd.Series([0.02, 0.01, 0.01, *([0.96 / 8] * 8)], index=SECTORS)
    snapshots = pd.DataFrame(
        [benchmark, pd.Series(1 / 11, index=SECTORS)],
        index=pd.to_datetime(["2024-06-28", "2024-07-03"]),
    )

    targets = tilt_targets(prices, snapshots)

    transfer = .1 * min(benchmark.loc[SECTORS[:3]].sum(), benchmark.loc[SECTORS[-3:]].sum())
    expected = benchmark.copy()
    expected.loc[SECTORS[:3]] -= transfer * benchmark.loc[SECTORS[:3]] / benchmark.loc[SECTORS[:3]].sum()
    expected.loc[SECTORS[-3:]] += transfer * benchmark.loc[SECTORS[-3:]] / benchmark.loc[SECTORS[-3:]].sum()
    np.testing.assert_allclose(targets.loc[SECTORS, "target_weight"], expected)
    assert targets.effective_relative_adjustment.abs().max() <= .1 + 1e-12
    for cap in (.05,.10):
        bounded=tilt_targets(prices,snapshots,cap)
        assert bounded.effective_relative_adjustment.abs().max() <= cap+1e-12
        assert bounded.loc[SECTORS[3:-3],'active_weight'].abs().max() < 1e-12
    assert (targets["target_weight"] > 0).all()
    assert len(targets) == 11
    unchanged = tilt_targets(prices, snapshots, tilt=0)
    np.testing.assert_allclose(unchanged.loc[SECTORS, "target_weight"], benchmark)
    for invalid in [-0.1, 1, float("nan")]:
        with pytest.raises(ValueError):
            tilt_targets(prices, snapshots, tilt=invalid)
    snapshots.iloc[0, 0] = 0
    with pytest.raises(ValueError, match="positive"):
        tilt_targets(prices, snapshots)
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

    assert result["initial_investment"] == 100_000
    for metrics in result["metrics"].values():
        assert metrics["ending_value"] == pytest.approx(100_000 * (1 + metrics["total_return"]))
    for rebalance in result["rebalances"]:
        weights = [sector["target_weight"] for sector in rebalance["sectors"]]
        assert len(weights) == 11 and min(weights) > 0
        assert sum(weights) == pytest.approx(1)
    first = result["rebalances"][0]
    assert first["signal_date"] == "2023-12-29"
    assert first["execution_date"] == "2024-01-02"
    spy = prices["SPY"]
    assert result["metrics"]["SPY"]["total_return"] == pytest.approx(
        0.999 * spy.iloc[-1] / spy.loc["2024-01-02"] - 1
    )

    spreads = pd.Series([-0.25, 0.3], index=pd.to_datetime(["2023-12-28", "2023-12-29"]))
    with_rates = quarterly_backtest(prices, benchmarks, treasury_spread=spreads)
    signal = with_rates["rebalances"][0]["treasury_spread"]
    assert signal == {"observation_date": "2023-12-28", "spread_pp": -0.25,
                      "tilt_multiplier": 0.5, "relative_tilt_cap": .05}
    targets = pd.DataFrame(first["sectors"]).set_index("ticker")
    scaled = targets["benchmark_weight"] + 0.5 * targets["active_weight"]
    returns = prices.loc["2024-01-04", SECTORS] / prices.loc["2024-01-02", SECTORS]
    assert with_rates["metrics"]["quarterly_tilt_with_rates"]["total_return"] == pytest.approx(
        0.999 * scaled.dot(returns) - 1
    )
    for name, metrics in result["metrics"].items():
        assert with_rates["metrics"][name] == pytest.approx(metrics)

    single = quarterly_backtest(prices, treasury_spread=spreads, one_etf=True)
    decision = single["rebalances"][0]
    winner = SECTORS[-1]
    assert decision["winning_etf"] == winner
    assert decision["treasury_spread"]["etf_weight"] == 0.5
    growth = prices.loc["2024-01-04", winner] / prices.loc["2024-01-02", winner]
    assert single["metrics"]["one_etf_rotation"]["total_return"] == pytest.approx(
        0.999 * growth - 1
    )
    assert single["metrics"]["one_etf_rotation_with_rates"]["total_return"] == pytest.approx(
        0.9995 * (0.5 + 0.5 * growth) - 1
    )
