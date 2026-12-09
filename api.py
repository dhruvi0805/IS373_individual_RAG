"""FastAPI transport for the existing Dopamenu app."""

import json
import logging
import math
import sqlite3
from contextlib import asynccontextmanager, closing
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from activity_dialogue import dialogue, save_feedback
from activity_ranking import recommend
from activity_retrieval import MAX_RECOMMENDATIONS, retrieve_candidates

from app import (
    ANSWER_MODEL, EMBED_MODEL, FRONTEND, MOOD_PRESETS, ROOT, SOURCE,
    connect, stored, vend_selection,
)

LOGGER = logging.getLogger("dopamenu.api")


def vector_health():
    with closing(connect(vector=True)) as db:
        version, dimensions = db.execute(
            "SELECT vec_version(), vec_length('[1,2,3]')"
        ).fetchone()
    if dimensions != 3:
        raise RuntimeError("sqlite-vec returned an unexpected vector length.")
    return version


@asynccontextmanager
async def lifespan(_app):
    await run_in_threadpool(vector_health)
    yield


api = FastAPI(title="Dopamenu", lifespan=lifespan)


def error(status, message):
    return JSONResponse({"error": message}, status_code=status)


@api.get("/health")
def health():
    try:
        return {"status": "ok", "sqlite_vec": vector_health(),
                "embedding_model": EMBED_MODEL, "generation_model": ANSWER_MODEL}
    except sqlite3.Error:
        LOGGER.exception("Health check failed")
        return error(503, "SQLite vector support is unavailable.")


@api.get("/")
def home():
    page = FRONTEND / "index.html"
    return FileResponse(page if page.is_file() else ROOT / "index.html")


@api.get("/demo")
def demo():
    return FileResponse(ROOT / "index.html")


@api.get("/retrieval-preview", include_in_schema=False)
def retrieval_preview():
    return FileResponse(ROOT / "retrieval-preview.html")


class ActivityMessage(BaseModel):
    message: str = Field(min_length=1, max_length=500, examples=["I need a little win today."])
    context: list[str] = Field(default_factory=list, max_length=3)

    def recent_context(self):
        return [text[-500:] for text in self.context]


class RetrievalRequest(ActivityMessage):
    limit: int = Field(default=MAX_RECOMMENDATIONS, ge=1, le=MAX_RECOMMENDATIONS)


class DialoguePreferences(BaseModel):
    moods: list[str] = Field(default_factory=list, max_length=8)
    available_time: int | None = Field(default=None, ge=0)
    budget: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_distance: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    min_time: int | None = Field(default=None, ge=0)
    min_budget: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    exclusive_budget: bool = False


class DialogueRequest(ActivityMessage):
    session_id: UUID
    preferences: DialoguePreferences = Field(default_factory=DialoguePreferences)


class FeedbackRequest(BaseModel):
    session_id: UUID
    activity_id: str = Field(pattern=r"^ACT-\d+$", max_length=32)
    browse_token: str = Field(min_length=1, max_length=4096)
    feedback: Literal["helpful", "not_for_me"]


@api.post("/dialogue")
def dialogue_result(request: DialogueRequest):
    message = request.message.strip()
    if not message:
        return error(400, "Enter a message.")
    try:
        return dialogue(message, str(request.session_id), request.preferences.model_dump(exclude_unset=True),
                        context=request.recent_context())
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        LOGGER.warning("Dialogue request failed: %s", exc)
        return error(503, "The machine couldn't find your picks. Try again.")


@api.post("/recommendation-feedback")
def feedback_result(request: FeedbackRequest):
    try:
        saved = save_feedback(request.browse_token, str(request.session_id), request.activity_id, request.feedback)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        LOGGER.warning("Feedback request failed: %s", exc)
        return error(503, "Couldn't save feedback. Try again.")
    if not saved:
        return error(409, "These picks have expired. Refresh your recommendations to leave feedback.")
    return {"saved": True}


@api.post("/retrieve", tags=["Vector retrieval"], operation_id="retrieve_activities")
def retrieve(request: RetrievalRequest):
    """Return matching active candidates ordered by cosine similarity."""
    message = request.message.strip()
    if not message:
        return error(400, "Enter a message.")
    try:
        return retrieve_candidates(message, request.limit, context=request.recent_context())
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        LOGGER.warning("Retrieval request failed: %s", exc)
        return error(503, "Activity retrieval is unavailable. Check Ollama and the activity index.")


@api.post("/recommend", tags=["Recommendation ranking"], operation_id="recommend_activities")
def recommendations(request: ActivityMessage):
    """Return up to twelve active activities ordered by cosine similarity within explicit limits."""
    message = request.message.strip()
    if not message:
        return error(400, "Enter a message.")
    try:
        return recommend(message, context=request.recent_context())
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        LOGGER.warning("Recommendation request failed: %s", exc)
        return error(503, "Activity recommendations are unavailable. Check Ollama and the activity index.")


@api.get("/favicon.png")
def favicon():
    return static_asset("favicon.png")


