import numpy as np
import pandas as pd
import yfinance as yf
import json
import os
from google.cloud import storage

# -------------------------------------------------------------
# 1. DEFINE YOUR HELPER FUNCTIONS (Updated with Turnover)
# -------------------------------------------------------------
def compute_spy_comparison(portfolio_history_df, spy_history_df, risk_free_rate=0.03, portfolio_turnover=0.0):
    """
    Computes financial metrics: Total Return, CAGR, Volatility, Sharpe Ratio,
    Max Drawdown, and Turnover for both the Portfolio and SPY.
    """
    results = {}
    for name, df in [('Portfolio', portfolio_history_df), ('SPY', spy_history_df)]:
        df = df.sort_values('date').copy()
        df['date'] = pd.to_datetime(df['date'])
        
        start_val = float(df['price'].iloc[0])
        end_val = float(df['price'].iloc[-1])
        
        # 1. Total Return & CAGR
        total_return = (end_val - start_val) / start_val
        years = (df['date'].max() - df['date'].min()).days / 365.25
        cagr = (1.0 + total_return) ** (1.0 / years) - 1.0 if years > 0 else 0.0
        
        # 2. Daily Returns & Volatility
        df['daily_return'] = df['price'].pct_change()
        volatility = df['daily_return'].std() * np.sqrt(252)
        
        # 3. Sharpe Ratio
        annualized_return = df['daily_return'].mean() * 252
        sharpe = (annualized_return - risk_free_rate) / volatility if volatility > 0 else 0.0
        
        # 4. Maximum Drawdown
        df['cum_max'] = df['price'].cummax()
        df['drawdown'] = (df['price'] - df['cum_max']) / df['cum_max']
        max_drawdown = df['drawdown'].min()
        
        # 5. Turnover (Portfolio uses passed turnover, SPY is 0.0/Passive)
        turnover = portfolio_turnover if name == 'Portfolio' else 0.0
        
        results[name] = {
            "total_return": total_return,
            "cagr": cagr,
            "volatility": volatility,
            "sharpe_ratio": round(sharpe, 2),
            "max_drawdown": max_drawdown,
            "turnover": turnover
        }
    return results

# -------------------------------------------------------------
# 2. FETCH HISTORICAL DATA FOR SPY AND PORTFOLIO
# -------------------------------------------------------------
def run_refresh_pipeline():
    # --- CONFIGURATION (Adjust path to your saved backtest results) ---
    SAVED_BACKTEST_FILE = "one_etf_backtest_results.csv"  # The file containing your actual portfolio values & turnover
    
    print("Fetching historical benchmark data for SPY...")
    # Fetch 1 year of daily close prices for SPY to match your backtest window
    spy_data = yf.download("SPY", period="1y")["Close"].reset_index()
    spy_data.columns = ['date', 'price']
    spy_data['date'] = pd.to_datetime(spy_data['date'])
    
    # Load your saved backtest results containing actual portfolio values
    print(f"Loading actual portfolio values and turnover from {SAVED_BACKTEST_FILE}...")
    if os.path.exists(SAVED_BACKTEST_FILE):
        backtest_df = pd.read_csv(SAVED_BACKTEST_FILE)
        backtest_df['date'] = pd.to_datetime(backtest_df['date'])
        
        # Extract the historical portfolio equity curve (mapping columns to 'date' and 'price')
        # Adjust column names if your saved backtest file uses different headers (e.g., 'PortfolioValue')
        portfolio_df = backtest_df[['date', 'portfolio_value']].rename(columns={'portfolio_value': 'price'}).copy()
        
        # Extract the pre-calculated turnover number (assuming it's saved in a column or single cell)
        if 'turnover' in backtest_df.columns:
            # Grab the final/cumulative turnover or average depending on your backtest schema
            actual_turnover = float(backtest_df['turnover'].iloc[-1])
        else:
            print("Warning: 'turnover' column not found in backtest file. Defaulting to 0.0.")
            actual_turnover = 0.0
    else:
        # Fallback placeholder if files are not in place yet
        print(f"Warning: {SAVED_BACKTEST_FILE} not found. Running with simulated fallback.")
        portfolio_df = spy_data.copy()
        actual_turnover = 0.15  # Fallback 15% simulated turnover
    
    # Calculate comparisons including the extracted turnover
    comparison_metrics = compute_spy_comparison(
        portfolio_history_df=portfolio_df, 
        spy_history_df=spy_data, 
        portfolio_turnover=actual_turnover
    )
    
    print("Calculations complete!")
    print(json.dumps(comparison_metrics, indent=4))
    
    # -------------------------------------------------------------
    # 3. CONSTRUCT AND UPLOAD THE JSON OUTPUT TO GCS
    # -------------------------------------------------------------
    output_data = {
        "as_of": pd.Timestamp.now().strftime("%Y-%m-%d"),
        "mode": "DRY_RUN",
        "weights": {
            "XLV": 0.851, 
            "XLE": 0.131, 
            "XLF": 0.017
        },
        "factors": [],
        "benchmark_comparison": comparison_metrics
    }

    # Use the RESULTS_BUCKET environment variable (or fall back to yours)
    bucket_name = os.environ.get("RESULTS_BUCKET", "elvis-sector-momentum-results-838557212199")
    
    print(f"Uploading results to GCS bucket: {bucket_name}...")
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    
    # Upload latest.json
    blob = bucket.blob("latest.json")
    blob.upload_from_string(
        data=json.dumps(output_data, default=str, indent=4), # default=str handles float64 types safely
        content_type='application/json'
    )
    print("Upload complete!")

if __name__ == "__main__":
    run_refresh_pipeline()
