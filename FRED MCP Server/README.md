# Sector Momentum - FRED MCP Server

This folder contains a complete Python-based **Model Context Protocol (MCP)** server designed as a secure gateway to the Federal Reserve Economic Data (FRED) API. 

It was built for the **Sector Momentum ETF research pipeline** to automate the retrieval of macroeconomic indicators (Treasury yields, 10Y-2Y spread, GDP, etc.) which are used as macro regime filters for backtesting.

## 📁 Provided Files
To run this server, ensure you have the following files in the same directory:
*   `server.py`: The main MCP server code and tool definitions.
*   `requirements.txt`: Python dependencies (`mcp`, `fredapi`, `pandas`, `uvicorn`).
*   `Procfile`: Tells Google Cloud how to start the Uvicorn web server.
*   `pull_yields.py`: (Optional) A client script that demonstrates how to connect to this server and fetch data.

---

## 💻 Local Setup & Testing

### 1. Prerequisites
*   Python 3.10 or higher.
*   A free [FRED API Key](https://fredaccount.stlouisfed.org/apikeys).
*   *(Optional)* Google Cloud CLI (`gcloud`) if you plan to deploy it.

### 2. Installation
Open your terminal, navigate to the folder containing these files, and install the dependencies:
```bash
pip install -r requirements.txt