-- Let the online chatbot READ the marketlens dataset, and nothing else.
GRANT `roles/bigquery.dataViewer`
ON SCHEMA `marketlens-517722.marketlens`
TO "serviceAccount:marketlens-api@marketlens-517722.iam.gserviceaccount.com";
