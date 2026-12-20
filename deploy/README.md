# Deploy the chatbot to Google Cloud

The chatbot (FastAPI + Ollama) runs on Cloud Run with an NVIDIA L4 graphics card, in
`europe-west1` (Belgium), because Warsaw has no Cloud Run GPUs. The data stays in BigQuery
in `europe-central2`.

**Cost:** about $1 per hour while it runs, $0 while it is off. It turns off by itself some
minutes after the last question.

Run the commands from the MarketLens project folder, in the VS Code terminal, one at a time.

## A. Set up (once, no running costs)

Set a budget alert first: https://console.cloud.google.com/billing → Budgets & alerts.

```powershell
# 1. Turn on the services (compute creates the account used in command 6)
gcloud services enable compute.googleapis.com run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --project marketlens-517722

# 2. A place to store the container image
gcloud artifacts repositories create marketlens --repository-format=docker --location=europe-west1 --project marketlens-517722

# 3. A separate account for the chatbot
gcloud iam service-accounts create marketlens-api --display-name="MarketLens API" --project marketlens-517722

# 4. Let that account run queries
gcloud projects add-iam-policy-binding marketlens-517722 --member="serviceAccount:marketlens-api@marketlens-517722.iam.gserviceaccount.com" --role="roles/bigquery.jobUser" --condition=None

# 5. Let that account read the marketlens dataset only
Get-Content deploy\grant_bigquery_access.sql -Raw | bq query --project_id=marketlens-517722 --location=europe-central2 --use_legacy_sql=false

# 6. Let Google's build service build images in this project
gcloud projects add-iam-policy-binding marketlens-517722 --member="serviceAccount:499425663476-compute@developer.gserviceaccount.com" --role="roles/cloudbuild.builds.builder" --condition=None
```

## B. Build the image (repeat after every code change)

```powershell
gcloud builds submit --tag europe-west1-docker.pkg.dev/marketlens-517722/marketlens/api --timeout=3600 --project marketlens-517722
```

## C. Deploy (private: only you can call it)

```powershell
gcloud run deploy marketlens-api --image europe-west1-docker.pkg.dev/marketlens-517722/marketlens/api --region europe-west1 --project marketlens-517722 --service-account marketlens-api@marketlens-517722.iam.gserviceaccount.com --gpu 1 --gpu-type nvidia-l4 --no-gpu-zonal-redundancy --cpu 4 --memory 16Gi --no-cpu-throttling --max-instances 1 --concurrency 4 --timeout 300 --no-allow-unauthenticated
```

## D. Test

```powershell
$url = gcloud run services describe marketlens-api --region europe-west1 --project marketlens-517722 --format="value(status.url)"
$token = gcloud auth print-identity-token
Invoke-RestMethod "$url/api/ask" -Method Post -Headers @{Authorization="Bearer $token"} -ContentType "application/json" -Body '{"question": "What was the net income of Apple in 2024?"}' -TimeoutSec 300
```

The answer should be 93.736 billion USD.

## Turn it off

```powershell
# Delete the running service (stops the GPU cost)
gcloud run services delete marketlens-api --region europe-west1 --project marketlens-517722

# Also delete the stored images
gcloud artifacts repositories delete marketlens --location europe-west1 --project marketlens-517722
```
