"""Quarterly, benchmark-relative sector tilt research and backtest."""
import argparse
import json

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal

from strategy import SECTORS, allocate_weights, calculate_factors


ASSETS = [*SECTORS, "SPY"]


def _read_daily_csv(path, columns, *, positive, allow_negative=False):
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
    if (not np.isfinite(values).all() or (not allow_negative and (values < 0).any())
            or (positive and (values <= 0).any())):
        raise ValueError(f"{path} contains invalid values")
    return frame


def relative_strength(prices):
    as_of = prices.index[-1]
    six_months_ago = as_of - pd.DateOffset(months=6)
    prior_prices = prices.loc[:six_months_ago]
    if prior_prices.empty:
        raise ValueError("Need at least six months of price history")
    returns = prices.iloc[-1] / prior_prices.iloc[-1] - 1
    excess = returns.loc[SECTORS] - returns["SPY"]
    ranked = excess.sort_index().sort_values(ascending=False, kind="stable")
    return returns, ranked


def tilt_targets(prices, benchmark_history, tilt=0.10):
    """Use only observations available on or before the final price date."""
    if not np.isfinite(tilt) or not 0 <= tilt < 1:
        raise ValueError("Relative tilt must be a fraction from 0 (inclusive) to 1 (exclusive)")
    known_benchmarks = benchmark_history.loc[:prices.index[-1]]
    if known_benchmarks.empty:
        raise ValueError("Need a benchmark snapshot available by the signal date")
    returns, ranked = relative_strength(prices)
    benchmark = known_benchmarks.iloc[-1].loc[SECTORS]
    if (not np.isfinite(benchmark).all() or (benchmark <= 0).any()
            or not np.isclose(benchmark.sum(), 1, rtol=0, atol=1e-6)):
        raise ValueError("All 11 benchmark weights must be positive and sum to 1")
    benchmark = benchmark / benchmark.sum()
    adjustments = pd.Series(0.0, index=SECTORS)
    adjustments.loc[ranked.index[:3]] = tilt
    adjustments.loc[ranked.index[-3:]] = -tilt
    # Normalize relative tilts because leader and laggard benchmark totals differ.
    raw_target = benchmark * (1 + adjustments)
    target = raw_target / raw_target.sum()
    return pd.DataFrame({
        "return_6m": returns.loc[ranked.index],
        "excess_return_vs_spy": ranked,
        "benchmark_weight": benchmark.loc[ranked.index],
        "requested_relative_adjustment": adjustments.loc[ranked.index],
        "target_weight": target.loc[ranked.index],
        "effective_relative_adjustment": (target / benchmark - 1).loc[ranked.index],
        "active_weight": (target - benchmark).loc[ranked.index],
    }).rename_axis("ticker")


