FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download models at build time for faster startup
RUN python -c "from transformers import AutoTokenizer, AutoModelForSeq2SeqLM; \
    models = [ \
        'Helsinki-NLP/opus-mt-en-es', \
        'Helsinki-NLP/opus-mt-es-en', \
        'Helsinki-NLP/opus-mt-en-fr', \
        'Helsinki-NLP/opus-mt-en-de' \
    ]; \
    [AutoTokenizer.from_pretrained(m) for m in models]; \
    [AutoModelForSeq2SeqLM.from_pretrained(m) for m in models]"

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Run application
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
