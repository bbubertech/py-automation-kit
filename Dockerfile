FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AUTOKIT_LOG_FORMAT=json \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home autokit && mkdir -p /app/data /app/reports && chown -R autokit /app
USER autokit

ENTRYPOINT ["autokit"]
CMD ["--help"]
