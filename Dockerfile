# Stage 1: Build React + TypeScript + Tailwind SPA bundle (with embedded manual screenshots)
FROM node:20-slim AS web-builder
WORKDIR /app/web_ui
COPY web_ui/package.json web_ui/package-lock.json* ./
RUN npm ci || npm install
COPY web_ui/ ./
RUN npm run build

# Stage 2: Production Python 3.12 + HiGHS MILP + FastAPI Runtime
# Compatible with Hugging Face Spaces (UID 1000, port 7860), Railway & Render (dynamic $PORT)
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860 \
    MPLCONFIGDIR=/tmp/matplotlib

# Install lightweight Chinese fonts for ReportLab PDF & Matplotlib proposals
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-wqy-microhei fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 user

WORKDIR /app
COPY requirements.txt pyproject.toml ./
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY mg_optsim/ ./mg_optsim/
COPY configs/ ./configs/
COPY outputs/overseas_ci/ ./outputs/overseas_ci/
COPY outputs/island_gfm/ ./outputs/island_gfm/
COPY outputs/aidc_microgrid/ ./outputs/aidc_microgrid/
COPY --from=web-builder /app/web_ui/dist ./web_ui/dist
COPY --from=web-builder /app/web_ui/public/manual_shots ./web_ui/public/manual_shots

# Pre-generate the illustrated Word (.docx) user manual inside the image and grant UID 1000 write access
RUN mkdir -p /app/outputs/web_runs /app/outputs/web_uploads /app/outputs/weather_cache /tmp/matplotlib \
    && python -c "from mg_optsim.reporters.manual_builder import build_user_manual_docx; build_user_manual_docx()" \
    && chown -R user:user /app /tmp/matplotlib

USER user
EXPOSE 7860

CMD ["sh", "-c", "uvicorn mg_optsim.web.server:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]
