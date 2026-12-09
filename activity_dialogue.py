"""Use ranked recommendations to stock the existing vending machine."""

import re
from contextlib import closing

from activity_ranking import recommend
from app import connect, read_selection, sign_selection, stored

VAGUE_MESSAGES = {
    "hi", "hello", "hey", "help", "something", "anything", "i don't know",
    "i do not know", "i don't know what i want", "i don't know what i want to do", "not sure",
    "idk", "surprise me",
}

def previous_feedback(session_id):
    with closing(connect()) as db:
        table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'recommendation_feedback'"
        ).fetchone()
        if table is None:
            return {}
        return dict(db.execute(
            "SELECT activity_id, feedback FROM recommendation_feedback WHERE session_id = ?", (session_id,)
        ))


def dialogue(message, session_id, preferences):
    normalized = " ".join(message.casefold().replace("’", "'").split()).strip(".,!?")
    if normalized in VAGUE_MESSAGES and not preferences:
        return {"follow_up": "Are you looking for something relaxing, active, or creative?"}

    receipt, rows = stored()
    catalog = {card["id"]: card for card, _ in rows if card["kind"] == "activity"}
    preferences = dict(preferences)
    moods = preferences.pop("moods", [])
    max_distance = preferences.pop("max_distance", None)
    min_time = preferences.pop("min_time", None)
    min_budget = preferences.pop("min_budget", None)
    exclusive_budget = preferences.pop("exclusive_budget", False)
    if moods:
        preferences["mood"] = moods

    def matches_controls(candidate):
        card = catalog.get(candidate["activity_id"])
        if card is None:
            return False
        distance = card.get("distance_miles")
        budget = preferences.get("budget")
        return (
            (max_distance is None or (distance is not None and distance <= max_distance))
            and (min_time is None or candidate["duration_min"] >= min_time)
            and (min_budget is None or candidate["min_cost"] >= min_budget)
            and (not exclusive_budget or budget is None or candidate["max_cost"] < budget)
        )

    result = recommend(message, constraints=preferences, filter_candidates=matches_controls,
                       feedback=previous_feedback(session_id))
    needs = result["requirements"]
    cards = [
        dict(catalog[pick["activity_id"]], explanation=pick["explanation"], energy_level=pick["energy_level"])
        for pick in result["recommendations"]
    ]
    question = re.sub(r"\s+", " ", message).strip()
    token = sign_selection(question, receipt, cards, needs["available_time"], needs["budget"],
                           max_distance, session_id=session_id)
    return {
        "retrieved": cards,
        "browse_token": token,
        "empty_message": result["reason"],
        "requirements": needs,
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
