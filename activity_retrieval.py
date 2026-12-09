"""Extract needs from a message and retrieve prototype activity candidates."""

import json
import math
import re
from contextlib import closing
from app import EMBED_MODEL, connect, embed

BUDGET = re.compile(r"\$\s*(\d{1,6}(?:\.\d{1,2})?)\b|\b(\d{1,6}(?:\.\d{1,2})?)\s*(?:USD|dollars?)\b", re.I)
TIME = re.compile(
    r"\b(?:(\d{1,3}(?:\.\d{1,2})?)\s*(?:hours?|hrs?|h)\b"
    r"(?:\s+(?:and\s+)?(\d{1,3})\s*(?:minutes?|mins?|m)\b)?"
    r"|(\d{1,4})\s*(?:minutes?|mins?|m)\b)", re.I
)
FREE = re.compile(r"\b(?:free activities only|only free|something free|for free|free activit(?:y|ies)|no (?:spending|money to spend))\b", re.I)
SETTING_REQUEST = re.compile(
    r"\b(?:want|prefer|looking for|only|stay|keep)\b[^.!?]{0,100}?\b(indoors|outdoors)\b", re.I
)
MAX_RECOMMENDATIONS = 12
ALIASES = {"boba": "bubble tea", "akhihi": "Akihi", "akihi": "Akihi", "branch brooke": "Branch Brook"}
ALIAS_PATTERN = re.compile(r"\b(?:boba|akhihi|akihi|branch brooke)\b", re.I)


def normalize_query(text):
    text = ALIAS_PATTERN.sub(lambda match: ALIASES[match[0].casefold()], text.strip())
    if text.casefold().strip(".!?") == "akihi":
        return "Bubble Tea at Akihi"
    if text.casefold().strip(".!?") == "skating":
        return "roller skating"
    return text


def embedding_query(message, context):
    return "\n".join(dict.fromkeys(
        normalize_query(text) for text in (message, *context) if text.strip()
    ))


def explicit_limits(message):
    budgets = {float(dollars or usd) for dollars, usd in BUDGET.findall(message)}
    durations = {
        int(float(hours or 0) * 60) + int(minutes or minutes_only or 0)
        for hours, minutes, minutes_only in TIME.findall(message)
    }
    free = any(
        not re.search(r"\b(?:not|no|avoid)\s*$", message[:match.start()], re.I)
        for match in FREE.finditer(message)
    )
    if free:
        budgets.add(0.0)
    return (next(iter(budgets)) if len(budgets) == 1 else None,
            next(iter(durations)) if len(durations) == 1 else None)


def retrieve_candidates(message, limit=MAX_RECOMMENDATIONS, *, context=()):
    budget, minutes = explicit_limits(message)
    needs = {"budget": budget, "available_time": minutes}
    requested_setting = SETTING_REQUEST.search(message)
    settings_mentioned = set(re.findall(r"\b(?:indoors|outdoors)\b", message.casefold()))
    if requested_setting and len(settings_mentioned) == 1:
        setting = requested_setting[1].casefold()
        if not re.search(r"\b(?:not|avoid|never)\b", requested_setting[0], re.I):
            needs["environment"] = setting.removesuffix("s")
    query = embedding_query(message, context)
    with closing(connect(vector=True)) as db, db:
        db.execute("BEGIN")
        config = db.execute(
            "SELECT embedding_model, dimensions FROM activity_index_config WHERE id = 1"
        ).fetchone()
        if config is None or config["embedding_model"] != EMBED_MODEL:
            raise ValueError("The activity index needs to be imported with the configured model.")
        vectors = embed([query], EMBED_MODEL)
        if (len(vectors) != 1 or len(vectors[0]) != config["dimensions"]
                or not all(map(math.isfinite, vectors[0])) or not any(vectors[0])):
            raise ValueError("Ollama returned an invalid query vector.")
        search_count = db.execute("SELECT count(*) FROM activity_vectors").fetchone()[0]
        if not search_count:
            raise ValueError("The active vector index is empty.")
        rows = db.execute("""
            WITH nearest AS (
                SELECT activity_id, distance
                FROM activity_vectors
                WHERE embedding MATCH ? AND k = ?
            )
            SELECT a.activity_id, a.name, a.description, a.category, a.benefits,
                   a.suitable_moods, a.suitable_goals, a.energy_level,
                   a.social_level, a.environment, a.min_cost, a.max_cost,
                   a.duration_min, a.duration_max, a.card, nearest.distance
            FROM nearest JOIN activities AS a USING (activity_id)
            WHERE a.status = 'active'
            ORDER BY nearest.distance, a.activity_id
        """, (json.dumps(vectors[0]), search_count)).fetchall()
    candidates = []
    for row in rows if limit is None else rows[:limit]:
        candidate = dict(row)
        for key in ("benefits", "suitable_moods", "suitable_goals", "card"):
            candidate[key] = json.loads(candidate[key])
        candidate["similarity"] = max(-1.0, min(1.0, 1 - candidate.pop("distance")))
        candidates.append(candidate)
    return {"requirements": needs, "embedding_model": EMBED_MODEL,
            "dimensions": len(vectors[0]), "candidates": candidates}
