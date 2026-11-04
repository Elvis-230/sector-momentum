import os
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime
from sqlalchemy import create_engine, text
# Database Connection Configuration (Update with your credentials or environment variables)
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "password")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "3306")
DB_NAME = os.getenv("DB_NAME", "sector_momentum_db")
DATABASE_URI = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(DATABASE_URI)
SECTORS = ['XLK', 'XLF', 'XLV', 'XLE', 'XLI', 'XLP', 'XLY', 'XLC', 'XLRE', 'XLB', 'XLU']
def fetch_and_store_prices(tickers):
    print("Ingesting latest sector prices from yfinance...")
    end_date = datetime.now()
    start_date = end_date - pd.Timedelta(days=730) # 2 years of history for SMA & Volatility
    
    data = yf.download(tickers, start=start_date, end=end_date, progress=False)['Adj Close']
    
    # Flatten dataframe for SQL insertion
    df_melted = data.reset_index().melt(id_vars=['Date'], value_vars=tickers, var_name='ticker', value_name='adj_close')
    df_melted.rename(columns={'Date': 'trade_date'}, inplace=True)
    df_melted = df_melted.dropna()
    
    # Insert/Upsert into MySQL
    with engine.begin() as conn:
        for _, row in df_melted.iterrows():
            conn.execute(text("""
                INSERT INTO sector_prices (ticker, trade_date, adj_close)
                VALUES (:ticker, :trade_date, :adj_close)
                ON DUPLICATE KEY UPDATE adj_close = :adj_close
            """), {"ticker": row['ticker'], "trade_date": row['trade_date'].strftime('%Y-%m-%d'), "adj_close": float(row['adj_close'])})
    print("Price ingestion and database sync complete.")
    return data
def calculate_and_store_factors(prices: pd.DataFrame):
    print("Calculating multi-factor scores...")
    calc_date = prices.index[-1].strftime('%Y-%m-%d')
    scores = pd.DataFrame(index=prices.columns)
    
    # 1. Momentum: 12-minus-1 month return
    scores['Momentum_12_1'] = (prices.shift(21).iloc[-1] / prices.shift(252).iloc[-1]) - 1.0
    
    # 2. Volatility: Inverse of 60-day annualized realized volatility
    daily_returns = prices.pct_change()
    vol_60d = daily_returns.rolling(window=60).std().iloc[-1] * np.sqrt(252)
    scores['Inv_Volatility'] = 1.0 / vol_60d
    
    # 3. Trend Filter: Distance above 200-day SMA
    sma_200 = prices.rolling(window=200).mean().iloc[-1]
    current_price = prices.iloc[-1]
    scores['Trend_200d'] = (current_price - sma_200) / sma_200
    
    # Z-score normalization across cross-section
    normalized = pd.DataFrame(index=scores.index)
    for col in scores.columns:
        mean_val = scores[col].mean()
        std_val = scores[col].std()
        normalized[col] = (scores[col] - mean_val) / (std_val if std_val != 0 else 1)
        
    normalized['Composite'] = normalized.mean(axis=1)
    
    # Absolute Trend Guardrail
    above_sma = current_price > sma_200
    normalized['Is_Qualified'] = above_sma
    normalized.loc[~above_sma, 'Composite'] = -999.0
    
    # Save factor scores to MySQL history table
    with engine.begin() as conn:
        for ticker in scores.index:
            conn.execute(text("""
                INSERT INTO factor_scores_history 
                (calc_date, ticker, momentum_12_1, inv_volatility, trend_200d, composite_score, is_qualified)
                VALUES (:calc_date, :ticker, :m12, :inv_vol, :trend, :comp, :qual)
                ON DUPLICATE KEY UPDATE 
                    momentum_12_1 = :m12, inv_volatility = :inv_vol, 
                    trend_200d = :trend, composite_score = :comp, is_qualified = :qual
            """), {
                "calc_date": calc_date,
                "ticker": ticker,
                "m12": float(scores.loc[ticker, 'Momentum_12_1']),
                "inv_vol": float(scores.loc[ticker, 'Inv_Volatility']),
                "trend": float(scores.loc[ticker, 'Trend_200d']),
                "comp": float(normalized.loc[ticker, 'Composite']),
                "qual": bool(normalized.loc[ticker, 'Is_Qualified'])
            })
            
    print(f"Factor scores successfully stored for {calc_date}.")
    return normalized['Composite']
def generate_target_allocations(composite_scores: pd.Series, top_n: int = 3):
    valid_scores = composite_scores[composite_scores > -500]
    top_sectors = valid_scores.nlargest(top_n)
    
    if len(top_sectors) == 0:
        return {}
        
    positive_scores = top_sectors - top_sectors.min() + 0.01
    weights = positive_scores / positive_scores.sum()
    
    # Log target allocations to trade audit log
    rebalance_timestamp = datetime.now()
    with engine.begin() as conn:
        for ticker, weight in weights.items():
            conn.execute(text("""
                INSERT INTO trade_audit_log (rebalance_date, ticker, target_weight, execution_status, notes)
                VALUES (:rebal_date, :ticker, :weight, 'PENDING_PAPER_EXECUTION', 'Calculated via multi-factor model')
            """), {
                "rebal_date": rebalance_timestamp,
                "ticker": ticker,
                "weight": float(weight)
            })
