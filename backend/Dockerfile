# Start from a small, official Python image
FROM python:3.12-slim

# Python settings, one per line (no backslashes needed)
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV HF_HOME=/opt/hf-cache

# All following commands run inside /app
WORKDIR /app

# CPU-only PyTorch first (the default build includes large GPU libraries)
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch

# Dependencies (cached unless requirements.txt changes)
COPY requirements.txt .
RUN pip install -r requirements.txt

# Download the embedding model during the build
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Make the model files readable by the non-root user
RUN chmod -R a+rX /opt/hf-cache

# Never download models at runtime
ENV HF_HUB_OFFLINE=1

# Copy the application code
COPY . .

# Run as a normal user, not root
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# Health check on one line
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)" || exit 1

# Start the API with one worker (state is in memory)
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]