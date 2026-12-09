"""Verify the active activity index and chat retrieval against local Ollama."""

import json
import struct
from contextlib import closing
from time import perf_counter
from urllib.request import Request, urlopen
from uuid import uuid4

from app import EMBED_MODEL, SOURCE, connect, cosine, embed
from activity_retrieval import embedding_query


def check_catalog():
    with closing(connect(vector=True)) as db:
        archives = {key: json.loads(card) for key, card in db.execute(
            "SELECT id, chunk FROM chunks WHERE status = 'archived'"
        )}
        source = {card["id"]: card for card in json.loads(SOURCE.read_bytes())
                  if card["kind"] == "activity"}
        assert archives == source and len(archives) == 82
        rows = db.execute("""
            SELECT activity_id, card, embedding_text, embedding
            FROM activities JOIN activity_vectors USING (activity_id)
            WHERE status = 'active'
        """).fetchall()
        assert len(rows) == db.execute("SELECT count(*) FROM activity_vectors").fetchone()[0] == 37
        assert db.execute("SELECT status FROM activities WHERE activity_id = 'ACT-162'").fetchone()[0] == "archived"
        cards = {row[0]: json.loads(row[1]) for row in rows}
        assert not cards.keys() & archives.keys()
        assert len({card["source_activity_id"] for card in cards.values()
                    if "source_activity_id" in card}) == 35
        assert (cards["ACT-195"]["cost"], cards["ACT-195"]["location"], cards["ACT-195"]["tags"]) == (
            8, "Akihi", ["puzzles", "games", "hunger", "social"]
        )
        skate = cards["ACT-196"]
        assert (skate["cost"], skate["location"], skate["tags"], skate["energy_level"],
                skate["motivation_requirement"]) == (20, "Branch Brook", ["social", "active", "fun"], "low", "low")
        vectors = {row[0]: struct.unpack("<384f", row[3]) for row in rows}
    fresh = embed([row[2] for row in rows], EMBED_MODEL)
    assert all(cosine(vector, vectors[row[0]]) > 0.999 for row, vector in zip(rows, fresh, strict=True))
    return vectors


def post(route, payload):
    request = Request("http://127.0.0.1:8000" + route, json.dumps(payload).encode(),
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def check_search(vectors, message, expected_id, context=()):
    start = perf_counter()
    result = post("/dialogue", {"message": message, "context": list(context), "session_id": str(uuid4())})
    elapsed_ms = round((perf_counter() - start) * 1000, 2)
    query = embed([embedding_query(message, context)], EMBED_MODEL)[0]
    expected = sorted(
        ((key, cosine(query, vector)) for key, vector in vectors.items()),
        key=lambda item: (-item[1], item[0]),
    )
    actual = [(row["id"], row["similarity"]) for row in result["retrieved"]]
    assert [key for key, _ in actual] == [key for key, _ in expected][:12]
    assert all(abs(score - reference) < 1e-5 for (_, score), (_, reference) in zip(actual, expected))
    if expected_id:
        assert actual[0][0] == expected_id
    return {"message": message, "match_count": len(actual), "top_three": actual[:3], "elapsed_ms": elapsed_ms,
            "explanation_mode": result["explanation_mode"], "first_explanation": result["retrieved"][0]["explanation"]}


if __name__ == "__main__":
    vectors = check_catalog()
    checks = [
        check_search(vectors, "Bubble Tea at Akihi", "ACT-195"),
        check_search(vectors, "Roller Skating at Branch Brook", "ACT-196"),
        check_search(vectors, "food", None),
        check_search(vectors, "akhihi", "ACT-195"),
        check_search(vectors, "boba", "ACT-180"),
        check_search(vectors, "skating", "ACT-196"),
        check_search(vectors, "Repair a broken aircraft turbine", None),
    ]
    empty = post("/dialogue", {"message": "I only have 4 minutes.", "session_id": str(uuid4())})
    assert not empty["retrieved"] and empty["empty_message"]
    print(json.dumps({"archived": 82, "active": len(vectors), "checks": checks}, indent=2))
