FROM node:24-alpine AS frontend
WORKDIR /build
RUN npm install --global pnpm@11.25.0
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/index.html frontend/vite.config.ts frontend/tsconfig.json ./
COPY frontend/src/ src/
COPY frontend/public/ public/
RUN pnpm build

FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py api.py activity_dataset.py activity_retrieval.py activity_ranking.py activity_dialogue.py mood_search.py index.html retrieval-preview.html ./
COPY corpus/ corpus/
COPY evidence/ evidence/
COPY --from=frontend /build/dist/ frontend/dist/
ENV DOPAMENU_DB=/data/catalog.sqlite
EXPOSE 8000
CMD ["sh", "-c", "python app.py import --if-needed && python activity_dataset.py && exec python app.py serve --host 0.0.0.0"]
