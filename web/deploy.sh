#!/usr/bin/env bash
set -euo pipefail
PROJECT_ID=elvis-sector-momentum-20261103
REGION=us-east4
BUILD_ACCOUNT=sector-web-build@${PROJECT_ID}.iam.gserviceaccount.com
RUNTIME_ACCOUNT=sector-web-runtime@${PROJECT_ID}.iam.gserviceaccount.com

gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --project "$PROJECT_ID"
if ! gcloud iam service-accounts describe "$BUILD_ACCOUNT" --project "$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts create sector-web-build --display-name 'Sector dashboard build' --project "$PROJECT_ID"
fi
if ! gcloud iam service-accounts describe "$RUNTIME_ACCOUNT" --project "$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts create sector-web-runtime --display-name 'Sector dashboard runtime' --project "$PROJECT_ID"
fi
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$BUILD_ACCOUNT" --role roles/run.builder --condition=None --quiet
cd "$(dirname "$0")"
gcloud run deploy sector-momentum --source . --project "$PROJECT_ID" --region "$REGION" \
  --build-service-account "projects/$PROJECT_ID/serviceAccounts/$BUILD_ACCOUNT" \
  --service-account "$RUNTIME_ACCOUNT" --no-allow-unauthenticated \
  --min-instances 0 --max-instances 1 --memory 256Mi --cpu 1 --quiet
gcloud run services add-iam-policy-binding sector-momentum --project "$PROJECT_ID" --region "$REGION" \
  --member allUsers --role roles/run.invoker --quiet
gcloud run services describe sector-momentum --project "$PROJECT_ID" --region "$REGION" --format='value(status.url)'
