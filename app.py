import argparse
import base64
import hmac
import hashlib
import json
import math
import mimetypes
import os
import re
import random
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from mood_search import analyze, eligible_for_mood, preference_notices, profile

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend/dist"
SOURCE = ROOT / "corpus/catalog.json"
DATABASE = Path(os.getenv("DOPAMENU_DB", str(ROOT / "data/catalog.sqlite")))
OLLAMA = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
EMBED_MODEL = os.getenv("EMBED_MODEL", "all-minilm")
MIN_SIMILARITY = 0.20
ANSWER_MODEL = os.getenv("ANSWER_MODEL", "qwen2.5:0.5b")
BROWSE_KEY = os.urandom(32)
BROWSE_TTL = 900
MOOD_PRESETS = {"creative", "playful", "relaxed", "active", "focused", "social", "adventurous", "curious"}
MOOD_FILLER = {"after", "feel", "feeling", "get", "just", "like", "need", "really", "something",
               "today", "very", "want", "would", "newark", "njit", "weekend", "find", "show", "recommend",
               "not", "no", "never", "don", "doesn", "t"}


def model_request(path, payload):
    request = Request(OLLAMA + path, json.dumps(payload).encode(),
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=180) as response:
        return json.load(response)


def embed(texts, model):
    return model_request("/api/embed", {"model": model, "input": texts})["embeddings"]


