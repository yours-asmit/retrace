# The public demo. For local use, ./retrace.sh is simpler.
FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/browsers RETRACE_PUBLIC=1 RETRACE_DATA=/data RETRACE_RESULTS=/app/results RETRACE_SLOTS=2
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && playwright install --with-deps --only-shell chromium && rm -rf /var/lib/apt/lists/*
COPY retrace retrace
COPY demo_sites demo_sites
RUN useradd --create-home app && mkdir -p /data results && chown app /data results
USER app
CMD ["sh", "-c", "RETRACE_PORT=${PORT:-8100} exec python -m retrace serve"]
