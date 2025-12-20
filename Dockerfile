FROM python:3.10-slim-bookworm AS builder

# Install build deps if needed (none for your requirements, but safe)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        ffmpeg \
    && apt-get clean && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements
COPY requirements.txt .

# Install Python deps in builder (no cache to keep layer small)
RUN pip install --no-cache-dir -r requirements.txt

# Final stage - slim runtime
FROM python:3.10-slim-bookworm

# Install only runtime deps (ffmpeg)
RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy installed Python packages from builder
COPY --from=builder /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages

# Copy app code
COPY . /app

EXPOSE 31415

CMD ["python", "-u", "./runShortGPT.py"]
