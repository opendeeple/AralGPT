FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
# Whisper needs GPU-enabled torch to transcribe at a usable speed — the
# backend container gets GPU access via docker-compose's device reservation,
# shared with Ollama's LLM inference on the same card. Plain `pip install
# torch` now defaults to a CPU-only build (confirmed empirically — it does
# NOT pull CUDA support automatically), so the CUDA wheel must be requested
# explicitly. cu132 matches this deploy target's driver (CUDA 13.2); check
# `nvidia-smi` on the host before changing this if the target server differs.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cu132 \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
