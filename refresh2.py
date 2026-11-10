import numpy as np
import pandas as pd
import yfinance as yf

# -------------------------------------------------------------
# 1. DEFINE YOUR HELPER FUNCTIONS (Keep your compute_spy_comparison here)
# -------------------------------------------------------------
def compute_spy_comparison(portfolio_history_df, spy_history_df, risk_free_rate=0.03):
    results = {}
    for name, df in [('Portfolio', portfolio_history_df), ('SPY', spy_history_df)]:
        df = df.sort_values('date').copy()
        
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
        
        results[name] = {
            "total_return": total_return,
            "cagr": cagr,
            "volatility": volatility,
            "sharpe_ratio": round(sharpe, 2),
            "max_drawdown": max_drawdown
        }
    return results

# -------------------------------------------------------------
# 2. FETCH HISTORICAL DATA FOR SPY AND PORTFOLIO
# -------------------------------------------------------------
def run_refresh_pipeline():
    print("Fetching historical benchmark data for SPY...")
    # Fetch 1 year of daily close prices for SPY
    spy_data = yf.download("SPY", period="1y")["Close"].reset_index()
    spy_data.columns = ['date', 'price']
    
    # -------------------------------------------------------------
    # NOTE: Substitute this with how your strategy calculates its value.
    # If your strategy rotates between sectors, calculate its historical 
    # daily value here. 
    # For this example, we will simulate a simple portfolio or use SPY as placeholder.
    # -------------------------------------------------------------
    print("Calculating historical portfolio equity curve...")
    portfolio_df = spy_data.copy()
    # Apply your strategy's simulated weight adjustments to portfolio_df['price'] here...
    
    # Calculate comparisons
    comparison_metrics = compute_spy_comparison(portfolio_df, spy_data)
    print("Calculations complete!")
    print(comparison_metrics)
    
        # -------------------------------------------------------------
    # 3. CONSTRUCT AND UPLOAD THE JSON OUTPUT TO GCS
    # -------------------------------------------------------------
    import json
    import os
    from google.cloud import storage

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
        data=json.dumps(output_data, default=str), # default=str handles float64 types safely
        content_type='application/json'
    )
    print("Upload complete!")


if __name__ == "__main__":
    run_refresh_pipeline()