def quarterly_backtest(prices, benchmark_history=None, tilt=0.10, cost_bps=10, *,
                       treasury_spread=None, one_etf=False, initial_investment=100_000):
    """Compare strategies on a common calendar with next-session close fills."""
    if not np.isfinite(initial_investment) or initial_investment <= 0:
        raise ValueError("Initial investment must be positive and finite")
    if not np.isfinite(cost_bps) or not 0 <= cost_bps < 5000:
        raise ValueError("Trading cost must be in [0, 5000) basis points")
    if not one_etf and benchmark_history is None:
        raise ValueError("The benchmark tilt requires dated benchmark weights")
    sessions = mcal.get_calendar("NYSE").schedule(prices.index[0], prices.index[-1]).index
    if not prices.index.equals(sessions):
        raise ValueError("Backtest prices must cover every NYSE session in the input date range")
    quarters = prices.index.to_period("Q")
    targets = {}
    for i in range(252, len(prices) - 1):
        day = prices.index[i]
        if quarters[i] == quarters[i + 1] or (
            not one_etf and benchmark_history.loc[:day].empty
        ):
            continue
        history = prices.iloc[:i + 1]
        if one_etf:
            _, ranked = relative_strength(history)
            winner = ranked.index[0]
            portfolios = {"one_etf_rotation": {winner: 1.0}}
            details = {"winning_etf": winner, "excess_return_6m_vs_spy": float(ranked.iloc[0])}
        else:
            sector_targets = tilt_targets(history, benchmark_history, tilt)
            baseline = allocate_weights(calculate_factors(history.loc[:, SECTORS]))
            portfolios = {
                "quarterly_tilt": sector_targets["target_weight"].to_dict(),
                "original_allocation_quarterly": baseline,
            }
            details = {
                "benchmark_available_date": str(benchmark_history.loc[:day].index[-1].date()),
                "sectors": sector_targets.reset_index().to_dict(orient="records"),
            }
        rate_signal = {}
        if treasury_spread is not None:
            # Use only observations dated before the signal to avoid same-day release timing.
            available = treasury_spread.loc[treasury_spread.index < day]
            if available.empty or day - available.index[-1] > pd.Timedelta(days=7):
                raise ValueError(f"No recent Treasury spread available before {day.date()}")
            spread = float(available.iloc[-1])
            if not np.isfinite(spread):
                raise ValueError(f"Invalid Treasury spread before {day.date()}")
            scale = 0.5 if spread < 0 else 1.0
            rate_signal = {"observation_date": str(available.index[-1].date()),
                           "spread_pp": spread}
            if one_etf:
                portfolios["one_etf_rotation_with_rates"] = {winner: scale, "CASH": 1 - scale}
                rate_signal["etf_weight"] = scale
            else:
                portfolios["quarterly_tilt_with_rates"] = (
                    sector_targets["benchmark_weight"] + scale * sector_targets["active_weight"]
                ).to_dict()
                rate_signal["tilt_multiplier"] = scale
            details["treasury_spread"] = rate_signal
        targets[prices.index[i + 1]] = (day, portfolios, details)
    if not targets:
        raise ValueError("No eligible quarter-end signal after 253 sessions with a next-session price")

    names = [*next(iter(targets.values()))[1], "SPY"]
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
            signal_day, portfolios, details = targets[day]
            if not rebalances:
                portfolios = {**portfolios, "SPY": {"SPY": 1.0}}
            for name, weights in portfolios.items():
                value = holdings.loc[name].sum()
                target = pd.Series(weights).reindex(holdings.columns, fill_value=0.0)
                traded = (target.loc[ASSETS] - holdings.loc[name, ASSETS] / value).abs().sum()
                turnover.loc[name] += traded
                holdings.loc[name] = value * (1 - traded * cost_bps / 10_000) * target
            rebalances.append({
                "signal_date": str(signal_day.date()),
                "execution_date": str(day.date()),
                **details,
            })
        equity = holdings.sum(axis=1)
        equity_curve.append({"date": str(day.date()), **equity.to_dict()})
        peak = peak.combine(equity, max)
        drawdown = drawdown.combine(equity / peak - 1, min)

    metrics = pd.DataFrame({
        "total_return": holdings.sum(axis=1) - 1,
        "ending_value": holdings.sum(axis=1) * initial_investment,
        "max_drawdown": drawdown,
        "cumulative_traded_fraction": turnover,
    })
    return {"initial_investment": initial_investment, "relative_tilt": tilt,
            "allocation_method": "relative_tilt_normalized", "rebalance_count": len(rebalances),
            "end_date": str(prices.index[-1].date()), "cost_bps": cost_bps,
            "metrics": metrics.to_dict(orient="index"), "rebalances": rebalances,
            "equity_curve": equity_curve}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices-csv", required=True, help="Daily adjusted closes for the 11 sectors and SPY")
    parser.add_argument("--benchmark-csv", help="Dated sector weights as fractions summing to 1, required for the benchmark tilt")
    parser.add_argument("--tilt", type=float, default=0.10, help="Relative adjustment before normalization (default: 0.10)")
    parser.add_argument("--initial-investment", type=float, default=100_000, help="Starting portfolio dollars (default: 100000)")
    parser.add_argument("--cost-bps", type=float, default=10, help="Cost per dollar traded in the backtest")
    parser.add_argument("--backtest", action="store_true", help="Simulate quarterly rebalances instead of a target preview")
    parser.add_argument("--rates-csv", help="Optional backtest input with date and T10Y2Y columns in percentage points")
    parser.add_argument("--one-etf", action="store_true", help="Backtest holding only the highest-ranked sector ETF")
    args = parser.parse_args()
    if args.rates_csv and not args.backtest:
        parser.error("--rates-csv requires --backtest")
    if args.one_etf and not args.backtest:
        parser.error("--one-etf requires --backtest")
    if not args.one_etf and not args.benchmark_csv:
        parser.error("--benchmark-csv is required for the benchmark tilt")
    try:
        if not np.isfinite(args.initial_investment) or args.initial_investment <= 0:
            raise ValueError("Initial investment must be positive and finite")
        prices = _read_daily_csv(args.prices_csv, ASSETS, positive=True)
        benchmarks = None
        if args.benchmark_csv and not args.one_etf:
            benchmarks = _read_daily_csv(args.benchmark_csv, SECTORS, positive=True)
            if not np.allclose(benchmarks.sum(axis=1), 1, rtol=0, atol=1e-6):
                raise ValueError("Each benchmark snapshot must sum to 1")
        if args.backtest:
            spread = None
            if args.rates_csv:
                spread = _read_daily_csv(args.rates_csv, ["T10Y2Y"], positive=False,
                                         allow_negative=True)["T10Y2Y"]
            result = quarterly_backtest(prices, benchmarks, args.tilt, args.cost_bps,
                                        treasury_spread=spread, one_etf=args.one_etf,
                                        initial_investment=args.initial_investment)
        else:
            targets = tilt_targets(prices, benchmarks, args.tilt)
            targets["target_dollars"] = targets["target_weight"] * args.initial_investment
            result = {"initial_investment": args.initial_investment, "relative_tilt": args.tilt,
                      "allocation_method": "relative_tilt_normalized",
                      "as_of": str(prices.index[-1].date()),
                      "benchmark_available_date": str(benchmarks.loc[:prices.index[-1]].index[-1].date()),
                      "sectors": targets.reset_index().to_dict(orient="records")}
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
