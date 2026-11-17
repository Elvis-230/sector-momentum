## Main portfolio — November 17, 2026

The dashboard allocates a **$100,000** starting budget across **all eleven sector ETFs**, anchored to dated S&P 500 sector weights. Rank by six-month adjusted return relative to SPY. Overweight the top three and underweight the bottom three, keeping the middle five at benchmark weight. Relative adjustments are capped at **5% when the 10Y–2Y Treasury spread is negative, or 10% otherwise**. Balance the dollar increases and decreases by shrinking the larger side; do not normalize the weights afterward. Some sectors move less than the selected cap. A 38% benchmark weight stays between 34.2% and 41.8% at the 10% setting, or between 36.1% and 39.9% at 5%.

`portfolio.py` connects this model to `refresh.py` (schema 3). Budget dollars round to cents and total exactly $100,000 before costs. These are current research targets, not executed holdings. The backtest trades quarterly at the next session’s close and shows the rate-adjusted strategy, fixed-10% strategy, and SPY, including 10 bps per dollar traded. Cumulative turnover counts buys plus sells, including the initial purchase; it is not annualized.

The latest bundled benchmark observation is November 16, first available to this application November 17. Historical signals cannot use that later observation. See `data/benchmark-sources.md` for dated sources, sparse historical coverage, assumed 30-day historical availability lag, and FRED current-vintage limitations. The refresh downloads current FRED data and rejects stale/missing signals. The rolling cloud price window and longer saved local history produce different comparison periods.

The earlier top-three monthly result is a different strategy and should not be presented as this portfolio’s performance. Legacy research commands remain available below.

---

# Sector Momentum

Initial implementation for Elvis Chen, November 3, 2026.

GCP project: **Sector Momentum** (`elvis-sector-momentum-20261103`)
Project number: `838557212199`
Console: https://console.cloud.google.com/welcome?project=elvis-sector-momentum-20261103
Created under No organization using the existing Billing Account for Education.

## What works

The professor's baseline is preserved in `baseline/`, sourced from:
https://googleclouduconn.blogspot.com/p/sector-momentum-strategies.html

The working pipeline downloads adjusted daily prices for all eleven sector ETFs,
calculates 12-minus-1 momentum, inverse 60-session annualized volatility, and
200-session trend distance, standardizes the three factors across sectors with
equal weights, and applies the professor's above-SMA qualification rule.
The top three qualifying sectors use the professor's shifted proportional weights.
If none qualify, the result explicitly records 100% CASH.

`pipeline.py` saves prices, factors, and dry-run targets to the professor's three
table names. SQLite is the runnable local default. MySQL connection settings are
supported; an actual Cloud SQL connection has not yet been configured or tested.
There is no broker client or order submission code.

## Web dashboard

Public dashboard: https://sector-momentum-838557212199.us-east4.run.app

The `web/` directory contains the read-only dashboard. The daily refresh job
(`refresh.py`) and deployment script (`deploy_daily.sh`) are in the repository root.
See `web/README.md` for local preview, scheduling, and deployment details. The
public page reads the last successfully published research results; it never
executes trades or triggers the updater.

## Shared repository

Clone this private repository after accepting GitHub collaborator access:

```sh
git clone https://github.com/Elvis-230/sector-momentum.git
cd sector-momentum
```

GCP project access and GitHub repository access are separate. Project ownership
also does not share another user's Cloud Shell home directory.

## Run locally

