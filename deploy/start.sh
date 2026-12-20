#!/bin/sh
# Runs inside the container: start Ollama, then the API (which loads the models).

ollama serve &
until ollama list > /dev/null 2>&1; do sleep 0.5; done

# Cloud Run chooses the port
exec python -m uvicorn marketlens.api:app --host 0.0.0.0 --port "${PORT:-8080}"
