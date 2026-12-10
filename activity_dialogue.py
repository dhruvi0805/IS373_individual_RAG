"""Use ranked recommendations to stock the existing vending machine."""

import json
import re
from contextlib import closing

from activity_ranking import recommend
from app import ANSWER_MODEL, connect, model_request, read_selection, sign_selection

VAGUE_MESSAGES = {
    "hi", "hello", "hey", "help", "something", "anything", "i don't know",
    "i do not know", "i don't know what i want", "i don't know what i want to do", "not sure",
    "idk", "surprise me",
}
INTRO_END = "Let's explore them:"


def introduction_only(response, candidates):
    """Keep Ollama's lead-in, never its duplicate activity list."""
    lead = response.strip()
    marker = re.search(r"let[’']s explore them\s*:", lead, flags=re.IGNORECASE)
    boundaries = [marker.start()] if marker else []
    boundaries.extend(match.start() for pattern in (r"\bACT-\d+\b", r"(?m)^\s*(?:[-*•]|\d+[.)])\s+")
                      if (match := re.search(pattern, lead, flags=re.IGNORECASE)))
    boundaries.extend(match.start() for card in candidates
                      if (match := re.search(re.escape(card["title"]), lead, flags=re.IGNORECASE)))
    if boundaries:
        lead = lead[:min(boundaries)].rstrip(" \n:-")
    return f"{lead} {INTRO_END}" if lead else INTRO_END

def dialogue(message, session_id, preferences, context=()):
    normalized = " ".join(message.casefold().replace("’", "'").split()).strip(".,!?")
    if normalized in VAGUE_MESSAGES and not preferences and not context and session_id is not None:
        return {"follow_up": "Are you looking for something relaxing, active, or creative?"}

    with closing(connect()) as db:
        imported = db.execute("SELECT receipt FROM imports").fetchone()
        if imported is None:
            raise ValueError("Catalog has no import record.")
        receipt = json.loads(imported["receipt"])
    preferences = dict(preferences)
    moods = preferences.pop("moods", [])
    wanted_moods = {mood.casefold() for mood in moods}
    max_distance = preferences.pop("max_distance", None)
    min_time = preferences.pop("min_time", None)
    min_budget = preferences.pop("min_budget", None)
    exclusive_budget = preferences.pop("exclusive_budget", False)
    if moods:
        context = [*context, "Preferred moods: " + ", ".join(moods)]

    def matches_controls(candidate):
        distance = candidate["card"].get("distance_miles")
        budget = preferences.get("budget")
        return (
            (not wanted_moods or any(mood.casefold() in wanted_moods for mood in candidate["suitable_moods"]))
            and (max_distance is None or (distance is not None and distance <= max_distance))
            and (min_time is None or candidate["duration_min"] >= min_time)
            and (min_budget is None or candidate["min_cost"] >= min_budget)
            and (not exclusive_budget or budget is None or candidate["max_cost"] < budget)
        )

    result = recommend(message, constraints=preferences, filter_candidates=matches_controls, context=context)
    needs = result["requirements"]
    cards = [
        dict(pick["card"], similarity=pick["similarity"], energy_level=pick["energy_level"],
             explanation=pick["explanation"])
        for pick in result["recommendations"]
    ]
    response_text = None
    activity_ids = []
    if cards:
        candidates = cards[:6]
        ids = [card["id"] for card in candidates]
        schema = {"type": "object", "properties": {
            "response": {"type": "string"},
            "activities": {"type": "array", "items": {"type": "string", "enum": ids},
                           "minItems": min(2, len(ids)), "maxItems": min(2, len(ids))},
            "reasons": {"type": "object", "properties": {key: {"type": "string"} for key in ids},
                        "additionalProperties": False},
        }, "required": ["response", "activities", "reasons"], "additionalProperties": False}
        generated = model_request("/api/chat", {
            "model": ANSWER_MODEL, "stream": False, "format": schema,
            "options": {"temperature": 0.7, "num_predict": 350},
            "messages": [
                {"role": "system", "content": (
                    "You are Dopamenu, a warm, friendly activity companion speaking directly to the person. "
                    "Write ONLY the conversational introduction in the response field, preserving your "
                    "natural, empathetic lead-in style. Start with one or two short first-person sentences "
                    "acknowledging how they feel and connecting with their latest message. Then introduce "
                    "the recommendations and end the response field with exactly 'Let's explore them:' "
                    "Stop immediately after that colon; no text, newline, or list may follow it. "
                    "Use no more than three sentences before the final transition. "
                    "Match their emotional energy; be gentle when they are struggling and upbeat when they "
                    "are excited. Sound like a supportive friend, not a therapist, customer-service bot, "
                    "or motivational speaker. Use I, we, or you; never say 'the user'. Do not claim personal "
                    "lived experience. The interface already displays the activities: NEVER mention an "
                    "activity name, price, duration, description, or ID in response; do not include a list "
                    "or explain retrieval, filtering, RAG, or how recommendations were selected. "
                    "Separately, choose up to two distinct activities ONLY from the supplied candidates, "
                    "considering energy, motivation, interests, dislikes, and constraints. Return JSON with "
                    "response (introduction ending at the required colon only), activities (selected IDs), and reasons "
                    "(one brief factual fit explanation per selected ID). Never invent activities or facts."
                )},
                {"role": "user", "content": json.dumps({"latest_message": message,
                    "recent_context": list(context), "preferences": {**preferences, "moods": moods,
                    "max_distance": max_distance, "min_time": min_time, "min_budget": min_budget},
                    "candidates": [{"id": c["id"], "title": c["title"], "description": c["passage"],
                                    "energy": c["energy_level"], "minutes": c["minutes"],
                                    "cost": c["cost"], "motivation": c.get("motivation_requirement"),
                                    "tags": c.get("tags", [])} for c in candidates]})},
            ],
        })
        output = json.loads(generated["message"]["content"])
        activity_ids = output["activities"]
        response_text = introduction_only(output["response"], candidates)
        reasons = output["reasons"]
        if (not response_text or not isinstance(activity_ids, list)
                or len(activity_ids) != min(2, len(ids)) or len(set(activity_ids)) != len(activity_ids)
                or any(key not in ids or not isinstance(reasons.get(key), str)
                       or not reasons[key].strip() for key in activity_ids)):
            raise ValueError("Ollama returned invalid companion recommendations.")
        for card in cards:
            if card["id"] in activity_ids:
                card["explanation"] = reasons[card["id"]].strip()
    question = re.sub(r"\s+", " ", message).strip()
    token = sign_selection(question, receipt, cards, needs["available_time"], needs["budget"],
                           max_distance, session_id=session_id)
    return {
        "retrieved": cards,
        "response": response_text,
        "activities": activity_ids,
        "browse_token": token,
        "empty_message": result["reason"],
        "requirements": {**needs, "moods": moods, "max_distance": max_distance},
        "explanation_mode": result["explanation_mode"],
    }


def save_feedback(token, session_id, activity_id, feedback):
    selection = read_selection(token, activity_id)
    if selection is None or selection.get("session_id") != session_id:
        return False
    with closing(connect()) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS recommendation_feedback (
                session_id TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                feedback TEXT NOT NULL CHECK (feedback IN ('helpful', 'not_for_me')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (session_id, activity_id)
            )
        """)
        db.execute("""
            INSERT INTO recommendation_feedback (session_id, activity_id, feedback)
            VALUES (?, ?, ?)
            ON CONFLICT (session_id, activity_id) DO UPDATE SET
                feedback = excluded.feedback, created_at = CURRENT_TIMESTAMP
        """, (session_id, activity_id, feedback))
    return True
