"""Prepare the highest-scoring active matches for display."""

import json

from activity_retrieval import MAX_RECOMMENDATIONS, retrieve_candidates
from app import ANSWER_MODEL, model_request

EMPTY_REASON = "No active activities fit your filters. Try adjusting your preferences."


def meets_limits(candidate, needs):
    budget, time = needs["budget"], needs["available_time"]
    environment = needs.get("environment")
    return (
        (budget is None or candidate["max_cost"] <= budget)
        and (time is None or candidate["duration_max"] <= time)
        and (environment is None or candidate["environment"] in (environment, "either"))
    )


def select_matches(candidates, needs, filter_candidates=None):
    eligible = [
        candidate for candidate in candidates
        if meets_limits(candidate, needs)
        and (filter_candidates is None or filter_candidates(candidate))
    ]
    eligible.sort(key=lambda item: (-item["similarity"], item["activity_id"]))
    return eligible[:MAX_RECOMMENDATIONS], len(eligible)


def generate_explanations(message, context, selected):
    if not selected:
        return {}, "none"
    facts = {
        item["activity_id"]: [item["description"], *(
            f"Its listed benefits include {benefit}." for benefit in item["benefits"]
        )]
        for item in selected[:3]
    }
    schema = {
        "type": "object",
        "properties": {key: {"type": "string", "enum": options} for key, options in facts.items()},
        "required": list(facts),
        "additionalProperties": False,
    }
    try:
        response = model_request("/api/chat", {
            "model": ANSWER_MODEL, "stream": False, "format": schema,
            "options": {"temperature": 0, "num_predict": 280},
            "messages": [
                {"role": "system", "content": (
                    "For each retrieved activity, write its recommendation reason by copying exactly "
                    "one supplied fact that best addresses the user's request. "
                    "Keep the given IDs and use no outside information."
                )},
                {"role": "user", "content": json.dumps({
                    "request": message, "recent_context": list(context),
                    "retrieved_activities": {
                        item["activity_id"]: {"name": item["name"], "allowed_facts": facts[item["activity_id"]]}
                        for item in selected[:3]
                    },
                })},
            ],
        })
        reasons = json.loads(response["message"]["content"])
        if not isinstance(reasons, dict) or reasons.keys() != facts.keys() or any(
            reason not in facts[key] for key, reason in reasons.items()
        ):
            raise ValueError("The generated explanation did not match the retrieved facts.")
        return reasons, "ollama"
    except (KeyError, OSError, TypeError, ValueError):
        return {}, "catalog_fallback"


def recommend(message, *, constraints=None, filter_candidates=None, context=()):
    result = retrieve_candidates(message, limit=None, context=context)
    needs = result["requirements"]
    needs.update(constraints or {})
    selected, count = select_matches(result["candidates"], needs, filter_candidates)
    reasons, mode = generate_explanations(message, context, selected)
    return {
        "requirements": needs,
        "eligible_count": count,
        "recommendations": [
            dict(item, explanation=reasons.get(item["activity_id"], item["description"]),
                 ranking_score=item["similarity"])
            for item in selected
        ],
        "reason": None if selected else EMPTY_REASON,
        "explanation_mode": mode,
    }