@api.get("/assets/{asset_path:path}")
def asset(asset_path: str):
    return static_asset(f"assets/{asset_path}")


def static_asset(relative_path):
    path = (FRONTEND / relative_path).resolve()
    if not path.is_relative_to(FRONTEND.resolve()) or not path.is_file():
        return error(404, "Asset not found.")
    return FileResponse(path)


@api.get("/source")
def source():
    return FileResponse(SOURCE, media_type="application/json")


@api.get("/source/{source_id}")
def source_record(source_id: str):
    with closing(connect()) as db:
        active = db.execute("SELECT card FROM activities WHERE activity_id = ? AND status = 'active'",
                            (source_id,)).fetchone()
        if active is not None:
            return json.loads(active["card"])
    for row in json.loads(SOURCE.read_bytes()):
        if row["id"] == source_id:
            return dict(row, status="archived" if row["kind"] == "activity" else "profile")
    return error(404, "Source not found.")


@api.get("/check")
def recorded_check():
    return FileResponse(ROOT / "evidence/actual-check.json", media_type="application/json")


@api.get("/import")
def import_record():
    try:
        return stored()[0]
    except (OSError, sqlite3.Error, ValueError):
        return error(503, "Import the catalog before using the app.")


@api.get("/stored")
def stored_records():
    try:
        receipt, rows = stored()
        return {"embedding_model": receipt["embedding_model"],
                "chunks": [dict(row, vector_dimensions=len(vector), vector_preview=vector[:5])
                           for row, vector in rows]}
    except (OSError, sqlite3.Error, ValueError):
        return error(503, "Import the catalog before using the app.")


@api.post("/ask")
@api.post("/browse")
@api.post("/vend")
async def post(request: Request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 8192:
            return error(400, "Check the question, minutes, budget, distance, or selected activity.")
        body.extend(chunk)
    return await run_in_threadpool(handle_post, request.url.path, body)


def vend_response(receipt):
    if receipt is None:
        return error(409, "This pick expired or is unavailable. Stock the machine again.")
    return JSONResponse(receipt)


def handle_post(path, raw_body):
    try:
        payload = json.loads(raw_body)
        token = payload.get("browse_token")
        activity_id = payload.get("activity_id")
        if path == "/vend" and token is not None:
            if not isinstance(token, str) or not isinstance(activity_id, str):
                raise ValueError
            try:
                return vend_response(vend_selection(token, activity_id))
            except (OSError, sqlite3.Error, ValueError) as exc:
                LOGGER.warning("Vend request failed: %s", exc)
                return error(503, "The catalog or model service is unavailable.")
        question = payload.get("question", "").strip()
        mood = None
        if path == "/browse" and ("mood_note" in payload or "mood_presets" in payload):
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
        rank_by_cosine = path == "/browse" and mood is not None and payload.get("rank_by_cosine") is True
        minutes = None if rank_by_cosine and payload["minutes"] is None else int(payload["minutes"])
        budget = None if rank_by_cosine and payload["budget"] is None else float(payload["budget"])
        min_minutes = int(payload.get("min_minutes", 0)) if rank_by_cosine else 0
        min_budget = float(payload.get("min_budget", 0)) if rank_by_cosine else 0
        budget_exclusive = rank_by_cosine and payload.get("budget_exclusive") is True
        if min_minutes < 0 or (minutes is not None and min_minutes > minutes):
            raise ValueError
        if not math.isfinite(min_budget) or min_budget < 0 or (budget is not None and min_budget > budget):
            raise ValueError
        distance = payload.get("max_distance_miles")
        if distance is not None:
            distance = float(distance)
            if not math.isfinite(distance) or distance < 0:
                raise ValueError
        if path == "/vend" and not isinstance(activity_id, str):
            raise ValueError
        if not question or (mood is None and len(question) > 500):
            raise ValueError
        if minutes is not None and minutes <= 0:
            raise ValueError
        if budget is not None and (not math.isfinite(budget) or budget < 0):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return error(400, "Check the question, minutes, budget, distance, or selected activity.")
    try:
        preferences = {"available_time": minutes, "budget": budget, "max_distance": distance,
                       "min_time": min_minutes, "min_budget": min_budget, "exclusive_budget": budget_exclusive}
        if mood is not None:
            preferences["moods"] = sorted(preset.title() for preset in mood[1])
        result = dialogue(question, None, preferences)
        if path == "/browse":
            return JSONResponse(result)
        if path == "/vend":
            return vend_response(vend_selection(result["browse_token"], activity_id))
        cards = result["retrieved"]
        response = " ".join(f"{card['title']} [{card['id']}] takes about {card['minutes']} minutes "
                            f"and costs ${card['cost']:g}." for card in cards)
        return JSONResponse({**result, "answer": response or result["empty_message"],
                             "citations": [card["id"] for card in cards],
                             "citation_check": "valid source IDs" if cards else "no citations"})
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        LOGGER.warning("Legacy request failed for %s: %s", path, exc)
        return error(503, "The catalog or model service is unavailable.")
