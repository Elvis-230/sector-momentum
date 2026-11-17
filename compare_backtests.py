import numpy as np
import pandas as pd
import yfinance as yf
import os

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
        
        # 1. Total Return & CAGR (Annualized Return)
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
        
        # 5. Turnover (Strategy uses calculated turnover, SPY is 0.0)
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

def main():
    # --- CONFIGURATION (Adjust path to your saved backtest results) ---
    SAVED_BACKTEST_FILE = "one_etf_backtest_results.csv"  # File containing your actual portfolio values & turnover
    OUTPUT_FILE = "strategy_vs_spy_comparison.csv"       # File to save local results comparison
    
    print("Fetching historical benchmark data for SPY...")
    # Fetch 1 year of daily close prices for SPY to match your backtest window
    spy_data = yf.download("SPY", period="1y")["Close"].reset_index()
    spy_data.columns = ['date', 'price']
    spy_data['date'] = pd.to_datetime(spy_data['date'])
    
    # Load your saved backtest results
    print(f"Loading actual portfolio values and turnover from {SAVED_BACKTEST_FILE}...")
    if os.path.exists(SAVED_BACKTEST_FILE):
        backtest_df = pd.read_csv(SAVED_BACKTEST_FILE)
        backtest_df['date'] = pd.to_datetime(backtest_df['date'])
        
        # Map columns to 'date' and 'price' for compute_spy_comparison
        portfolio_df = backtest_df[['date', 'portfolio_value']].rename(columns={'portfolio_value': 'price'}).copy()
        
        # Extract pre-calculated turnover
        if 'turnover' in backtest_df.columns:
            actual_turnover = float(backtest_df['turnover'].iloc[-1])
        else:
            print("Warning: 'turnover' column not found in backtest file. Defaulting to 0.0.")
            actual_turnover = 0.0
    else:
        print(f"Warning: {SAVED_BACKTEST_FILE} not found. Running with simulated fallback.")
        portfolio_df = spy_data.copy()
        actual_turnover = 0.15  # Fallback 15% simulated turnover
    
    # Calculate comparisons
    metrics = compute_spy_comparison(
        portfolio_history_df=portfolio_df, 
        spy_history_df=spy_data, 
        portfolio_turnover=actual_turnover
    )
    
    # Build clean output comparison DataFrame
    comparison_df = pd.DataFrame({
        'Metric': ['Total Return', 'Annualized Return (CAGR)', 'Volatility', 'Sharpe Ratio', 'Max Drawdown', 'Turnover'],
        'Quarterly Strategy': [
            f"{metrics['Portfolio']['total_return']:.2%}",
            f"{metrics['Portfolio']['cagr']:.2%}",
            f"{metrics['Portfolio']['volatility']:.2%}",
            f"{metrics['Portfolio']['sharpe_ratio']:.2f}",
            f"{metrics['Portfolio']['max_drawdown']:.2%}",
            f"{metrics['Portfolio']['turnover']:.2%}"
        ],
        'SPY (Benchmark)': [
            f"{metrics['SPY']['total_return']:.2%}",
            f"{metrics['SPY']['cagr']:.2%}",
            f"{metrics['SPY']['volatility']:.2%}",
            f"{metrics['SPY']['sharpe_ratio']:.2f}",
            f"{metrics['SPY']['max_drawdown']:.2%}",
            "0.00% (Passive)"
        ]
    })
    
    # Print formatted output to console
    print("\n" + "="*55)
    print("             STRATEGY VS SPY COMPARISON")
    print("="*55)
    print(comparison_df.to_string(index=False))
    print("="*55)
    
    # Save comparison as a local file
    comparison_df.to_csv(OUTPUT_FILE, index=False)
    print(f"\nComparison successfully saved locally to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
