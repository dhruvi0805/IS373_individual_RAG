"""Run the Sprint 6 scenarios against the installed catalog and local Ollama."""

import json
from contextlib import ExitStack, closing
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

import activity_ranking as ranking
import activity_retrieval as retrieval
from activity_dialogue import dialogue, save_feedback
from app import connect, vend_selection

SCENARIOS = (
    ("little_win", "I need a little win today.", None, None, ("ACT-01", "ACT-32", "ACT-41")),
    ("low_energy", "I am exhausted, have $10 and 30 minutes, and want to make something on my own.",
     10, 30, ("ACT-01", "ACT-06", "ACT-37")),
    ("active_group", "I have high energy and 90 minutes. I want active games with friends.",
     None, 90, ("ACT-13", "ACT-31", "ACT-48")),
    ("free_reset", "I am overwhelmed and want something free and relaxing. I have 15 minutes.",
     0, 15, ("ACT-05", "ACT-09", "ACT-14", "ACT-21")),
    ("indoor_challenge", "I am restless and want a challenge indoors with 30 minutes.",
     None, 30, ("ACT-20", "ACT-22", "ACT-27")),
    ("no_match", "I want something free and only have 4 minutes.", 0, 4, ()),
)


def milliseconds(start):
    return round((perf_counter() - start) * 1000, 2)


def evaluate_case(case):
    name, message, budget, minutes, expected = case
    timings = {}
    captured = {}

    def timed(module, method, key, stack):
        original = getattr(module, method)

        def call(*args, **kwargs):
            start = perf_counter()
            result = original(*args, **kwargs)
            timings[key] = milliseconds(start)
            captured[key] = result
            return result

        stack.enter_context(patch.object(module, method, call))

    with ExitStack() as stack:
        timed(retrieval, "extract_needs", "extraction", stack)
        timed(retrieval, "embed", "embedding", stack)
        timed(ranking, "retrieve_candidates", "retrieval_pipeline", stack)
        timed(ranking, "rank_candidates", "ranking", stack)
        timed(ranking, "explain", "explanation", stack)
        start = perf_counter()
        response = ranking.recommend(message)
        timings["total"] = milliseconds(start)

    needs, picks = response["requirements"], response["recommendations"]
    eligible = [item for item in captured["retrieval_pipeline"]["candidates"]
                if ranking.meets_limits(item, needs)]
    nearest = [item["activity_id"] for item in eligible[:8]]
    pick_ids = [item["activity_id"] for item in picks]
    timings["vector_lookup_and_result_assembly"] = round(
        timings["retrieval_pipeline"] - timings["extraction"] - timings["embedding"], 2
    )
    if not picks:
        timings["explanation"] = None
    grounded = True
    for pick in picks:
        facts = ranking.explanation_facts(pick, needs)
        grounded &= (
            pick["explanation"] == " ".join(facts[key] for key in pick["explanation_facts"])
            and any(record["activity_id"] == pick["activity_id"] for record in eligible)
        )
    checks = {
        "limits_extracted": (needs["budget"], needs["available_time"]) == (budget, minutes),
        "limits_respected": all((budget is None or p["max_cost"] <= budget)
                                and (minutes is None or p["duration_max"] <= minutes) for p in picks),
        "explanations_grounded": grounded,
        "expected_shortlist": bool(set(expected).intersection(nearest)) if expected else not nearest,
        "expected_picks": bool(set(expected).intersection(pick_ids)) if expected else not pick_ids,
        "pick_count": len(picks) == min(2, len(eligible)),
    }
    if name == "indoor_challenge":
        checks["indoor_setting_respected"] = needs.get("environment") == "indoor" and all(
            p["environment"] in {"indoor", "either"} for p in picks
        )
    return {
        "scenario": name, "message": message, "expected_ids": expected, "requirements": needs,
        "eligible_candidates": nearest, "picks": [
            {"id": p["activity_id"], "similarity": p["similarity"], "rank": p["ranking_score"],
             "explanation": p["explanation"]} for p in picks
        ], "eligible_count": len(eligible), "explanation_mode": response["explanation_mode"],
        "timings_ms": timings, "checks": checks,
    }


def check_feedback():
    session, control_session = str(uuid4()), str(uuid4())
    message = "I need a little win today."
    try:
        follow_up = dialogue("I don't know what I want to do.", session, {})
        initial = dialogue(message, session, {})
        before = [card["id"] for card in initial["retrieved"]]
        token = initial["browse_token"]
        saved = save_feedback(token, session, before[0], "not_for_me")
        after = [card["id"] for card in dialogue(message, session, {})["retrieved"]]
        control = [card["id"] for card in dialogue(message, control_session, {})["retrieved"]]
        edit = dialogue(message, session, {"budget": 0, "available_time": 10})
        receipt = vend_selection(token, before[0])
        checks = {
            "useful_follow_up": bool(follow_up.get("follow_up")),
            "feedback_changes_order": saved and before != after and before[0] != after[0],
            "feedback_stays_in_session": before == control,
            "edited_constraints": bool(edit["retrieved"]) and all(
                card["cost"] == 0 and card["minutes"] <= 10 for card in edit["retrieved"]
            ),
            "signed_receipt": receipt is not None and receipt["citation"]["id"] == before[0],
        }
        return {"before": before, "after": after, "new_session": control,
                "edited_picks": [card["id"] for card in edit["retrieved"]], "checks": checks}
    finally:
        with closing(connect()) as db, db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'recommendation_feedback'").fetchone():
                db.execute("DELETE FROM recommendation_feedback WHERE session_id = ?", (session,))


if __name__ == "__main__":
    scenarios = [evaluate_case(case) for case in SCENARIOS]
    dialogue_check = check_feedback()
    print(json.dumps({"scenarios": scenarios, "dialogue": dialogue_check}, indent=2))
    raise SystemExit(0 if all(all(case["checks"].values()) for case in [*scenarios, dialogue_check]) else 1)
