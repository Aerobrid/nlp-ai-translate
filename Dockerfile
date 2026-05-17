FROM python:3.11-slim

WORKDIR /app

# Install system dependencies (redis, prometheus, supervisor)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    redis-server \
    prometheus \
    supervisor \
    curl \
    wget \
    && rm -rf /var/lib/apt/lists/*

# Download and install Grafana binary
RUN mkdir -p /opt/grafana && \
    wget -q https://dl.grafana.com/oss/release/grafana-11.1.0.linux-amd64.tar.gz -O /tmp/grafana.tar.gz && \
    tar -xzf /tmp/grafana.tar.gz -C /opt/grafana --strip-components=1 && \
    rm /tmp/grafana.tar.gz && \
    mkdir -p /var/lib/grafana && \
    mkdir -p /var/log/grafana

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir mlflow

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
COPY backend/ ./backend/
COPY ml/ ./ml/
COPY monitoring/ ./monitoring/
COPY supervisord.conf /etc/supervisor/conf.d/supervisord.conf

# Create directories for logs and data
RUN mkdir -p /var/log/services \
    && mkdir -p /prometheus \
    && mkdir -p /mlflow/artifacts \
    && mkdir -p /grafana/storage \
    && touch /var/log/services/{fastapi,redis,prometheus,grafana,mlflow}.{out,err}.log \
    && chmod 755 /var/log/services

# Expose all service ports
EXPOSE 8000 6379 9090 3000 5000

# Run supervisord (manages all processes)
CMD ["supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]