Use Python 3.13. From this directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python pipeline.py > latest-targets.json
```

This creates `sector_momentum.db`. To see the saved allocations and rankings:

```sh
python dashboard.py
```

Open http://localhost:8080 locally. In Cloud Shell, choose Web Preview on port 8080.
The included `latest-targets.json` is a saved November 2 research snapshot; run the
pipeline first to refresh it. The dashboard does not trigger trading or ingestion.

Input can also be a wide adjusted-price CSV:

```sh
python pipeline.py --prices-csv prices.csv
```

CSV format: first column contains dates; remaining columns are the eleven ETF
symbols listed in `strategy.py`. At least 253 complete recent trading sessions
are required. The CSV mode treats data as supplied research history; the download
mode excludes today's unfinished bar and rejects data more than seven days old.

Tests:

```sh
pip install pytest
python -m pytest -q
```

`requirements.txt` pins the direct dependencies tested here.
`requirements-lock.txt` records the complete validation environment, including test
and source-extraction utilities. The Dockerfile is a starting container definition;
a container build has not been verified.

## MySQL

Create the database and tables using `baseline/schema.sql` before the first run
if you want the professor's exact DECIMAL definitions. Automatic local table
creation uses floating-point fields for development. Existing SQL tables are
compatible with the application's column names.

Set `DB_USER`, `DB_PASSWORD`, `DB_HOST`, optionally `DB_PORT` and `DB_NAME`.
The application constructs an escaped SQLAlchemy URL; passwords are never embedded
in source. Use an authenticated Cloud SQL connector/proxy for cloud connections.
The process expects the database itself to exist. `.env.example` is a reference;
the application reads process environment variables and does not load .env files.

Writes are transactional. A sequential rerun for the same data date replaces its
prices, factor scores, and DRY_RUN targets. Run one instance at a time; concurrent
writers require database locking or stronger unique run identifiers before scheduling.
Existing non-DRY_RUN audit rows are preserved.

## Changes from the baseline

- Explicit `auto_adjust=False` so `Adj Close` is available from yfinance.
- Exclude the current session to avoid scoring an unfinished daily bar.
- Reject incomplete, duplicate, nonfinite, nonpositive, and zero-volatility data.
- Require the full eleven-sector universe and at least 253 sessions.
- No default database password; credentials are supplied by environment.
- Factor and target writes are repeatable and transactional.
- Explicit CASH record when no sectors pass the trend filter.
- Log DRY_RUN instead of implying a broker order is pending.

The professor's page contains both a classic equal-weight rotation description and
a different multifactor proportional-weight code example. This implementation follows
the code example. It filters first, then selects leaders; with fewer than three
qualifiers it invests fully among those remaining. The classic description instead
suggests retaining failed slices in cash. Confirm which policy the class wants
before treating either version as the final strategy.

The blueprint discusses valuation, macro factors, and predictions, but its actual
code implements momentum, volatility, and trend only. This version does the same;
it does not contain a trained forecasting model.

## Validation completed

- 10 automated tests passed, including score and allocation agreement with the
  preserved professor function, skipped-month momentum, all-cash fallback, invalid
  data rejection, and repeatable database logging.
- Live Yahoo download and local SQLite write succeeded on November 3, 2026.
- Latest completed session: November 2, 2026.
- 6,039 prices, 11 factor score rows, 4 target audit rows.
- Saved `validation/latest-targets.json` contains the dry-run result.
- yfinance emitted pandas deprecation warnings; the run completed successfully.
- No performance/backtest claims have been made.

## Automatic daily updates

The public dashboard reads the latest validated JSON snapshot from private Cloud
Storage. Cloud Scheduler starts `sector-daily-refresh` at **5:30 PM Eastern on
weekdays** (`America/New_York`); the NYSE calendar skips market holidays and handles
early closes and daylight saving time. The job includes the completed session's
bar only after a one-hour post-close buffer and rejects incomplete provider data.
Failed updates preserve the last successful snapshot. The page checks for new
results every five minutes and shows session date, last successful update, and a
stale-data status. Daily recalculation does not execute trades.

The first deployed refresh succeeded on November 4, 2026, publishing all eleven
sector scores and target allocations. Local tests now total **19 passing tests**.
Initial November 2 sample data remains in `latest-targets.json`; the cloud API
returns the current published result. See `web/README.md` for the operational
runbook, access roles, retry behavior, and limitations.

Durable cloud history contains daily result JSON, not the full historical SQL
price database. Cloud SQL integration is still pending.

## Next implementation milestones

### Quarterly sector tilt prototype

The research command in `sector_tilt.py` ranks the 11 sector ETFs by six-month
total return relative to SPY and starts from dated S&P 500 sector weights.
The default tilt requests a 5 percentage point cut for each of the bottom
three sectors. Cuts stop at zero and the three leaders split the proceeds
equally. The five middle sectors retain their benchmark weights. Ties break
by ticker. All weights and returns in the output are fractions.

Supply two date-sorted CSV files:

- Prices: a `date` column in YYYY-MM-DD format, plus `SPY` and all 11 sector
  tickers with dividend- and split-adjusted closing prices. Backtests require
  every NYSE session in the input range and at least 253 sessions of warm-up.
- Benchmark: a `date` column for when each historical snapshot became available
  for the signal, plus the same 11 sector ticker columns with fractional weights
  summing to 1. Use verified historical weights. The model uses the latest
  available snapshot at each decision, so check that the snapshots are recent
  enough for the intended test.

```sh
python sector_tilt.py --prices-csv prices.csv --benchmark-csv benchmark.csv
python sector_tilt.py --prices-csv prices.csv --benchmark-csv benchmark.csv --backtest
```

The preview uses the final supplied session. The backtest signals at the
quarter's final trading close and executes at the next session's close. It
compares the tilt, the existing top-three allocation on the same quarterly
schedule, and buy-and-hold SPY. It reports total return, maximum drawdown and
cumulative traded value as a fraction of portfolio equity, including initial
purchases. Trading costs default to 10 basis points per dollar traded, based on
pre-cost weights. Cash earns zero in the simulation. The 200-day trend filter
is part of the original allocation comparison. The benchmark tilt tests
relative strength on its own.

To add a rate-adjusted strategy to the same comparison, pass
`--rates-csv treasury-spread.csv` with `--backtest`. The CSV uses ascending
`date` and `T10Y2Y` columns with nonmissing FRED observations in percentage
points. At each quarter-end, the simulation uses the latest observation dated
strictly before the signal, up to seven calendar days old. When the spread is
negative, it halves the difference between each sector's target and its
benchmark weight. Each rebalance records the spread date, value, and multiplier.

For the one-ETF portfolio, use `--backtest --one-etf --rates-csv treasury-spread.csv`
with the same adjusted price input. This mode ranks all 11 sectors and holds
the quarterly winner. It compares 100% exposure, the interest-rate version,
and buy-and-hold SPY. If the Treasury spread is negative, the rate version holds
50% in the winner and 50% in cash. Cash earns zero in the simulation. The sector
weights CSV is only needed for the benchmark tilt. The one-ETF report records
the selected ticker and ETF exposure at each rebalance.

### Remaining milestones

1. Resolve the allocation/cash-policy difference above before changing the baseline.
2. Add a monthly backtest with next-session execution, transaction costs, cash
   treatment, and SPY comparison; evaluate drawdown, turnover, and Sharpe.
3. Provision Cloud SQL MySQL and integrate durable historical prices and audit data.
4. Implement paper broker reconciliation with duplicate-order prevention and an
   explicit paper-only endpoint.

Current cloud state: public Cloud Run dashboard, private daily Cloud Run refresh
job, private Cloud Storage results bucket, and enabled Cloud Scheduler trigger
are configured in `us-east4`. No broker connection is configured.

Technical reference for adjusted-price download behavior:
https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html

## Monthly performance comparison

The refresh now includes `benchmark_comparison` alongside the real targets and
all eleven factor rows. `performance.py` adapts the metric concepts from
Brandon8886's `comparing-refresh.py` work. Commit `f764c17`, including
`compare_backtests.py` and `refresh3.py`, was subsequently reviewed through
the signed-in laptop browser. It replaces the SPY portfolio placeholder
with a monthly simulation of `strategy.py`, after 253 warm-up sessions.
Month-end signals fill at the next session's close. Holdings drift with adjusted
prices between rebalances. SPY buys once on the same starting execution date.
Both simulations pay 10 bps per dollar traded, using pre-cost weight changes;
cash earns zero. The assumed annual risk-free rate for Sharpe is 3%.

The dashboard shows return, CAGR, volatility, Sharpe, drawdown and cumulative
traded value divided by equity. Turnover counts security buys plus sells,
including initial purchases, excludes cash as a traded asset, and is not
annualized (a full sector switch counts as 200%). Undefined Sharpe is null/N/A.
The common starting equity observation precedes the first fill so returns and
drawdowns include initial costs. The rolling 800-calendar-day download includes
warm-up; the measured period is shorter and is shown explicitly.

Historical data must include every NYSE session, with positive finite adjusted
prices and identical SPY/sector dates. Failed comparisons preserve the prior
published snapshot. A schema-version upgrade refreshes the current session once after deployment;
subsequent duplicate-session runs still skip publication. The original archived
session snapshot is retained.
The separate quarterly prototype and its saved preview remain independent.

Run `python -m pytest -q` before deployment. The integration was validated in GCP Cloud Shell, including saved quarterly
comparison output and regression tests.

### Compare saved quarterly or one-ETF results

`compare_backtests.py` integrates the latest partner comparison command using
actual `sector_tilt.py --backtest` JSON (including `--one-etf` output):

```sh
python compare_backtests.py --backtest-json backtest.json --output strategy_vs_spy_comparison.csv
```

It compares every recorded strategy with SPY over identical dates, includes
initial trading costs, and uses each strategy's calculated cumulative traded
fraction. CSV values are numeric fractions; Sharpe is a ratio. Missing files,
curves, or turnover cause an error; there is no copied-SPY or invented-15%
fallback. The legacy CSV input is replaced with the project's actual JSON
schema. `refresh2.py` and `refresh3.py` are compatibility commands for the
validated monthly refresh, not standalone uploaders of quarterly results.
