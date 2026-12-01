FROM python:3.11-slim
WORKDIR /app
COPY app.py index.html ./
COPY corpus/ corpus/
COPY evidence/ evidence/
ENV DOPAMENU_DB=/data/catalog.sqlite
EXPOSE 8000
CMD ["sh", "-c", "python app.py import && exec python app.py serve --host 0.0.0.0"]
