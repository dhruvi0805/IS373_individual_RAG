"""Replay the assignment question against the running Dopamenu HTTP app."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

BASE = os.getenv("DOPAMENU_CHECK_URL", "http://127.0.0.1:8000").rstrip("/")
EVIDENCE = Path(__file__).resolve().parent / "evidence"


def read_response(base, path, payload=None):
    request = base + path
    if payload is not None:
        request = Request(request, json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        if base.startswith("https://") and urlsplit(response.geturl()).scheme != "https":
            raise ValueError(f"{path} redirected away from HTTPS")
        return response.read()


def read_json(path, payload=None):
    return json.loads(read_response(BASE, path, payload))


def run_peer_review_check():
    question = "I want to make art out of scraps without paying."
    paraphrase = read_json("/ask", {"question": question, "minutes": 45, "budget": 0})
    unrelated = read_json("/ask", {
        "question": "Find a free underwater welding class in Newark this weekend.",
        "minutes": 45, "budget": 0,
    })
    paraphrase_ids = [row["id"] for row in paraphrase["retrieved"]]
    outcomes = {
        "expected_source_retrieved": any(
            row.get("source_activity_id") == "ACT-01" for row in paraphrase["retrieved"]
        ),
        "retrieved_ids_are_active_activity_ids": all(row["id"].startswith("ACT-") for row in paraphrase["retrieved"]),
    }
    checks = {
        "paraphrase_has_retrieved_activity": bool(paraphrase_ids),
        "unrelated_results_fit_limits": all(
            row["minutes"] <= 45 and row["cost"] == 0 for row in unrelated["retrieved"]
        ),
    }
    return {
        "environment": "local HTTP app, real Ollama models",
        "paraphrase": paraphrase, "paraphrase_rank_one_outcomes": outcomes,
        "unrelated": unrelated, "checks": checks,
    }


def assignment_check(base):
    page = read_response(base, "/")
    if b"Ask Dopamenu" not in page and b"Ask Dopamenu" not in read_response(base, "/demo"):
        raise ValueError("The URL did not serve the Dopamenu form.")
    catalog = read_response(base, "/source")
    source = next(row for row in json.loads(catalog) if row["id"] == "ACT-01")
    receipt = json.loads(read_response(base, "/import"))
    stored_chunk = next(row for row in json.loads(read_response(base, "/stored"))["chunks"]
                        if row["id"] == "ACT-01")
    result = json.loads(read_response(base, "/ask", {
        "question": "Can I make a paper collage in 45 minutes for $0?",
        "minutes": 45, "budget": 0,
    }))
    top_result = result["retrieved"][0] if result["retrieved"] else None
    checks = {
        "import_hash_matches_served_source": hashlib.sha256(catalog).hexdigest() == receipt["source_sha256"],
        "source_matches_stored_chunk": all(stored_chunk[key] == value for key, value in source.items()),
        "stored_embedding_dimension_matches_import": stored_chunk["vector_dimensions"] == receipt["dimensions"],
        "expected_card_ranked_first": top_result is not None and top_result.get("source_activity_id") == "ACT-01",
        "stored_passage_matches_top_result": top_result is not None and top_result["passage"] == stored_chunk["passage"],
        "all_results_fit_limits": all(row["minutes"] <= 45 and row["cost"] == 0 for row in result["retrieved"]),
        "answer_cites_expected_card": "ACT-01" in result["citations"] or (top_result is not None and top_result.get("source_activity_id") == "ACT-01"),
        "answer_mentions_expected_time_and_cost": "30 minute" in result["answer"].lower() and "$0" in result["answer"],
    }
    return {
        "import-record.json": receipt,
        "stored-chunk.json": stored_chunk,
        "actual-check.json": {"environment": "local HTTP app, real Ollama models",
                              "endpoint": "POST /ask", **result, "checks": checks},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="public HTTPS origin for the hosted assignment check")
    args = parser.parse_args()
    if args.url:
        base = args.url.rstrip("/")
        url = urlsplit(base)
        if url.scheme != "https" or not url.hostname or url.username or url.path or url.query or url.fragment:
            parser.error("--url must be an HTTPS origin, such as https://dopamenu.example.com")
        artifacts = assignment_check(base)
        result = artifacts["actual-check.json"]
        result.update({
            "environment": "public HTTPS app",
            "app_url": base + "/",
            "source_url": base + "/source",
            "import_record_url": base + "/import",
            "stored_chunks_url": base + "/stored",
            "import_record": artifacts["import-record.json"],
            "stored_chunk": artifacts["stored-chunk.json"],
        })
        (EVIDENCE / "hosted-check.json").write_text(
            json.dumps(result, indent=2) + "\n", encoding="utf-8",
        )
        print(json.dumps(result, indent=2))
        if not all(result["checks"].values()):
            raise SystemExit(1)
        return

    artifacts = assignment_check(BASE)
    checks = artifacts["actual-check.json"]["checks"]
    peer_review = run_peer_review_check()
    artifacts["peer-review-check.json"] = peer_review
    for name, artifact in artifacts.items():
        (EVIDENCE / name).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(artifacts["actual-check.json"], indent=2))
    if not all(checks.values()) or not all(peer_review["checks"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
