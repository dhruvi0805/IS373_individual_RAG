"""Apply hard limits and rank sqlite-vec activity candidates."""

import json

from activity_retrieval import retrieve_candidates
from app import ANSWER_MODEL, model_request, words

WEIGHTS = {
    "similarity": .40, "benefits": .20, "mood": .15, "energy": .10,
    "social": .10, "duration": .05,
}
ENERGY = {"low": 0, "moderate": 1, "high": 2}
FEEDBACK_ADJUSTMENT = {"helpful": .06, "not_for_me": -.12}
MOOD_ALIASES = {
    "exhausted": ("relaxed",), "tired": ("relaxed",), "worn out": ("relaxed",),
    "restless": ("active", "adventurous"), "overwhelmed": ("relaxed", "focused"),
}


def terms(phrases):
    return set().union(*(words(phrase) for phrase in phrases))


def overlap(requested, available):
    if not requested:
        return None
    return len(requested & available) / len(requested)


def meets_limits(candidate, needs):
    budget, time = needs["budget"], needs["available_time"]
    environment = needs.get("environment")
    return ((budget is None or candidate["max_cost"] <= budget)
            and (time is None or candidate["duration_max"] <= time)
            and (environment is None or candidate["environment"] in (environment, "either")))


def score(candidate, needs):
    desired = terms(needs["desired_benefits"] + needs["goals"])
    moods = {mood.casefold() for mood in needs["mood"]}
    moods = {tag for mood in moods for tag in MOOD_ALIASES.get(mood, (mood,))}
    energy, social, time = needs["energy"], needs["social_preference"], needs["available_time"]
    signals = {
        "similarity": (1 + candidate["similarity"]) / 2,
        "benefits": overlap(desired, terms(candidate["benefits"] + candidate["suitable_goals"])),
        "mood": overlap(moods, {mood.casefold() for mood in candidate["suitable_moods"]}),
        "energy": None if energy is None else 1 - abs(ENERGY[energy] - ENERGY[candidate["energy_level"]]) / 2,
        "social": None if social in (None, "either") else
                  float(candidate["social_level"] in (social, "either")),
        "duration": None if time is None else 1 - candidate["duration_max"] / (2 * time),
    }
    active = {name: value for name, value in signals.items() if value is not None}
    weighted = sum(WEIGHTS[name] * value for name, value in active.items())
    return weighted / sum(WEIGHTS[name] for name in active)


def rank_candidates(candidates, needs, shortlist=8, feedback=None):
    eligible = [candidate for candidate in candidates if meets_limits(candidate, needs)]
    feedback = feedback or {}
    ranked = [
        dict(candidate, ranking_score=score(candidate, needs) +
             FEEDBACK_ADJUSTMENT.get(feedback.get(candidate["activity_id"]), 0))
        for candidate in eligible[:shortlist]
    ]
    ranked.sort(key=lambda item: (-item["ranking_score"], -item["similarity"], item["activity_id"]))
    return ranked[:2], len(eligible)


def explanation_facts(candidate, needs):
    facts = {f"benefit_{i}": f"Its listed benefits include {benefit}."
             for i, benefit in enumerate(candidate["benefits"])}
    facts["energy"] = f"It requires {candidate['energy_level']} energy."
    setting = {"solo": "You can do it on your own.", "partner": "It is a two-person activity.",
               "group": "It is a group activity.", "either": "It can be done solo or with others."}
    facts["social"] = setting[candidate["social_level"]]
    if needs["budget"] is not None:
        facts["budget"] = ("The estimated cost is $0." if candidate["max_cost"] == 0 else
                           f"The estimated cost is within your ${needs['budget']:g} budget.")
    if needs["available_time"] is not None:
        facts["time"] = f"Its estimated duration fits within {needs['available_time']} minutes."
    return facts


def matching_benefits(candidate, needs):
    desired = terms(needs["desired_benefits"] + needs["goals"])
    matching = []
    for index, benefit in enumerate(candidate["benefits"]):
        benefit_terms = words(benefit)
        if benefit_terms and benefit_terms <= desired:
            matching.append(f"benefit_{index}")
    return matching


def explain(selected, needs):
    if not selected:
        return [], "none"
    options = {item["activity_id"]: explanation_facts(item, needs) for item in selected}
    properties = {
        activity_id: {
            "type": "array", "minItems": 1, "maxItems": 2, "uniqueItems": True,
            "items": {"type": "string", "enum": list(facts)},
        }
        for activity_id, facts in options.items()
    }
    schema = {"type": "object", "properties": properties, "required": list(properties),
              "additionalProperties": False}
    try:
        response = model_request("/api/chat", {
            "model": ANSWER_MODEL,
            "format": schema,
            "stream": False,
            "options": {"temperature": 0, "num_predict": 200},
            "messages": [
                {"role": "system", "content": (
                    "Choose one or two fact IDs for each selected activity to explain its match. "
                    "Prefer facts that directly address the user's requirements. "
                    "Use an object keyed by activity ID whose values are arrays of fact IDs."
                )},
                {"role": "user", "content": json.dumps({
                    "requirements": needs,
                    "selected_activities": selected,
                    "allowed_facts": options,
                })},
            ],
        })
        choices = json.loads(response["message"]["content"])
        if not isinstance(choices, dict) or choices.keys() != options.keys() or any(
            not isinstance(keys, list) or not 1 <= len(keys) <= 2
            or not all(isinstance(key, str) and key in options[activity_id] for key in keys)
            or len(set(keys)) != len(keys)
            for activity_id, keys in choices.items()
        ):
            raise ValueError("The model returned invalid explanation facts.")
        mode = "ollama"
    except (KeyError, OSError, TypeError, ValueError):
        choices = {activity_id: list(facts)[:1] for activity_id, facts in options.items()}
        mode = "catalog_fallback"
    recommendations = []
    for item in selected:
        activity_id = item["activity_id"]
        keys = choices[activity_id]
        matching = matching_benefits(item, needs)
        if matching and not any(key in matching for key in keys):
            keys = [matching[0], *keys[:1]]
        explanation = " ".join(options[activity_id][key] for key in keys)
        recommendations.append(dict(item, explanation=explanation, explanation_facts=keys))
    return recommendations, mode


def recommend(message, *, constraints=None, filter_candidates=None, feedback=None):
    retrieval = retrieve_candidates(message, limit=None)
    needs = retrieval["requirements"]
    if constraints:
        needs.update(constraints)
    candidates = retrieval["candidates"]
    if filter_candidates is not None:
        candidates = [candidate for candidate in candidates if filter_candidates(candidate)]
    selected, eligible_count = rank_candidates(candidates, needs, feedback=feedback)
    recommendations, mode = explain(selected, needs)
    reason = {
        0: "No eligible activities were found in the activity index.",
        1: "Only one eligible activity was found in the activity index.",
    }.get(len(recommendations))
    return {
        "requirements": needs,
        "eligible_count": eligible_count,
        "recommendations": recommendations,
        "reason": reason,
        "explanation_mode": mode,
    }
