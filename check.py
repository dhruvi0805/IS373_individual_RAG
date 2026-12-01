"""Replay the assignment question against the running Dopamenu HTTP app."""
import json
import os

from app import cosine, embed, stored, top_ids
from pathlib import Path
from urllib.request import Request, urlopen

BASE = os.getenv("DOPAMENU_CHECK_URL", "http://127.0.0.1:8000").rstrip("/")
EVIDENCE = Path(__file__).resolve().parent / "evidence"


def read_json(path, payload=None):
    request = BASE + path
    if payload is not None:
        request = Request(request, json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        return json.load(response)


def run_peer_review_check():
    question = "I want to make art out of scraps without paying."
    paraphrase = read_json("/ask", {"question": question, "minutes": 45, "budget": 0})
    tie = read_json("/ask", {"question": "Can I do something with paper?", "minutes": 45, "budget": 0})
    unrelated = read_json("/ask", {
        "question": "Find a free underwater welding class in Newark this weekend.",
        "minutes": 45, "budget": 0,
    })
    receipt, chunks = stored()
    eligible = [row for row, _ in chunks
                if row["kind"] == "activity" and row["minutes"] <= 45 and row["cost"] == 0]
    query_vector, *title_vectors = embed(
        [question] + [row["title"] for row in eligible], receipt["embedding_model"],
    )
    title_scores = sorted(
        [(cosine(query_vector, vector), row["id"]) for row, vector in zip(eligible, title_vectors)],
        key=lambda pair: (-pair[0], pair[1]),
    )
    title_leaders = top_ids([pair for pair in title_scores
                             if pair[0] >= paraphrase["minimum_cosine_similarity"]])
    outcomes = {
        "keyword_rank_one_hit": paraphrase["keyword_top_ids"] == ["ACT-01"],
        "title_only_rank_one_hit": title_leaders == ["ACT-01"],
        "title_and_passage_rank_one_hit": paraphrase["vector_top_ids"] == ["ACT-01"],
    }
    checks = {
        "keyword_tie_has_no_unique_winner": (
            tie["keyword_top_ids"] == ["ACT-01", "ACT-02"] and tie["keyword_top_result"] is None
        ),
        "vector_rank_tie_has_no_unique_winner": top_ids([(0.41, "ACT-01"), (0.41, "ACT-02")]) != ["ACT-01"],
        "unrelated_question_rejected_below_cutoff": (
            unrelated["best_eligible_cosine_similarity"] < unrelated["minimum_cosine_similarity"]
            and unrelated["retrieved"] == [] and unrelated["citations"] == []
            and unrelated["generation_model"] is None
        ),
    }
    return {
        "environment": "local HTTP app, real Ollama models",
        "paraphrase": paraphrase, "title_only_scores": dict((source_id, round(score, 6))
                                                           for score, source_id in title_scores),
        "title_only_top_ids": title_leaders, "paraphrase_rank_one_outcomes": outcomes,
        "keyword_tie": tie, "unrelated": unrelated, "checks": checks,
    }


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
    peer_review = run_peer_review_check()
    artifacts["peer-review-check.json"] = peer_review
    for name, artifact in artifacts.items():
        (EVIDENCE / name).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(artifacts["actual-check.json"], indent=2))
    if not all(checks.values()) or not all(peer_review["checks"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
