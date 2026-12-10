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
def companion_response(empathy, candidates):
    """Return only one or two empathy sentences, never generated recommendations."""
    if not isinstance(empathy, str):
        raise ValueError("Ollama returned invalid companion text.")
    forbidden = [r"\bACT-\d+\b", r"(?m)^\s*(?:[-*•]|\d+[.)])\s+",
                 r"\b(?:here are|here's what i'd|these are my|my picks|i recommend|i suggest|"
                 r"you could|try this|let's explore them)\b"]
    forbidden.extend(re.escape(card["title"]) for card in candidates)
    text = " ".join(empathy.split())
    boundaries = [match.start() for pattern in forbidden
                  if (match := re.search(pattern, text, flags=re.IGNORECASE))]
    if boundaries:
        text = text[:min(boundaries)].strip(" :-\n")
    sentences = re.split(r"(?<=[.!?])\s+", text)
    safe_sentences = []
    for sentence in sentences:
        if "?" in sentence or len(safe_sentences) == 2:
            break
        safe_sentences.append(sentence)
    text = " ".join(safe_sentences).strip()
    if not text:
        raise ValueError("Ollama returned no usable empathy message.")
    return text if text[-1] in ".!" else text.rstrip(".?!") + "."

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
    generated = model_request("/api/chat", {
        "model": ANSWER_MODEL, "stream": False,
        "format": {"type": "object", "properties": {"empathy": {"type": "string"}},
                   "required": ["empathy"], "additionalProperties": False},
        "options": {"temperature": 0.7, "num_predict": 100},
        "messages": [
            {"role": "system", "content": (
                "You are Dopamenu, a warm, friendly companion. In the empathy field, write ONLY one or "
                "two short first-person sentences acknowledging the person's feelings in their latest "
                "message. Match their emotional energy and sound natural. Do not suggest or recommend "
                "anything, ask a question, introduce recommendations, or mention activities, names, "
                "IDs, descriptions, prices, durations, headings, lists, or the recommendation process. "
                "Stop immediately after the empathy. Return only the empathy field."
            )},
            {"role": "user", "content": json.dumps({"latest_message": message,
                "recent_context": list(context), "preferences": {**preferences, "moods": moods,
                "max_distance": max_distance, "min_time": min_time, "min_budget": min_budget}})},
        ],
    })
    response_text = companion_response(json.loads(generated["message"]["content"])["empathy"], cards)
    activity_ids = [card["id"] for card in cards[:2]]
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
