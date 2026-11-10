# Daily dashboard

The dashboard serves a public, read-only page and `/api/results`. In GCP, it reads
`latest.json` from the private results bucket using its runtime identity; visitors
receive only the research snapshot. No write endpoint is exposed.

Local preview, from the repository root:

```sh
pip install -r requirements.txt
PYTHONPATH=. python web/server.py
```

Open http://localhost:8080. Local mode uses the bundled `latest-targets.json`.

To view the saved historical comparison from this branch, start the dashboard
with the included simulation output:

```sh
HOST=127.0.0.1 PORT=8765 PYTHONPATH=. \
  BACKTEST_RESULTS_FILE=validation/quarterly-backtest-preview.json python web/server.py
```

Open http://127.0.0.1:8765. The chart displays daily simulated values scaled to
a $10,000 initial investment and uses the same data as the summary table. The
preview covers July 2019 through November 2026 and contains simulated values
and summary metrics. The historical price and benchmark input files are separate.

To generate a fresh comparison with your own inputs:

```sh
python sector_tilt.py --backtest --prices-csv prices.csv --benchmark-csv benchmark.csv \
  > dashboard-results.json
HOST=127.0.0.1 PORT=8765 PYTHONPATH=. \
  BACKTEST_RESULTS_FILE=dashboard-results.json python web/server.py
```

## Daily refresh design

`refresh.py` selects the latest NYSE session whose official closing time is at least
one hour in the past, downloads adjusted prices through that session, validates the
full universe, and reuses the original scoring and allocation pipeline. It rejects
delayed provider data rather than publishing an incomplete or old bar as current.

`latest.json` is replaced atomically with a generation precondition. The updater
never replaces a newer session with an older one. An original research snapshot
for each session is kept as `history/YYYY-MM-DD.json`. Repeated runs for an already
published session exit without changing it. A provider or upload failure preserves
the previous latest snapshot. Errors appear in Cloud Run job logs. The dashboard
marks results stale when a newer completed session should be available.

The scheduled job uses transient in-memory SQL tables for validation and local audit
calculations. Durable cloud storage currently contains result JSON snapshots, not
the full historical SQL price database. Cloud SQL integration remains future work.

## GCP deployment

### Deploying changes from GitHub

Cloud Build uses `cloudbuild.deploy.yaml` for the `sector-main-deploy` trigger.
Only pushes to `main` deploy. The build runs the test suite, builds an image tagged
with the full commit SHA, then updates the existing refresh job and dashboard.
It preserves their runtime accounts, schedule, environment variables, and access
settings. A failed test prevents deployment. The two resource updates are
sequential, not atomic; if a deployment fails, inspect Cloud Build logs before
retrying. Development branches do not deploy until merged into `main`.

The build account has Cloud Run Developer on these two resources and Service
Account User on their two runtime identities. It is not a project Owner. Existing
Cloud Run Builder permissions support building images and writing build logs.
Never commit credentials: Cloud Build uses its assigned service account.

The daily market refresh schedule remains separate from code deployment.

### Initial setup

Run `bash deploy_daily.sh` from the repository root after reviewing its access
changes. It builds `Dockerfile.dashboard` using the existing build service account,
creates a private Cloud Storage results bucket, creates dedicated updater and
scheduler identities, and configures:

- `sector-momentum`: the existing public dashboard, bucket object-reader access.
- `sector-daily-refresh`: a private Cloud Run job, bucket object-user access.
- `sector-after-close`: Cloud Scheduler at `30 17 * * 1-5`, time zone
  `America/New_York`, authenticated with OAuth as the dedicated scheduler identity.
- Scheduler identity: invoker permission on only the refresh job.

The NYSE calendar handles holidays, early closes, and daylight saving time. The
weekday trigger is 5:30 PM Eastern (90 minutes after a regular close). Holidays
and duplicate runs are no-ops. Cloud Run retries a failed task up to three times;
Scheduler also retries failed dispatches. Provider outages lasting beyond these
retries require a manual rerun or the next scheduled attempt. No trade orders are
submitted. Builds, stored images/results, Scheduler, and execution can incur costs.

Initial publication is tested with an immediate job execution before the web
service switches to the new image. To manually refresh:

```sh
gcloud run jobs execute sector-daily-refresh --project elvis-sector-momentum-20261103 --region us-east4 --wait
```
