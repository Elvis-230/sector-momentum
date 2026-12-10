# Sector Momentum - FRED MCP Server

This folder contains a complete Python-based **Model Context Protocol (MCP)** server designed as a secure gateway to the Federal Reserve Economic Data (FRED) API.

It was built for the **Sector Momentum ETF research pipeline** to automate the retrieval of macroeconomic indicators (Treasury yields, 10Y-2Y spread, GDP, etc.) which are used as macro regime filters for backtesting.

## 📁 Provided Files

To run this server, ensure you have the following files in the same directory:
* `server.py`: The main MCP server code and tool definitions.
* `requirements.txt`: Python dependencies (`mcp`, `fredapi`, `pandas`, `uvicorn`).
* `Procfile`: Tells Google Cloud how to start the Uvicorn web server.
* `pull_yields.py`: (Optional) A client script that demonstrates how to connect to this server and fetch data.

---

## 💻 Local Setup & Testing

### 1. Prerequisites
* Python 3.10 or higher.
* A free [FRED API Key](https://fredaccount.stlouisfed.org/apikeys).
* *(Optional)* Google Cloud CLI (`gcloud`) if you plan to deploy it.

### 2. Installation
Open your terminal, navigate to the folder containing these files, and install the dependencies:
```bash
pip install -r requirements.txt
```

### 3. Environment Variables
The server requires your FRED API key to be passed as an environment variable.

**Windows (PowerShell):**
```powershell
$env:FRED_API_KEY="your_actual_api_key_here"
```

**Mac/Linux:**
```bash
export FRED_API_KEY="your_actual_api_key_here"
```

### 4. Run the Server Locally
Start the server:
```bash
python server.py
```

The server will start on `http://0.0.0.0:8080/mcp`. You can now test it by running `python pull_yields.py` in a separate terminal.

---

## ☁️ Deploying to Google Cloud (Cloud Run)

If you want to host this server on the cloud so external scripts (or AI agents) can access it via a public URL, follow these steps.

### 1. Create a GCP Project & Enable APIs
Ensure you have a Google Cloud project with billing enabled, and run:
```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
```

### 2. Securely Store the API Key
Store your FRED API key in Secret Manager so it is never exposed in your code:
```bash
gcloud secrets create FRED_API_KEY --replication-policy="automatic"
echo -n "your_actual_api_key_here" | gcloud secrets versions add FRED_API_KEY --data-file=-
```

### 3. Deploy to Cloud Run
Run the following command from the folder containing `server.py` and `Procfile`. This will automatically build a container using Google Cloud Buildpacks and deploy it:
```bash
gcloud run deploy fred-mcp-server \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --session-affinity \
  --set-secrets=FRED_API_KEY=FRED_API_KEY:latest
```

> **Note:** `--session-affinity` is strictly required to keep the MCP session alive between requests.

Once deployed, Google Cloud will output a Service URL (e.g., `https://fred-mcp-server-xxxxx-uc.a.run.app`).

---

## 🛠️ Available MCP Tools

The server uses the Official Python MCP SDK to expose two tools. Any MCP client connecting to the server URL will automatically discover them:

* `search_fred_series(search_text: str)`  
  Searches the FRED database by keyword (e.g., `"inflation"`) and returns the top 10 Series IDs and Titles.

* `fetch_fred_series(series_id: str, start_date: str, end_date: str)`  
  Fetches historical time-series data for a specific FRED Series ID (e.g., `"DGS10"`) between the specified dates. Returns data as a JSON string.