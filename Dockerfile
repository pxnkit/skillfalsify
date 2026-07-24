FROM node:22-alpine AS web-build
WORKDIR /build
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --system falsify && useradd --system --gid falsify --home-dir /app falsify
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY apps/api ./apps/api
COPY --from=web-build /build/dist ./apps/web/dist
RUN pip install --no-cache-dir .
RUN mkdir -p /app/reports/generated && chown -R falsify:falsify /app
USER falsify
EXPOSE 8000
CMD ["uvicorn", "skillfalsify.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
