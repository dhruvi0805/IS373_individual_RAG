"""Turn ordinary mood phrases into signals used by catalog search."""

import json
import re
from pathlib import Path

RULES = json.loads((Path(__file__).parent / "corpus/mood-rules.json").read_text(encoding="utf-8"))
NEGATION = re.compile(r"\b(?:no|not|never|avoid|without|don't|do not|can't|cannot)\b(?:\s+[a-z']+){0,4}\s*$")
CLAUSES = re.compile(r"[,.!?;]|\b(?:but|instead|just|rather|however)\b")


def analyze(note):
    text = note.casefold().replace("’", "'").replace("-", " ")
    text = re.split(r"\b(?:but|and) now\b", text)[-1]
    for phrase in RULES["ignore_phrases"]:
        text = re.sub(r"\b" + re.escape(phrase) + r"\b", " ", text)
    inferred, excluded, required, intents, specific, cues = set(), set(), set(), set(), set(), set()
    positive_text = []
    for clause in CLAUSES.split(text):
        found = [
            (match.start(), match.end(), rule)
            for rule in RULES["rules"] for alias in rule["aliases"]
            for match in re.finditer(r"\b" + re.escape(alias) + r"\b", clause)
        ]
        end_of_last_match = 0
        mask = list(clause)
        for start, end, rule in sorted(found, key=lambda item: (item[0], -item[1])):
            if start < end_of_last_match:
                continue
            negation = NEGATION.search(clause[end_of_last_match:start])
            end_of_last_match = end
            signals = rule["signals"]
            mode = rule["mode"]
            if negation:
                excluded.update(signals)
                mask[start:end] = " " * (end - start)
            elif mode == "intent":
                intents.update(signals)
            elif mode == "required":
                required.update(signals)
            elif mode == "specific":
                specific.update(signals)
            else:
                inferred.update(signals)
                if mode != "boost":
                    cues.add(mode)
        positive_text.append("".join(mask))
    if "crowd" in excluded:
        inferred.add("small_group")
        if "social" in inferred:
            required.add("small_group")
    # A named food or drink type is more informative than a generic request.
    if intents & {"meal", "snack", "coffee", "tea", "cold_drink"}:
        intents -= {"food", "drink"}
    requested_minutes = re.search(r"\b(\d{1,3})\s*(?:minutes?|mins?)\b", text)
    if requested_minutes:
        cues.add("short_time")
    return {
        "inferred": inferred - excluded, "excluded": excluded, "required": required,
        "intents": intents, "specific": specific, "cues": cues,
        "text": " ".join(positive_text),
        "requested_minutes": int(requested_minutes[1]) if requested_minutes else None,
    }


def profile(activity):
    return {tag.casefold() for tag in activity.get("moods", [])} | set(activity.get("traits", []))


def eligible_for_mood(activity, signals):
    traits = set(activity.get("traits", []))
    return (
        not (traits & signals["excluded"])
        and signals["required"] <= traits
        and signals["intents"] <= traits
    )


def preference_notices(signals, minutes, budget, distance):
    notices = []
    cues = signals["cues"]
    if "free" in cues and (budget is None or budget > 0):
        notices.append("You mentioned spending nothing. Choose Free in preferences to apply that limit.")
    requested = signals["requested_minutes"]
    if "short_time" in cues and (minutes is None or minutes > (requested if requested is not None else 15)):
        hint = f"{requested} minutes" if requested is not None else "a shorter time"
        notices.append(f"Your note suggests {hint}. You can adjust the time limit in preferences.")
    if "distance" in cues and (distance is None or distance > 1):
        notices.append("You mentioned limited walking. You can narrow your distance from NJIT in preferences.")
    return notices
