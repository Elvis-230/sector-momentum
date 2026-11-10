"""Quarterly, benchmark-relative sector tilt research and backtest."""
import argparse
import json

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal

from strategy import SECTORS, allocate_weights, calculate_factors


ASSETS = [*SECTORS, "SPY"]


def _read_daily_csv(path, columns, *, positive):
    frame = pd.read_csv(path, index_col="date", parse_dates=["date"])
    if len(frame.columns) != len(columns) or set(frame.columns) != set(columns):
        raise ValueError(f"{path} must have exactly these data columns: {', '.join(columns)}")
    if (not isinstance(frame.index, pd.DatetimeIndex) or frame.empty
            or frame.index.hasnans or frame.index.has_duplicates
            or not frame.index.is_monotonic_increasing or frame.index.tz is not None
            or not (frame.index == frame.index.normalize()).all()):
        raise ValueError(f"{path} must have unique ascending dates without timestamps")
    frame = frame.loc[:, columns].astype(float)
    values = frame.to_numpy()
    if not np.isfinite(values).all() or (values < 0).any() or (positive and (values == 0).any()):
        raise ValueError(f"{path} contains invalid prices or weights")
    return frame


def tilt_targets(prices, benchmark_history, tilt=0.05):
    """Use only observations available on or before the final price date."""
    if not np.isfinite(tilt) or not 0 <= tilt <= 1:
        raise ValueError("Tilt must be a fraction from 0 to 1")
    as_of = prices.index[-1]
    six_months_ago = as_of - pd.DateOffset(months=6)
    prior_prices = prices.loc[:six_months_ago]
    known_benchmarks = benchmark_history.loc[:as_of]
    if prior_prices.empty or known_benchmarks.empty:
        raise ValueError("Need six months of prices and a benchmark snapshot available by the signal date")

    returns = prices.iloc[-1] / prior_prices.iloc[-1] - 1
    excess = returns.loc[SECTORS] - returns["SPY"]
    ranked = excess.sort_index().sort_values(ascending=False, kind="stable")
    benchmark = known_benchmarks.iloc[-1].loc[SECTORS]
    if (not np.isfinite(benchmark).all() or (benchmark < 0).any()
            or not np.isclose(benchmark.sum(), 1, rtol=0, atol=1e-6)):
        raise ValueError("Benchmark weights must be nonnegative and sum to 1")
    benchmark = benchmark / benchmark.sum()
    target = benchmark.copy()
    leaders = ranked.index[:3]
    laggards = ranked.index[-3:]
    # Each cut is capped by the available benchmark weight. Fund only what can be cut.
    cuts = benchmark.loc[laggards].clip(upper=tilt)
    target.loc[laggards] -= cuts
    target.loc[leaders] += cuts.sum() / len(leaders)
    return pd.DataFrame({
        "return_6m": returns.loc[ranked.index],
        "excess_return_vs_spy": ranked,
        "benchmark_weight": benchmark.loc[ranked.index],
        "target_weight": target.loc[ranked.index],
        "active_weight": (target - benchmark).loc[ranked.index],
    }).rename_axis("ticker")


def quarterly_backtest(prices, benchmark_history, tilt=0.05, cost_bps=10):
    """Compare strategies on a common calendar with next-session close fills."""
    if not np.isfinite(cost_bps) or not 0 <= cost_bps < 5000:
        raise ValueError("Trading cost must be in [0, 5000) basis points")
    sessions = mcal.get_calendar("NYSE").schedule(prices.index[0], prices.index[-1]).index
    if not prices.index.equals(sessions):
        raise ValueError("Backtest prices must cover every NYSE session in the input date range")
    quarters = prices.index.to_period("Q")
    targets = {}
    for i in range(252, len(prices) - 1):
        day = prices.index[i]
        if quarters[i] == quarters[i + 1] or benchmark_history.loc[:day].empty:
            continue
        history = prices.iloc[:i + 1]
        sector_targets = tilt_targets(history, benchmark_history, tilt)
        baseline = allocate_weights(calculate_factors(history.loc[:, SECTORS]))
        targets[prices.index[i + 1]] = (day, sector_targets, baseline)
    if not targets:
        raise ValueError("Need 253 price sessions, dated benchmark weights and a next-quarter execution session")

    names = ("quarterly_tilt", "original_allocation_quarterly", "SPY")
    holdings = pd.DataFrame(0.0, index=names, columns=[*ASSETS, "CASH"])
    holdings["CASH"] = 1.0
    turnover = pd.Series(0.0, index=names)
    peak = holdings.sum(axis=1)
    drawdown = peak - 1
    daily_growth = prices.pct_change().add(1).assign(CASH=1.0)
    rebalances = []
    equity_curve = []
    for day, growth in daily_growth.loc[min(targets):].iterrows():
        holdings *= growth
        if day in targets:
            signal_day, sector_targets, baseline = targets[day]
            portfolios = [sector_targets["target_weight"].to_dict(), baseline]
            if not rebalances:
                portfolios.append({"SPY": 1.0})
            for name, weights in zip(names, portfolios):
                value = holdings.loc[name].sum()
                target = pd.Series(weights).reindex(holdings.columns, fill_value=0.0)
                traded = (target.loc[ASSETS] - holdings.loc[name, ASSETS] / value).abs().sum()
                turnover.loc[name] += traded
                holdings.loc[name] = value * (1 - traded * cost_bps / 10_000) * target
            rebalances.append({
                "signal_date": str(signal_day.date()),
                "execution_date": str(day.date()),
                "benchmark_available_date": str(benchmark_history.loc[:signal_day].index[-1].date()),
                "sectors": sector_targets.reset_index().to_dict(orient="records"),
            })
        equity = holdings.sum(axis=1)
        equity_curve.append({"date": str(day.date()), **equity.to_dict()})
        peak = peak.combine(equity, max)
        drawdown = drawdown.combine(equity / peak - 1, min)

    metrics = pd.DataFrame({
        "total_return": holdings.sum(axis=1) - 1,
        "max_drawdown": drawdown,
        "cumulative_traded_fraction": turnover,
    })
    return {"end_date": str(prices.index[-1].date()), "cost_bps": cost_bps,
            "metrics": metrics.to_dict(orient="index"), "rebalances": rebalances,
            "equity_curve": equity_curve}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices-csv", required=True, help="Daily adjusted closes for the 11 sectors and SPY")
    parser.add_argument("--benchmark-csv", required=True, help="Dated sector weights as fractions summing to 1")
    parser.add_argument("--tilt", type=float, default=0.05, help="Requested active weight as a fraction")
    parser.add_argument("--cost-bps", type=float, default=10, help="Cost per dollar traded in the backtest")
    parser.add_argument("--backtest", action="store_true", help="Simulate quarterly rebalances instead of a target preview")
    args = parser.parse_args()
    try:
        prices = _read_daily_csv(args.prices_csv, ASSETS, positive=True)
        benchmarks = _read_daily_csv(args.benchmark_csv, SECTORS, positive=False)
        if not np.allclose(benchmarks.sum(axis=1), 1, rtol=0, atol=1e-6):
            raise ValueError("Each benchmark snapshot must sum to 1")
        if args.backtest:
            result = quarterly_backtest(prices, benchmarks, args.tilt, args.cost_bps)
        else:
            targets = tilt_targets(prices, benchmarks, args.tilt)
            result = {"as_of": str(prices.index[-1].date()),
                      "benchmark_available_date": str(benchmarks.loc[:prices.index[-1]].index[-1].date()),
                      "sectors": targets.reset_index().to_dict(orient="records")}
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
