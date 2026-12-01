"""Replay the assignment question against the running Dopamenu HTTP app."""
import json
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"
EVIDENCE = Path(__file__).resolve().parent / "evidence"


def read_json(path, payload=None):
    request = BASE + path
    if payload is not None:
        request = Request(request, json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        return json.load(response)


def main():
    with urlopen(BASE, timeout=10) as response:
        assert b"Ask Dopamenu" in response.read()
    source = next(row for row in read_json("/source") if row["id"] == "ACT-01")
    receipt = read_json("/import")
    stored = next(row for row in read_json("/stored")["chunks"] if row["id"] == "ACT-01")
    result = read_json("/ask", {
        "question": "Can I make a paper collage in 45 minutes for $0?",
        "minutes": 45, "budget": 0,
    })
    checks = {
        "source_matches_stored_chunk": all(stored[key] == value for key, value in source.items()),
        "stored_embedding_dimension_matches_import": stored["vector_dimensions"] == receipt["dimensions"],
        "expected_card_ranked_first": bool(result["retrieved"]) and result["retrieved"][0]["id"] == "ACT-01",
        "stored_passage_matches_top_result": bool(result["retrieved"]) and result["retrieved"][0]["passage"] == stored["passage"],
        "all_results_fit_limits": all(row["minutes"] <= 45 and row["cost"] == 0 for row in result["retrieved"]),
        "answer_cites_expected_card": "ACT-01" in result["citations"] and result["citation_check"] == "valid source IDs",
        "answer_mentions_expected_time_and_cost": "30 minute" in result["answer"].lower() and "$0" in result["answer"],
    }
    artifacts = {
        "import-record.json": receipt,
        "stored-chunk.json": stored,
        "actual-check.json": {"environment": "local HTTP app, real Ollama models",
                              "endpoint": "POST /ask", **result, "checks": checks},
    }
    for name, artifact in artifacts.items():
        (EVIDENCE / name).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(artifacts["actual-check.json"], indent=2))
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
