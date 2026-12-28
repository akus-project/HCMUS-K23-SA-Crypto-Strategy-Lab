FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app
RUN python -m pip install --no-cache-dir --root-user-action=ignore uv==0.13.10
COPY backend/pyproject.toml backend/uv.lock ./
COPY backend/src ./src
COPY migrations ./migrations

FROM base AS dev
RUN uv sync --locked --extra dev --no-editable
ENV PATH="/app/.venv/bin:${PATH}"

FROM base AS runtime
RUN uv sync --locked --no-dev --no-editable
ENV PATH="/app/.venv/bin:${PATH}"
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "lab.api:app", "--host", "0.0.0.0", "--port", "8000"]

# Isolated sentiment worker: adds the pinned CPU model runtime; weights stay
# outside the image in a read-only local cache mounted at /models.
FROM base AS sentiment
RUN uv sync --locked --no-dev --extra sentiment --no-editable
ENV PATH="/app/.venv/bin:${PATH}" \
    HF_HOME=/models \
    HF_HUB_OFFLINE=1
USER 10001:10001
CMD ["python", "-m", "lab.news.run_once"]
