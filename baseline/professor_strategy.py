import os
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
# Define Sector Universe
SECTORS = ['XLK', 'XLF', 'XLV', 'XLE', 'XLI', 'XLP', 'XLY', 'XLC', 'XLRE', 'XLB', 'XLU']
def fetch_sector_data(tickers, lookback_years=2):
    end_date = datetime.now()
    start_date = end_date - timedelta(days=int(365 * lookback_years))
    data = yf.download(tickers, start=start_date, end=end_date, progress=False)['Adj Close']
    return data
def calculate_factor_scores(prices: pd.DataFrame):
    scores = pd.DataFrame(index=prices.columns)
    
    # 1. Momentum: 12-1 Month Return (approx. 252 trading days minus 21 trading days)
    scores['Momentum_12_1'] = (prices.shift(21).iloc[-1] / prices.shift(252).iloc[-1]) - 1.0
    
    # 2. Volatility: Inverse of 60-day rolling volatility
    daily_returns = prices.pct_change()
    vol_60d = daily_returns.rolling(window=60).std().iloc[-1] * np.sqrt(252)
    scores['Inv_Volatility'] = 1.0 / vol_60d
    
    # 3. Trend Filter: Distance above 200-day SMA
    sma_200 = prices.rolling(window=200).mean().iloc[-1]
    current_price = prices.iloc[-1]
    scores['Trend_200d'] = (current_price - sma_200) / sma_200
    
    # Normalize factors using Z-score standardization across cross-section
    normalized = pd.DataFrame(index=scores.index)
    for col in scores.columns:
        mean_val = scores[col].mean()
        std_val = scores[col].std()
        normalized[col] = (scores[col] - mean_val) / (std_val if std_val != 0 else 1)
        
    # Composite Score (equal weighting across factors)
    normalized['Composite'] = normalized.mean(axis=1)
    
    # Absolute Trend Guardrail: If price < 200 SMA, force composite score negative/zero
    above_sma = current_price > sma_200
    normalized.loc[~above_sma, 'Composite'] = -999.0  # Disqualify from long selection
    
    return normalized['Composite']
def allocate_weights(composite_scores: pd.Series, top_n: int = 3):
    # Filter out disqualified sectors
    valid_scores = composite_scores[composite_scores > -500]
    
    # Pick top N sectors
    top_sectors = valid_scores.nlargest(top_n)
    
    if len(top_sectors) == 0:
        return {} # 100% cash / defensive fallback
        
    # Softmax or proportional weighting among the top performers
    positive_scores = top_sectors - top_sectors.min() + 0.01 # ensure positive
    weights = positive_scores / positive_scores.sum()
    
    return weights.to_dict()
# Example execution flow
if __name__ == "__main__":
    prices_df = fetch_sector_data(SECTORS)
    factor_scores = calculate_factor_scores(prices_df)
    target_weights = allocate_weights(factor_scores, top_n=3)
    
    print("Calculated Target Portfolio Weights:")
    for sector, weight in target_weights.items():
        print(f"  {sector}: {weight:.2%}")
