import argparse
import base64
import hmac
import hashlib
import json
import logging
import math
import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from mood_search import analyze, profile

LOGGER = logging.getLogger("dopamenu")
ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend/dist"
SOURCE = ROOT / "corpus/catalog.json"
DATABASE = Path(os.getenv("DOPAMENU_DB", str(ROOT / "data/catalog.sqlite")))
OLLAMA = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
EMBED_MODEL = os.getenv("EMBED_MODEL", "all-minilm")
ANSWER_MODEL = os.getenv("ANSWER_MODEL", "qwen2.5:0.5b")
BROWSE_KEY = os.urandom(32)
BROWSE_TTL = 900
MOOD_PRESETS = {"creative", "playful", "relaxed", "active", "focused", "social", "adventurous", "curious"}
MOOD_FILLER = {"after", "feel", "feeling", "get", "just", "like", "need", "really", "something",
               "today", "very", "want", "would", "newark", "njit", "weekend", "find", "show", "recommend",
               "not", "no", "never", "don", "doesn", "t"}


def model_request(path, payload):
    started = time.perf_counter()
    request = Request(OLLAMA + path, json.dumps(payload).encode(),
                      {"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=180) as response:
            result = json.load(response)
    except OSError:
        LOGGER.exception("Ollama request failed: %s", path)
        raise
    finally:
        LOGGER.debug("Ollama request %s completed in %.0fms", path, (time.perf_counter() - started) * 1000)
    return result


def embed(texts, model):
    return model_request("/api/embed", {"model": model, "input": texts})["embeddings"]


def connect(*, vector=False):
    if vector:
        import sqlite_vec

        DATABASE.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATABASE, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout = 30000")
    db.execute("PRAGMA foreign_keys = ON")
    if vector:
        try:
            db.enable_load_extension(True)
            sqlite_vec.load(db)
            db.enable_load_extension(False)
        except Exception:
            db.close()
            raise
    return db


def import_catalog():
    raw = SOURCE.read_bytes()
    records = json.loads(raw)
    if len({row["id"] for row in records}) != len(records):
        raise ValueError("Source IDs must be unique.")
    texts = []
    for row in records:
        context = row.get("receipt_context", {})
        if not isinstance(context, dict) or not all(
            key in profile(row) and isinstance(note, str) and 0 < len(note.strip()) <= 200
            for key, note in context.items()
        ):
            raise ValueError(f'Invalid receipt context for {row["id"]}.')
        parts = [row["title"], row["passage"]]
        if row.get("moods"):
            parts.append("Moods: " + ", ".join(row["moods"]))
        if row.get("venue_name"):
            parts.append(row["venue_name"])
        texts.append("\n".join(parts))
    vectors = []
    for offset in range(0, len(texts), 16):
        batch = texts[offset:offset + 16]
        embeddings = embed(batch, EMBED_MODEL)
        if len(embeddings) != len(batch):
            raise ValueError("Embedding response does not match the catalog batch.")
        vectors.extend(embeddings)
    if len(vectors) != len(records) or len({len(vector) for vector in vectors}) != 1:
        raise ValueError("Embedding response does not match the catalog.")
    receipt = {
        "source": "corpus/catalog.json",
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "imported_at_utc": datetime.now(timezone.utc).isoformat(),
        "corpus_version": 4,
        "permission": "Original activity descriptions for the class demo. Real venue records link to public sources.",
        "embedding_model": EMBED_MODEL,
        "dimensions": len(vectors[0]),
        "stored_chunks": len(records),
        "source_ids": [row["id"] for row in records],
    }
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS chunks (id TEXT PRIMARY KEY, chunk TEXT, vector TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS imports (receipt TEXT)")
        db.execute("DELETE FROM imports")
        db.executemany("INSERT INTO chunks (id, chunk, vector) VALUES (?, ?, ?) "
                       "ON CONFLICT (id) DO UPDATE SET chunk=excluded.chunk, vector=excluded.vector",
                       [(row["id"], json.dumps(row), json.dumps(vector))
                        for row, vector in zip(records, vectors)])
        db.execute("INSERT INTO imports VALUES (?)", (json.dumps(receipt),))
    return receipt


def stored():
    with closing(connect()) as db, db:
        db.execute("BEGIN")
        imported = db.execute("SELECT receipt FROM imports").fetchone()
        if imported is None:
            raise ValueError("Catalog has no import record.")
        receipt = json.loads(imported["receipt"])
        source_ids = receipt.get("source_ids")
        if (not isinstance(source_ids, list) or not source_ids
                or not all(isinstance(source_id, str) for source_id in source_ids)):
            raise ValueError("Catalog import record has no valid source IDs.")
        placeholders = ", ".join("?" for _ in source_ids)
        rows = [(json.loads(row["chunk"]), json.loads(row["vector"]))
                for row in db.execute(
                    f"SELECT chunk, vector FROM chunks WHERE id IN ({placeholders}) ORDER BY id",
                    source_ids,
                )]
    return receipt, rows


def import_catalog_if_needed():
    try:
        receipt, rows = stored()
        raw = SOURCE.read_bytes()
        catalog_hash = hashlib.sha256(raw).hexdigest()
        source_ids = {row["id"] for row in json.loads(raw)}
        if (receipt["source_sha256"] == catalog_hash
                and receipt["embedding_model"] == EMBED_MODEL
                and set(receipt.get("source_ids", [])) == source_ids
                and {row["id"] for row, _ in rows} == source_ids
                and len(rows) == receipt["stored_chunks"]):
            return receipt
    except (sqlite3.Error, ValueError, KeyError):
        pass
    return import_catalog()


def cosine(left, right):
    return sum(a * b for a, b in zip(left, right)) / (math.hypot(*left) * math.hypot(*right))


def words(text):
    return set(re.findall(r"[a-z]+", text.lower())) - {
        "a", "an", "and", "can", "do", "for", "i", "in", "is", "it", "me",
        "my", "of", "the", "to", "with", "what", "have", "how", "minutes", "free",
    }


def top_ids(scored):
    if not scored:
        return []
    best = round(scored[0][0], 6)
    return [source_id for score, source_id in scored if round(score, 6) == best]


def sign_selection(question, receipt, cards, minutes=None, budget=None, max_distance=None, session_id=None):
    selection = {
        "question": question, "minutes": minutes, "budget": budget,
        "max_distance": max_distance,
        "revision": receipt["imported_at_utc"],
        "ids": [card["id"] for card in cards],
        "session_id": session_id,
        "matches": {
            card["id"]: list(dict.fromkeys(
                key for key in card.get("matched_keywords", []) + card.get("matched_signals", [])
                + card.get("matched_presets", []) if key in card["receipt_context"]
            ))
            for card in cards if card.get("receipt_context")
        },
        "expires": time.time() + BROWSE_TTL,
    }
    payload = base64.urlsafe_b64encode(json.dumps(selection).encode())
    signature = hmac.digest(BROWSE_KEY, payload, "sha256").hex()
    return payload.decode() + "." + signature


def read_selection(token, activity_id):
    payload, separator, signature = token.partition(".")
    expected = hmac.digest(BROWSE_KEY, payload.encode(), "sha256").hex()
    if not separator or not hmac.compare_digest(signature.encode(), expected.encode()):
        return None
    selection = json.loads(base64.urlsafe_b64decode(payload))
    if selection["expires"] <= time.time() or activity_id not in selection["ids"]:
        return None
    return selection


def vend_selection(token, activity_id):
    selection = read_selection(token, activity_id)
    if selection is None:
        return None
    with closing(connect()) as db:
        db.execute("BEGIN")
        imported = db.execute("SELECT receipt FROM imports").fetchone()
        if imported is None or json.loads(imported["receipt"])["imported_at_utc"] != selection["revision"]:
            return None
        row = db.execute("SELECT card FROM activities WHERE activity_id = ? AND status = 'active'",
                         (activity_id,)).fetchone()
    if row is None:
        return None
    matches = selection.get("matches", {}).get(activity_id, [])
    selected = json.loads(row["card"])
    try:
        return generate_receipt(selection["question"], selected, matches)
    except (OSError, ValueError):
        passage = selected["passage"]
        return {
            "activity": selected,
            "answer": passage,
            "generation_model": None,
            "citation": {"id": activity_id, "url": f"/source/{activity_id}"},
            "evidence": {"passage": passage, "notes": []},
        }


def generate_receipt(question, selected, matches=()):
    activity_id = selected["id"]
    context = selected.get("receipt_context", {})
    signals = analyze(question)
    priorities = signals["intents"] | signals["required"] | signals["specific"]
    specificity = ("low_stimulation", "low_effort", "hands_on", "quiet")
    available = [key for key in matches if key in context]
    trait = next((key for key in available if key in priorities), None)
    if trait is None:
        trait = next((key for key in specificity if key in available), None)
    if trait is None and available:
        trait = available[0]
    notes = [{"trait": trait, "text": context[trait]}] if trait else []
    evidence = {"passage": selected["passage"], "notes": notes}
    if notes:
        instruction = (
            "Write one short reason why the selected activity fits the mood. "
            "Connect the user's need to the matching note. Use a specific detail from the note. "
            "Use only the activity evidence, and avoid prices, durations, and health promises. "
            "Write directly to the customer. The matching note is the example to follow: "
            + notes[0]["text"]
        )
        # Require the reason to mention a concrete detail from the selected note.
        anchors = words(notes[0]["text"]) - words(selected["title"]) - MOOD_FILLER - {
            "start", "choose", "gives", "short", "quick", "break", "task", "time",
            "after", "before", "take", "only", "activity", "option", "you", "your", "want",
        }
    else:
        instruction = (
            "Write exactly one short sentence describing what you can do from the activity passage. "
            "Use only the passage. Omit prices, duration, and unsupported benefits."
        )
        anchors = set()
    prompt = instruction + "\n" + json.dumps({
        "mood": question, "title": selected["title"], **evidence,
    }, ensure_ascii=False)
    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
        "additionalProperties": False,
    }
    for attempt in range(2):
        result = model_request("/api/generate", {
            "model": ANSWER_MODEL, "stream": False, "format": schema,
            "prompt": prompt + (
                "\nReturn only one evidence-based sentence in the answer field. "
                f"Use this evidence sentence as written if needed: {notes[0]['text']}" if attempt and notes
                else "\nReturn only one sentence in the answer field." if attempt else ""
            ),
            "options": {"temperature": 0, "num_predict": 80},
        })
        try:
            response = json.loads(result["response"])
            generated = response["answer"].strip()
            if (set(response) != {"answer"} or not 0 < len(generated) <= 280
                    or (anchors and not words(generated) & anchors) or "\n" in generated
                    or re.search(r"[.!?]\s", generated) or "$" in generated):
                continue
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        return {
            "activity": selected,
            "answer": generated,
            "generation_model": result.get("model", ANSWER_MODEL),
            "citation": {"id": activity_id, "url": f"/source/{activity_id}"},
            "evidence": evidence,
        }
    raise ValueError("Invalid receipt response from model.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["import", "serve"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--if-needed", action="store_true", help="Reuse a matching catalog import.")
    args = parser.parse_args()
    if args.command == "import":
        print(json.dumps(import_catalog_if_needed() if args.if_needed else import_catalog(), indent=2))
    else:
        import uvicorn

        uvicorn.run("api:api", host=args.host, port=args.port)
