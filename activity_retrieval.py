"""Extract needs from a message and retrieve prototype activity candidates."""

import json
import math
import re
from contextlib import closing
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app import ANSWER_MODEL, EMBED_MODEL, connect, embed, model_request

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
ENERGY_CUES = {
    "low": r"low[- ]energy|tired|exhausted|worn out|drained|little energy",
    "moderate": r"moderate[- ]energy|some energy",
    "high": r"high[- ]energy|lots of energy|energetic|full of energy",
}
SOCIAL_CUES = {
    "solo": r"alone|solo|by myself|on my own|without socializing",
    "partner": r"with a friend|with one friend|with my partner|two people",
    "group": r"with friends|with a group|with my friends|socialize",
    "either": r"alone or with (?:others|friends)|solo or social",
}


class Needs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mood: list[str] = Field(max_length=4)
    energy: Literal["low", "moderate", "high"] | None
    social_preference: Literal["solo", "partner", "group", "either"] | None
    desired_benefits: list[str] = Field(max_length=4)
    goals: list[str] = Field(max_length=4)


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


def extract_needs(message):
    response = model_request("/api/chat", {
        "model": ANSWER_MODEL,
        "stream": False,
        "format": Needs.model_json_schema(),
        "options": {"temperature": 0, "num_predict": 224},
        "messages": [
            {"role": "system", "content": (
                "Extract activity preferences from the last user message. "
                "Copy mood words from the message. Use null or [] when the user gives no information. "
                "Use short phrases for requested goals and benefits. "
                "Copy this JSON structure and extract only from the current user message."
            )},
            {"role": "user", "content": "I feel worn out. Give me a craft I can do by myself."},
            {"role": "assistant", "content": json.dumps({
                "mood": ["worn out"], "energy": "low", "social_preference": "solo",
                "desired_benefits": [], "goals": ["make a craft"],
            })},
            {"role": "user", "content": "I need a little win."},
            {"role": "assistant", "content": json.dumps({
                "mood": [], "energy": None, "social_preference": None,
                "desired_benefits": ["accomplishment"], "goals": [],
            })},
            {"role": "user", "content": message},
        ],
    })
    needs = Needs.model_validate_json(response["message"]["content"])
    needs.mood = [mood for mood in needs.mood if mood.strip()
                  and re.search(rf"(?<!\w){re.escape(mood.strip())}(?!\w)", message, re.I)]
    needs.energy = grounded_choice(needs.energy, ENERGY_CUES, message)
    needs.social_preference = grounded_choice(needs.social_preference, SOCIAL_CUES, message)
    return needs.model_dump()


def grounded_choice(choice, cues, message):
    if choice is None:
        return None
    for match in re.finditer(rf"\b(?:{cues[choice]})\b", message, re.I):
        prefix = message[max(0, match.start() - 24):match.start()]
        if not re.search(r"\b(?:not|never|no)\s+(?:\w+\s+)?$", prefix, re.I):
            return choice
    return None


def retrieve_candidates(message, limit=8):
    needs = extract_needs(message)
    needs["budget"], needs["available_time"] = explicit_limits(message)
    requested_setting = SETTING_REQUEST.search(message)
    settings_mentioned = set(re.findall(r"\b(?:indoors|outdoors)\b", message.casefold()))
    if requested_setting and len(settings_mentioned) == 1:
        setting = requested_setting[1].casefold()
        if not re.search(r"\b(?:not|avoid|never)\b", requested_setting[0], re.I):
            needs["environment"] = setting.removesuffix("s")
    context = [
        f"{key.replace('_', ' ')}: {', '.join(value) if isinstance(value, list) else value}"
        for key, value in needs.items()
        if key not in {"budget", "available_time"} and value
    ]
    query = ". ".join([message, *context])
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
        if limit is None:
            limit = max(1, db.execute("SELECT count(*) FROM activity_vectors").fetchone()[0])
        rows = db.execute("""
            WITH nearest AS (
                SELECT activity_id, distance
                FROM activity_vectors
                WHERE embedding MATCH ? AND k = ?
            )
            SELECT a.activity_id, a.name, a.description, a.category, a.benefits,
                   a.suitable_moods, a.suitable_goals, a.energy_level,
                   a.social_level, a.environment, a.min_cost, a.max_cost,
                   a.duration_min, a.duration_max, nearest.distance
            FROM nearest JOIN activities AS a USING (activity_id)
            ORDER BY nearest.distance, a.activity_id
        """, (json.dumps(vectors[0]), limit)).fetchall()
    candidates = []
    for row in rows:
        candidate = dict(row)
        for key in ("benefits", "suitable_moods", "suitable_goals"):
            candidate[key] = json.loads(candidate[key])
        candidate["similarity"] = round(max(-1.0, min(1.0, 1 - candidate.pop("distance"))), 6)
        candidates.append(candidate)
    return {"requirements": needs, "embedding_model": EMBED_MODEL,
            "dimensions": len(vectors[0]), "candidates": candidates}
