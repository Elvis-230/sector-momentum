"""
=============================================================================
Script: pull_yields.py
Description: Fetches historical overnight rates and Treasury yields 
             (EFFR, DGS2, DGS5, DGS10, DGS30, T10Y2Y) from the custom 
             FRED MCP Server deployed on Google Cloud Run and saves them 
             to a CSV for backtesting.
=============================================================================

PREREQUISITES:
    1. Ensure Python 3 is installed.
    2. Install the required libraries by running:
       pip install requests pandas

HOW TO RUN:
    1. Open your terminal (Command Prompt, PowerShell, or VS Code terminal).
    2. Navigate to the folder containing this script.
    3. Edit the START_DATE and END_DATE variables in the CONFIGURATION 
       section below to match your desired backtest period.
    4. Run the script:
       python pull_yields.py

OUTPUT:
    A CSV file named 'yields_backtest_[START_DATE]_to_[END_DATE].csv' 
    will be saved in the same directory. The data is forward-filled to 
    account for weekends and market holidays.
=============================================================================
"""
import requests
import json
import pandas as pd
import time

# --- CONFIGURATION ---
MCP_URL = "https://fred-mcp-server-838557212199.us-central1.run.app/mcp"

# Change these dates to whatever you need for your backtest
START_DATE = "2018-06-01"   
END_DATE   = "2026-11-18"   

# Series IDs to pull
SERIES = {
    "EFFR":   "EFFR",      # Overnight rate
    "DGS2":   "DGS2",      # 2-Year Treasury
    "DGS5":   "DGS5",      # 5-Year Treasury
    "DGS10":  "DGS10",     # 10-Year Treasury
    "DGS30":  "DGS30",     # 30-Year Treasury
    "T10Y2Y": "T10Y2Y",    # 10Y-2Y Spread (Yield Curve)
}

def get_session_id():
    """Initialize the MCP session and return the session ID."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "backtest-puller", "version": "1.0"},
        },
    }
    resp = requests.post(MCP_URL, headers=headers, json=payload)
    return resp.headers.get("mcp-session-id")

def fetch_series(session_id, series_id):
    """Call the fetch_fred_series tool and return parsed JSON."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "mcp-session-id": session_id,
    }
    payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "fetch_fred_series",
            "arguments": {
                "series_id": series_id,
                "start_date": START_DATE,
                "end_date": END_DATE,
            },
        },
    }
    resp = requests.post(MCP_URL, headers=headers, json=payload)
    # Extract the JSON data line from the Server-Sent Events response
    for line in resp.text.splitlines():
        if line.startswith("data: "):
            data = json.loads(line[6:])
            # The tool returns a JSON string inside result.content[0].text
            return json.loads(data["result"]["content"][0]["text"])
    return {}

def main():
    print(f"Initializing MCP session for period: {START_DATE} to {END_DATE}...")
    session_id = get_session_id()
    print(f"Session ID: {session_id}\n")

    series_data = {}
    for name, sid in SERIES.items():
        print(f"Fetching {name} ({sid})...")
        data = fetch_series(session_id, sid)
        if data:
            series_data[name] = pd.Series(data)
        else:
            print(f"  ⚠️ No data returned for {sid}")
        time.sleep(0.5)  # brief pause to avoid rate limits

    # Merge all series into a single DataFrame on date index
    df = pd.DataFrame(series_data)
    df.index = pd.to_numeric(df.index, errors='coerce')
    df.index = pd.to_datetime(df.index, unit='ms')
    df = df.sort_index()
    
    # Forward-fill missing values (weekends/holidays) for backtesting
    df = df.ffill()

    # Name the index column 'Date' for cleaner CSV formatting
    df.index.name = 'Date'

    # Save to CSV
    output_file = f"yields_backtest_{START_DATE}_to_{END_DATE}.csv"
    df.to_csv(output_file)
    print(f"\n✅ Saved {len(df)} rows to {output_file}")
    print("\nPreview of the data:")
    print(df.tail())

if __name__ == "__main__":
    main()