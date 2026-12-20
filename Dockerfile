# The online chatbot: FastAPI + Ollama together in one container, for Cloud Run with a GPU.
# How to build and deploy it: deploy/README.md

FROM ollama/ollama:0.40.24 AS ollama

FROM python:3.13-slim

# The system packages that the official Ollama image also installs
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates libvulkan1 libopenblas0 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ollama /usr/bin/ollama /usr/bin/ollama
COPY --from=ollama /usr/lib/ollama /usr/lib/ollama

# So Ollama finds the graphics card that Cloud Run adds.
# OLLAMA_KEEP_ALIVE=-1 keeps the model loaded for as long as the server runs.
ENV LD_LIBRARY_PATH=/usr/local/nvidia/lib:/usr/local/nvidia/lib64 \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility \
    NVIDIA_VISIBLE_DEVICES=all \
    OLLAMA_MODELS=/models/ollama \
    OLLAMA_KEEP_ALIVE=-1 \
    OLLAMA_CONTEXT_LENGTH=8192 \
    HF_HOME=/models/huggingface \
    PYTHONUNBUFFERED=1

WORKDIR /app

# The CPU version of PyTorch is much smaller. The search model does not need the GPU.
COPY requirements.txt .
RUN pip install --no-cache-dir torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# Put both models inside the image, so the server does not download them at every start.
# If you change these, also change OLLAMA_MODEL / EMBEDDING_MODEL in config/companies.py.
ENV OLLAMA_MODEL=qwen3:4b-instruct \
    EMBEDDING_MODEL=all-MiniLM-L6-v2
RUN ollama serve & \
    until ollama list > /dev/null 2>&1; do sleep 1; done; \
    ollama pull "$OLLAMA_MODEL"
RUN python -c "import os; from sentence_transformers import SentenceTransformer; SentenceTransformer(os.environ['EMBEDDING_MODEL'])"
ENV HF_HUB_OFFLINE=1

COPY config ./config
COPY marketlens ./marketlens
COPY deploy/start.sh ./start.sh

ENV LLM_PROVIDER=ollama \
    API_WARM_UP=1
CMD ["sh", "start.sh"]
