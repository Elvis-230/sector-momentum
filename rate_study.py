"""Measure weekly sector sensitivity to FRED rates relative to SPY."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
import json
from pathlib import Path

import pandas as pd
import requests

from strategy import SECTORS

SERIES = {'EFFR': 'Overnight fed funds', 'DGS2': '2-year Treasury',
          'DGS5': '5-year Treasury', 'DGS10': '10-year Treasury',
          'DGS30': '30-year Treasury'}


def fetch_rate(series):
    response = requests.get('https://fred.stlouisfed.org/graph/fredgraph.csv',
                            params={'id': series}, timeout=25)
    response.raise_for_status()
    frame = pd.read_csv(StringIO(response.text), index_col=0, parse_dates=True, na_values='.')
    return frame[series].dropna().sort_index()


def analyze(prices, rates):
    prices = prices.loc[:, [*SECTORS, 'SPY']].sort_index()
    # Drop the last week if the saved sample ends before Friday.
    weekly = prices.resample('W-FRI').last().loc[:prices.index[-1]]
    sessions = prices.index.to_series().resample('W-FRI').last().reindex(weekly.index)
    returns = weekly.pct_change(fill_method=None)
    relative = returns[SECTORS].sub(returns['SPY'], axis=0)
    rows = []
    for series, observations in rates.items():
        # Match the last rate observation on or before the final equity session.
        valid = sessions.dropna()
        matched = observations.reindex(pd.DatetimeIndex(valid), method='ffill',
                                       tolerance=pd.Timedelta(days=4))
        matched.index = valid.index
        change = matched.reindex(weekly.index).diff()
        for ticker in SECTORS:
            pairs = pd.concat([change, relative[ticker]], axis=1).dropna()
            if len(pairs) < 52:
                raise ValueError(f'Insufficient overlap for {ticker} / {series}')
            x, y = pairs.iloc[:, 0], pairs.iloc[:, 1]
            rows.append({'ticker': ticker, 'series': series, 'weeks': len(pairs),
                         'correlation': float(x.corr(y)),
                         'beta_pp_per_100bp': float(100 * x.cov(y) / x.var())})
    return {'start': str(relative.index[1].date()), 'end': str(relative.index[-1].date()),
            'series': SERIES, 'rows': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prices', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    prices = pd.read_csv(args.prices, parse_dates=['date'], index_col='date')
    with ThreadPoolExecutor(max_workers=len(SERIES)) as pool:
        rates = dict(zip(SERIES, pool.map(fetch_rate, SERIES)))
    args.output.write_text(json.dumps(analyze(prices, rates), indent=2, allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
