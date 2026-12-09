import os
from fredapi import Fred
from mcp.server import MCPServer

# 1. Initialize the MCP server
mcp = MCPServer("FRED Data Server")

# 2. Load the FRED API key from the environment
# Cloud Run will inject this automatically from Secret Manager
FRED_API_KEY = os.environ.get("FRED_API_KEY")
if not FRED_API_KEY:
    raise ValueError("FRED_API_KEY environment variable not set.")

fred = Fred(api_key=FRED_API_KEY)

# 3. Define the Tools
@mcp.tool()
def fetch_fred_series(series_id: str, start_date: str = None, end_date: str = None) -> str:
    """
    Fetches a time series from the FRED API.
    
    Args:
        series_id: The FRED series ID (e.g., 'GDP', 'UNRATE').
        start_date: Optional start date in YYYY-MM-DD format.
        end_date: Optional end date in YYYY-MM-DD format.
    """
    try:
        data = fred.get_series(series_id, observation_start=start_date, observation_end=end_date)
        # Return as a JSON string
        return data.to_json()
    except Exception as e:
        return f"Error fetching data: {e}"

@mcp.tool()
def search_fred_series(search_text: str) -> str:
    """
    Searches for FRED series by description.
    
    Args:
        search_text: The text to search for (e.g., 'inflation', 'unemployment').
    """
    try:
        results = fred.search(search_text)
        # Return top 10 results as a JSON string
        return results[['id', 'title']].head(10).to_json()
    except Exception as e:
        return f"Error searching series: {e}"

# 4. Run the server
if __name__ == "__main__":
    # Cloud Run expects the server to listen on the port defined by the PORT env var (default 8080)
    port = int(os.environ.get("PORT", 8080))
    # We use 'streamable-http' for web deployments and bind to all interfaces (0.0.0.0)
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)