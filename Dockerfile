FROM python:3.11-slim

WORKDIR /app

# Dependencias do sistema para Chromium (Playwright)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libdbus-1-3 \
    libxkbcommon0 \
    libatspi2.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libpango-1.0-0 \
    libcairo2 \
    libasound2 \
    libwayland-client0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY src/ src/
COPY scripts/ scripts/

# Instala dependencias + Playwright + Chromium
RUN pip install --no-cache-dir ".[browser]" \
    && playwright install chromium --with-deps

# Volume para persistir auth.json entre restarts
VOLUME ["/app/auth"]

EXPOSE 8000

CMD ["uvicorn", "ml_coupon_validator.main:app", "--host", "0.0.0.0", "--port", "8000"]