def connect():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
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
        db.execute("DELETE FROM chunks")
        db.execute("DELETE FROM imports")
        db.executemany("INSERT INTO chunks VALUES (?, ?, ?)",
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
        rows = [(json.loads(row["chunk"]), json.loads(row["vector"]))
                for row in db.execute("SELECT chunk, vector FROM chunks ORDER BY id")]
    return receipt, rows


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


def retrieve(question, minutes, budget, limit=3, max_distance=None, snapshot=None, mood=None, rank_by_cosine=False,
             *, min_minutes=0, min_budget=0, budget_exclusive=False):
    receipt, rows = stored() if snapshot is None else snapshot
    eligible = [(row, vector) for row, vector in rows
                if row["kind"] == "activity"
                and row["minutes"] >= min_minutes
                and row["cost"] >= min_budget
                and (minutes is None or row["minutes"] <= minutes)
                and (budget is None or (row["cost"] < budget if budget_exclusive else row["cost"] <= budget))
                and (max_distance is None or (row.get("distance_miles") is not None
                                              and row["distance_miles"] <= max_distance))]
    signals = analyze(mood[0]) if mood is not None else None
    if signals is not None:
        eligible = [(row, vector) for row, vector in eligible if eligible_for_mood(row, signals)]
    query_words = words(question)
    keyword = sorted(
        ((len(query_words & words(f'{row["title"]} {row["passage"]}')), row["id"])
         for row, _ in eligible),
        key=lambda item: (-item[0], item[1]),
    )
    keyword_leaders = top_ids(keyword) if keyword and keyword[0][0] else []
    passages = []
    vector_leaders = []
    best_eligible_similarity = None
    if eligible:
        vector = embed([question], receipt["embedding_model"])[0]
        if len(vector) != receipt["dimensions"]:
            raise ValueError("Query embedding dimensions differ from the stored catalog.")
        ranked = sorted(((cosine(vector, candidate), row) for row, candidate in eligible),
                        key=lambda item: (-item[0], item[1]["id"]))
        best_eligible_similarity = round(ranked[0][0], 6)
        accepted = ranked if rank_by_cosine else [(score, row) for score, row in ranked if score >= MIN_SIMILARITY]
        vector_leaders = top_ids([(score, row["id"]) for score, row in accepted])
        if mood is None:
            passages = [dict(row, cosine_similarity=round(score, 6)) for score, row in accepted[:limit]]
        else:
            _, presets = mood
            terms = words(signals["text"]) - MOOD_FILLER
            matches = []
            for similarity, row in ranked:
                tags = {tag.casefold() for tag in row.get("moods", [])}
                traits = profile(row)
                content = words(" ".join([row["title"], row["passage"], row.get("venue_name", "")])) | traits
                keywords = terms & content
                matching_presets = presets & tags
                inferred = signals["inferred"] & traits
                explicit = (signals["intents"] | signals["specific"] | signals["required"]) & traits
                supported = bool(keywords or matching_presets or inferred or explicit)
                if not rank_by_cosine and "discover" not in signals["cues"] and not supported and similarity < 0.30:
                    continue
                keyword_bonus = 0.12 * min(len(keywords), 3) / 3
                preset_bonus = 0.08 * len(matching_presets) / max(len(presets), 1)
                mapped_bonus = min(0.12, 0.035 * len(inferred)) + min(0.14, 0.07 * len(explicit))
                matches.append(dict(
                    row, cosine_similarity=round(similarity, 6),
                    match_score=round(similarity if rank_by_cosine else similarity + keyword_bonus + preset_bonus + mapped_bonus, 6),
                    matched_keywords=sorted(keywords), matched_presets=sorted(matching_presets),
                    matched_signals=sorted((inferred | explicit) - matching_presets - keywords),
                ))
            if not rank_by_cosine:
                matches.sort(key=lambda row: (-row["match_score"], -row["cosine_similarity"], row["id"]))
            if not rank_by_cosine and "discover" in signals["cues"]:
                first, rest, seen = [], [], set()
                for row in matches:
                    primary = next(iter(row.get("moods", [])), None)
                    (rest if primary in seen else first).append(row)
                    seen.add(primary)
                matches = first + rest
            passages = matches[:limit]

    return {
        "question": question, "max_minutes": minutes, "max_budget_usd": budget,
        **({"preference_notices": preference_notices(signals, minutes, budget, max_distance),
            "empty_message": ("No " + ", ".join(sorted(signals["intents"])).replace("_", " ")
                              + " options fit your preferences.") if signals["intents"] and not passages else None}
           if signals is not None else {}),
        "retrieved": passages,
        "minimum_cosine_similarity": MIN_SIMILARITY,
        "best_eligible_cosine_similarity": best_eligible_similarity,
        "vector_top_ids": vector_leaders,
        "keyword_top_ids": keyword_leaders,
        "keyword_top_result": keyword_leaders[0] if len(keyword_leaders) == 1 else None,
    }

def answer(question, minutes, budget):
    trace = retrieve(question, minutes, budget)
    passages = trace["retrieved"]
    if not passages:
        return {
            **trace, "generation_model": None,
            "answer": "The catalog has no supported match within your time and budget.",
            "citations": [], "citation_check": "no citations",
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        }

    prompt = (
        "You are Dopamenu. Answer the question in one or two short sentences. "
        "Use only the activity records below. Cite the activity ID in square brackets and "
        "give its exact minutes and cost. If none fits the requested activity, say so. "
        "Do not invent activities. Put the bracketed ID immediately after the activity name. "
        "Example format: Try the activity [ACT-ID]. It takes N minutes and costs $N.\n\n"
        f"Question: {question}\nMaximum minutes: {minutes}\nMaximum budget: {budget} USD\n"
        f"Activity records: {json.dumps(passages)}"
    )
    options = {"temperature": 0, "num_predict": 100}
    request = {"model": ANSWER_MODEL, "prompt": prompt, "stream": False, "options": options}
    response = model_request("/api/generate", request)
    generated = response["response"].strip()
    citations = re.findall(r"\[(ACT-\d+)\]", generated)
    supported_ids = {row["id"] for row in passages}
    if not citations or not set(citations) <= supported_ids:
        examples = ", ".join(f'{row["title"]} [{row["id"]}]' for row in passages)
        correction = (
            "\nGive one short answer. If the records support the requested activity, copy its "
            "name and bracketed ID exactly from these labels, then state its time and cost: "
            f"{examples}. If none fits, say so."
        )
        retry = model_request("/api/generate", {**request, "prompt": prompt + correction})
        revised = retry["response"].strip()
        revised_citations = re.findall(r"\[(ACT-\d+)\]", revised)
        if revised_citations and set(revised_citations) <= supported_ids:
            response, generated, citations = retry, revised, revised_citations
    return {
        **trace,
        "generation_model": response.get("model", ANSWER_MODEL),
        "answer": generated,
        "citations": citations,
        "citation_check": (
            "valid source IDs" if citations and set(citations) <= supported_ids
            else "invalid source IDs" if citations else "no citations"
        ),
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def surprise_picks(cards, limit=12):
    def categories(card):
        minutes, cost = card["minutes"], card["cost"]
        duration = 0 if minutes <= 15 else 1 if minutes <= 30 else 2 if minutes < 60 else 3
        price = 0 if cost == 0 else 1 if cost < 15 else 2 if cost <= 30 else 3 if cost < 45 else 4
        return (next(iter(card.get("moods", [])), ""), duration, price)

    pool = [(card, categories(card)) for card in cards]
    random.shuffle(pool)
    counts = [{}, {}, {}]
    picks = []
    while pool and len(picks) < limit:
        index = min(range(len(pool)), key=lambda index: sum(
            count.get(value, 0) for count, value in zip(counts, pool[index][1])
        ))
        card, category = pool.pop(index)
        picks.append(card)
        for count, value in zip(counts, category):
            count[value] = count.get(value, 0) + 1
    return picks


def browse(question, minutes, budget, max_distance, mood=None, rank_by_cosine=False,
           *, min_minutes=0, min_budget=0, budget_exclusive=False, surprise=False):
    snapshot = stored()
    open_preferences = (not mood or not any(mood)) and minutes is None and budget is None and max_distance is None
    if surprise and open_preferences and not min_minutes and not min_budget:
        trace = {"retrieved": surprise_picks(card for card, _ in snapshot[1] if card["kind"] == "activity")}
    else:
        trace = retrieve(question, minutes, budget, limit=36 if surprise else 12,
                         max_distance=max_distance, snapshot=snapshot, mood=mood, rank_by_cosine=rank_by_cosine,
                         min_minutes=min_minutes, min_budget=min_budget, budget_exclusive=budget_exclusive)
        if surprise:
            trace["retrieved"] = surprise_picks(trace["retrieved"])
    selection = {
        "question": question, "minutes": minutes, "budget": budget,
        "max_distance": max_distance,
        "revision": snapshot[0]["imported_at_utc"],
        "ids": [card["id"] for card in trace["retrieved"]],
        "matches": {
            card["id"]: list(dict.fromkeys(
                key for key in card.get("matched_keywords", []) + card.get("matched_signals", [])
                + card.get("matched_presets", []) if key in card["receipt_context"]
            ))
            for card in trace["retrieved"] if card.get("receipt_context")
        },
        "expires": time.time() + BROWSE_TTL,
    }
    payload = base64.urlsafe_b64encode(json.dumps(selection).encode())
    signature = hmac.digest(BROWSE_KEY, payload, "sha256").hex()
    return {**trace, "browse_token": payload.decode() + "." + signature}


def vend_selection(token, activity_id):
    payload, separator, signature = token.partition(".")
    expected = hmac.digest(BROWSE_KEY, payload.encode(), "sha256").hex()
    if not separator or not hmac.compare_digest(signature.encode(), expected.encode()):
        return None
    selection = json.loads(base64.urlsafe_b64decode(payload))
    if selection["expires"] <= time.time() or activity_id not in selection["ids"]:
        return None
    with closing(connect()) as db:
        db.execute("BEGIN")
        imported = db.execute("SELECT receipt FROM imports").fetchone()
        if imported is None or json.loads(imported["receipt"])["imported_at_utc"] != selection["revision"]:
            return None
        row = db.execute("SELECT chunk FROM chunks WHERE id = ?", (activity_id,)).fetchone()
    if row is None:
        return None
    matches = selection.get("matches", {}).get(activity_id, [])
    return generate_receipt(selection["question"], json.loads(row["chunk"]), matches)


def vend(question, minutes, budget, activity_id):
    trace = retrieve(question, minutes, budget, limit=12)
    selected = next((card for card in trace["retrieved"] if card["id"] == activity_id), None)
    return generate_receipt(question, selected) if selected is not None else None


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


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, payload):
        self.send_body(status, json.dumps(payload, indent=2).encode(), "application/json")

    def do_GET(self):
        try:
            path = urlsplit(self.path).path
            if path in ("/", "/demo"):
                page = FRONTEND / "index.html"
                if path == "/demo" or not page.is_file():
                    page = ROOT / "index.html"
                self.send_body(200, page.read_bytes(), "text/html; charset=utf-8")
            elif path.startswith("/assets/") or path == "/favicon.png":
                asset = (FRONTEND / unquote(path).lstrip("/")).resolve()
                if asset.is_relative_to(FRONTEND.resolve()) and asset.is_file():
                    content_type = mimetypes.guess_type(asset)[0] or "application/octet-stream"
                    self.send_body(200, asset.read_bytes(), content_type)
                else:
                    self.send_json(404, {"error": "Asset not found."})
            elif path.startswith("/source/"):
                source_id = path.removeprefix("/source/")
                records = json.loads(SOURCE.read_bytes())
                record = next((row for row in records if row["id"] == source_id), None)
                if record is None:
                    self.send_json(404, {"error": "Source not found."})
                else:
                    self.send_json(200, record)
            elif self.path == "/source":
                self.send_body(200, SOURCE.read_bytes(), "application/json")
            elif self.path == "/import":
                self.send_json(200, stored()[0])
            elif self.path == "/check":
                self.send_body(200, (ROOT / "evidence/actual-check.json").read_bytes(),
                               "application/json")
            elif self.path == "/stored":
                receipt, rows = stored()
                self.send_json(200, {"embedding_model": receipt["embedding_model"],
                                     "chunks": [dict(row, vector_dimensions=len(vector),
                                                     vector_preview=vector[:5])
                                                for row, vector in rows]})
            else:
                self.send_json(404, {"error": "Page not found."})
        except (OSError, sqlite3.Error, ValueError):
            self.send_json(503, {"error": "Import the catalog before using the app."})

    def do_POST(self):
        if self.path not in ("/ask", "/browse", "/vend"):
            self.send_json(404, {"error": "Page not found."})
            return
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 8192:
                raise ValueError
            payload = json.loads(self.rfile.read(length))
            token = payload.get("browse_token")
            activity_id = payload.get("activity_id")
            if self.path == "/vend" and token is not None:
                if not isinstance(token, str) or not isinstance(activity_id, str):
                    raise ValueError
                self.send_signed_vend(token, activity_id)
                return
            question = payload.get("question", "").strip()
            mood = None
            if self.path == "/browse" and ("mood_note" in payload or "mood_presets" in payload):
                note = payload.get("mood_note", "").strip()
                presets = payload.get("mood_presets", [])
                if len(note) > 500 or not isinstance(presets, list) or len(presets) > len(MOOD_PRESETS):
                    raise ValueError
                presets = {preset.strip().casefold() for preset in presets}
                if not presets <= MOOD_PRESETS:
                    raise ValueError
                mood = (note, presets)
                question = ". ".join(filter(None, [note, ", ".join(sorted(presets))]))
                question = question or "Suggest an activity for a short break."
            rank_by_cosine = self.path == "/browse" and mood is not None and payload.get("rank_by_cosine") is True
            minutes = None if rank_by_cosine and payload["minutes"] is None else int(payload["minutes"])
            budget = None if rank_by_cosine and payload["budget"] is None else float(payload["budget"])
            min_minutes = int(payload.get("min_minutes", 0)) if rank_by_cosine else 0
            min_budget = float(payload.get("min_budget", 0)) if rank_by_cosine else 0
            budget_exclusive = rank_by_cosine and payload.get("budget_exclusive") is True
            surprise = rank_by_cosine and payload.get("surprise") is True
            if min_minutes < 0 or (minutes is not None and min_minutes > minutes):
                raise ValueError
            if not math.isfinite(min_budget) or min_budget < 0 or (budget is not None and min_budget > budget):
                raise ValueError
            distance = payload.get("max_distance_miles")
            if distance is not None:
                distance = float(distance)
                if not math.isfinite(distance) or distance < 0:
                    raise ValueError
            if self.path == "/vend" and not isinstance(activity_id, str):
                raise ValueError
            if not question or (mood is None and len(question) > 500):
                raise ValueError
            if minutes is not None and minutes <= 0:
                raise ValueError
            if budget is not None and (not math.isfinite(budget) or budget < 0):
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            self.send_json(400, {"error": "Check the question, minutes, budget, distance, or selected activity."})
            return
        try:
            if self.path == "/browse":
                self.send_json(200, browse(question, minutes, budget, distance, mood, rank_by_cosine,
                                           min_minutes=min_minutes, min_budget=min_budget,
                                           budget_exclusive=budget_exclusive, surprise=surprise))
            elif self.path == "/vend":
                self.send_vend(vend(question, minutes, budget, activity_id))
            else:
                self.send_json(200, answer(question, minutes, budget))
        except (OSError, sqlite3.Error, ValueError):
            self.send_json(503, {"error": "The catalog or model service is unavailable."})


    def send_vend(self, receipt):
        if receipt is None:
            self.send_json(409, {"error": "This pick expired or is unavailable. Stock the machine again."})
        else:
            self.send_json(200, receipt)

    def send_signed_vend(self, token, activity_id):
        try:
            self.send_vend(vend_selection(token, activity_id))
        except (OSError, sqlite3.Error, ValueError):
            self.send_json(503, {"error": "The catalog or model service is unavailable."})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["import", "serve"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.command == "import":
        print(json.dumps(import_catalog(), indent=2))
    else:
        ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
