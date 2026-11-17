"""Daily completed-session ingestion and dry-run target allocation audit."""
import argparse
import json
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import (Boolean, Column, Date, DateTime, Float, Integer, MetaData,
                        String, Table, Text, create_engine, delete)
from sqlalchemy.engine import URL
from strategy import SECTORS, calculate_factors, allocate_weights

metadata = MetaData()
prices_table = Table('sector_prices', metadata,
    Column('ticker', String(10), primary_key=True), Column('trade_date', Date, primary_key=True),
    Column('adj_close', Float, nullable=False))
factors_table = Table('factor_scores_history', metadata,
    Column('calc_date', Date, primary_key=True), Column('ticker', String(10), primary_key=True),
    *(Column(name, Float) for name in ['momentum_12_1', 'inv_volatility', 'trend_200d', 'composite_score']),
    Column('is_qualified', Boolean))
audit_table = Table('trade_audit_log', metadata,
    Column('execution_id', Integer, primary_key=True, autoincrement=True),
    Column('rebalance_date', DateTime, nullable=False), Column('ticker', String(10), nullable=False),
    Column('target_weight', Float), Column('target_shares', Float),
    Column('execution_status', String(50)), Column('notes', Text))


def database_engine():
    if os.getenv('DB_USER'):
        required = ['DB_PASSWORD', 'DB_HOST']
        if any(not os.getenv(k) for k in required):
            raise ValueError('DB_PASSWORD and DB_HOST are required with DB_USER')
        url = URL.create('mysql+pymysql', username=os.environ['DB_USER'],
            password=os.environ['DB_PASSWORD'], host=os.environ['DB_HOST'],
            port=int(os.getenv('DB_PORT', '3306')), database=os.getenv('DB_NAME', 'sector_momentum_db'))
    else:
        url = os.getenv('DATABASE_URL', 'sqlite:///sector_momentum.db')
    return create_engine(url, pool_pre_ping=True)


def fetch_prices(through_date=None, *, include_spy=False):
    import yfinance as yf
    # Exclude today's potentially incomplete bar, even when run during market hours.
    end = (through_date + timedelta(days=1)) if through_date else datetime.now(ZoneInfo('America/New_York')).date()
    tickers = [*SECTORS, 'SPY'] if include_spy else SECTORS
    frame = yf.download(tickers, start=end-timedelta(days=800), end=end,
                        auto_adjust=False, progress=False)
    if frame is None or frame.empty:
        raise ValueError('Market data download returned no prices')
    prices = frame['Adj Close'].reindex(columns=tickers)
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None)
    if through_date is not None and prices.index[-1].date() != through_date:
        raise ValueError(f'Market data is not ready for {through_date}')
    if (end-prices.index[-1].date()).days > 7:
        raise ValueError('Downloaded market data is stale')
    return prices


def run(prices, engine):
    factors = calculate_factors(prices)  # Validate before any database changes.
    weights = allocate_weights(factors)
    day = prices.index[-1].date()
    stamp = datetime.combine(day, datetime.min.time())
    metadata.create_all(engine)
    with engine.begin() as conn:
        # Replacement is atomic and repeatable for a given completed session.
        for date, row in prices.iterrows():
            if row.isna().all():
                continue
            trade_date = date.date()
            conn.execute(delete(prices_table).where(prices_table.c.trade_date == trade_date))
            records = [{'ticker': ticker, 'trade_date': trade_date, 'adj_close': float(value)}
                       for ticker, value in row.items() if pd.notna(value)]
            conn.execute(prices_table.insert(), records)
        conn.execute(delete(factors_table).where(factors_table.c.calc_date == day))
        conn.execute(factors_table.insert(), [dict(calc_date=day, ticker=ticker,
            **{k: bool(v) if k == 'is_qualified' else float(v) for k, v in row.items()})
            for ticker, row in factors.iterrows()])
        conn.execute(delete(audit_table).where(
            (audit_table.c.rebalance_date == stamp) & (audit_table.c.execution_status == 'DRY_RUN')))
        conn.execute(audit_table.insert(), [dict(rebalance_date=stamp, ticker=ticker,
            target_weight=weight, execution_status='DRY_RUN',
            notes='Research target only; no broker order submitted') for ticker, weight in weights.items()])
    return {'as_of': str(day), 'mode': 'DRY_RUN', 'weights': weights,
            'factors': factors.reset_index(names='ticker').to_dict(orient='records')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prices-csv', help='Date-indexed adjusted prices; otherwise download Yahoo data')
    args = parser.parse_args()
    prices = pd.read_csv(args.prices_csv, index_col=0, parse_dates=True) if args.prices_csv else fetch_prices()
    print(json.dumps(run(prices, database_engine()), indent=2, allow_nan=False))

if __name__ == '__main__':
    main()
