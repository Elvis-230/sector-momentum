#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PROJECT_ID=elvis-sector-momentum-20261103
REGION=us-east4
BUCKET=elvis-sector-momentum-results-838557212199
BUILD_ACCOUNT=sector-web-build@${PROJECT_ID}.iam.gserviceaccount.com
WEB_ACCOUNT=sector-web-runtime@${PROJECT_ID}.iam.gserviceaccount.com
UPDATE_ACCOUNT=sector-refresh@${PROJECT_ID}.iam.gserviceaccount.com
SCHEDULE_ACCOUNT=sector-schedule@${PROJECT_ID}.iam.gserviceaccount.com
IMAGE=${REGION}-docker.pkg.dev/${PROJECT_ID}/cloud-run-source-deploy/sector-dashboard:daily-v1

gcloud services enable cloudscheduler.googleapis.com --project "$PROJECT_ID"
if ! gcloud storage buckets describe "gs://$BUCKET" --project "$PROJECT_ID" >/dev/null 2>&1; then
 gcloud storage buckets create "gs://$BUCKET" --project "$PROJECT_ID" --location "$REGION" --uniform-bucket-level-access --public-access-prevention
fi
for ACCOUNT in sector-refresh sector-schedule; do
 if ! gcloud iam service-accounts describe "$ACCOUNT@$PROJECT_ID.iam.gserviceaccount.com" --project "$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$ACCOUNT" --project "$PROJECT_ID"
 fi
done
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member "serviceAccount:$WEB_ACCOUNT" --role roles/storage.objectViewer --quiet
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member "serviceAccount:$UPDATE_ACCOUNT" --role roles/storage.objectUser --quiet
# Seed once so the dashboard can retain the previous snapshot on an initial failure.
if ! gcloud storage ls "gs://$BUCKET/latest.json" >/dev/null 2>&1; then
 gcloud storage cp latest-targets.json "gs://$BUCKET/latest.json"
fi
gcloud builds submit . --project "$PROJECT_ID" --region "$REGION" --config cloudbuild.dashboard.yaml \
 --substitutions "_IMAGE=$IMAGE" --service-account "projects/$PROJECT_ID/serviceAccounts/$BUILD_ACCOUNT" --quiet

gcloud run jobs deploy sector-daily-refresh --project "$PROJECT_ID" --region "$REGION" --image "$IMAGE" \
 --service-account "$UPDATE_ACCOUNT" --command python --args refresh.py \
 --set-env-vars "RESULTS_BUCKET=$BUCKET" --tasks 1 --parallelism 1 --max-retries 3 --task-timeout 600s --cpu 1 --memory 512Mi --quiet
gcloud run jobs add-iam-policy-binding sector-daily-refresh --project "$PROJECT_ID" --region "$REGION" \
 --member "serviceAccount:$SCHEDULE_ACCOUNT" --role roles/run.invoker --quiet
# Initial end-to-end run must succeed before switching the public web application.
gcloud run jobs execute sector-daily-refresh --project "$PROJECT_ID" --region "$REGION" --wait --quiet

gcloud run deploy sector-momentum --project "$PROJECT_ID" --region "$REGION" --image "$IMAGE" \
 --service-account "$WEB_ACCOUNT" --set-env-vars "RESULTS_BUCKET=$BUCKET" \
 --min-instances 0 --max-instances 1 --cpu 1 --memory 512Mi --quiet

SCHEDULE_ARGS=(--project "$PROJECT_ID" --location "$REGION" --schedule '30 17 * * 1-5' --time-zone America/New_York \
 --uri "https://run.googleapis.com/v2/projects/$PROJECT_ID/locations/$REGION/jobs/sector-daily-refresh:run" \
 --http-method POST --oauth-service-account-email "$SCHEDULE_ACCOUNT" \
 --oauth-token-scope https://www.googleapis.com/auth/cloud-platform --message-body '{}' \
 --headers Content-Type=application/json --max-retry-attempts 3 --min-backoff 300s --max-backoff 900s --quiet)
if gcloud scheduler jobs describe sector-after-close --project "$PROJECT_ID" --location "$REGION" >/dev/null 2>&1; then
 gcloud scheduler jobs update http sector-after-close "${SCHEDULE_ARGS[@]}"
else
 gcloud scheduler jobs create http sector-after-close "${SCHEDULE_ARGS[@]}"
fi
gcloud scheduler jobs describe sector-after-close --project "$PROJECT_ID" --location "$REGION" --format='yaml(name,schedule,timeZone,state,httpTarget.uri,httpTarget.oauthToken.serviceAccountEmail)'
