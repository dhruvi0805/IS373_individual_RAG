# Phase 1 — Core infrastructure

Based on [CHANGEDPLAN.md](../CHANGEDPLAN.md#phase-1-core-infrastructure).

## Prerequisite check

- [x] Python 3.11 and Docker Compose are available. The local Docker engine reported 16 logical CPUs and 7.6 GiB RAM. Selected `qwen2.5:0.5b` for generation and `all-minilm` for embeddings.

## Scope

Set up FastAPI, persistent SQLite with sqlite-vec, and Ollama on the Compose network.

## Acceptance checks

- [x] A fresh local Compose start reached FastAPI and reported sqlite-vec v0.1.9.
- [x] The backend received a 384-dimensional embedding from `all-minilm` and generated text from `qwen2.5:0.5b` through the Compose network. Browsing and signed dispensing returned a receipt for ACT-01.
- [x] A Compose restart preserved all 83 catalog records, the original import timestamp, and both Ollama model IDs.

## Definition of done

Local startup is documented in [README.md](../README.md#run-the-local-app). The isolated verification stack used `DOPAMENU_PORT=8001` and the Compose project `dopamenu-sprint1`. The existing eight Python tests passed. The native FastAPI run served the same frontend index as the previous preview.
