FROM node:24-slim AS web
WORKDIR /web
COPY protocol2study/web/package.json protocol2study/web/package-lock.json ./
RUN npm ci
COPY protocol2study/web/ ./
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /srv/app
COPY llm-lens/sdk /srv/llm-lens/sdk
COPY protocol2study/pyproject.toml protocol2study/uv.lock ./
RUN uv sync --frozen --no-dev
COPY protocol2study/p2s ./p2s
COPY --from=web /web/dist ./web/dist
ENV PATH="/srv/app/.venv/bin:$PATH"
USER nobody
EXPOSE 8300
CMD ["uvicorn", "p2s.api:app", "--host", "0.0.0.0", "--port", "8300", "--proxy-headers", "--forwarded-allow-ips=*"]
