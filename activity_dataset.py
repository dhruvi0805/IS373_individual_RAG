"""Build the structured activity dataset and its sqlite-vec index."""

import argparse
import json
import math
import re
from contextlib import closing
from pathlib import Path

from sqlite_vec import serialize_float32

from app import EMBED_MODEL, ROOT, SOURCE, connect, embed

SEED = ROOT / "corpus/activity-seed.json"
INDEX_REVISION = 2
FIELDS = (
    "activity_id", "name", "description", "category", "benefits", "suitable_moods",
    "suitable_goals", "energy_level", "social_level", "min_cost", "max_cost",
    "duration_min", "duration_max", "environment", "embedding_text", "card", "status",
)
EMBEDDING_TEXT_FIELD = FIELDS.index("embedding_text")


def tags(values):
    if not isinstance(values, list) or not values or any(
        not isinstance(value, str) or not value.strip() for value in values
    ):
        raise ValueError("Activity tags must be a nonempty list of strings.")
    return ", ".join(values)


def load_seed(path):
    catalog = {item["id"]: item for item in json.loads(SOURCE.read_bytes())
               if item["kind"] == "activity"}
    activities = {}
    for profile in json.loads(path.read_bytes()):
        activity_id = profile["activity_id"]
        if not re.fullmatch(r"ACT-\d+", activity_id) or activity_id in activities or activity_id in catalog:
            raise ValueError(f"Invalid or conflicting active activity ID: {activity_id}")
        source_id = profile.get("source_activity_id")
        if source_id:
            item = dict(catalog[source_id], source_activity_id=source_id)
        else:
            item = {
                "kind": "activity", "title": profile["title"], "passage": profile["description"],
                "cost": profile["cost"], "minutes": profile["minutes"], "moods": profile["moods"],
                "venue_name": profile["location"], "duration_is_estimated": True,
                "tags": profile["tags"], "traits": profile["tags"],
            }
        name, description, category = item["title"], item["passage"], profile["category"]
        energy, social, environment = (profile[field] for field in
                                       ("energy_level", "social_level", "environment"))
        cost, duration = item["cost"], item["minutes"]
        if (not all(isinstance(value, str) and value.strip() for value in (name, description, category))
                or energy not in {"low", "moderate", "high"}
                or social not in {"solo", "partner", "group", "either"}
                or environment not in {"indoor", "outdoor", "either"}
                or type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0
                or type(duration) is not int or duration <= 0):
            raise ValueError(f"Invalid activity metadata: {activity_id}")
        benefits, moods, goals = (profile["benefits"], item["moods"], profile["suitable_goals"])
        labels = item.get("tags", item.get("traits", []))
        motivation = profile.get("motivation_requirement")
        card = dict(item, id=activity_id, status="active", energy_level=energy,
                    motivation_requirement=motivation, tags=labels, environment=environment,
                    location=item.get("venue_name"), benefits=benefits)
        cues = tags(profile.get("tags", benefits))
        text = f"{name}. {description} {cues}."
        activities[activity_id] = (
            activity_id, name, description, category, json.dumps(benefits), json.dumps(moods),
            json.dumps(goals), energy, social, cost, cost, duration, duration, environment, text,
            json.dumps(card, sort_keys=True), "active",
        )
    if len(activities) != 37:
        raise ValueError("The active pool must have exactly 37 activities.")
    return activities


def prepare_tables(db, dimensions, active_ids):
    db.execute("""
        CREATE TABLE IF NOT EXISTS activities (
            activity_id TEXT PRIMARY KEY NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            benefits TEXT NOT NULL,
            suitable_moods TEXT NOT NULL,
            suitable_goals TEXT NOT NULL,
            energy_level TEXT NOT NULL,
            social_level TEXT NOT NULL,
            min_cost REAL NOT NULL CHECK (min_cost >= 0),
            max_cost REAL NOT NULL CHECK (max_cost >= min_cost),
            duration_min INTEGER NOT NULL CHECK (duration_min > 0),
            duration_max INTEGER NOT NULL CHECK (duration_max >= duration_min),
            environment TEXT NOT NULL,
            embedding_text TEXT NOT NULL
        )
    """)
    columns = {row["name"] for row in db.execute("PRAGMA table_info(activities)")}
    if "card" not in columns:
        db.execute("ALTER TABLE activities ADD COLUMN card TEXT")
    if "status" not in columns:
        db.execute("ALTER TABLE activities ADD COLUMN status TEXT NOT NULL DEFAULT 'archived'")
    chunk_columns = {row["name"] for row in db.execute("PRAGMA table_info(chunks)")}
    if "status" not in chunk_columns:
        db.execute("ALTER TABLE chunks ADD COLUMN status TEXT NOT NULL DEFAULT 'archived'")
    db.execute("UPDATE chunks SET status = 'profile' WHERE json_extract(chunk, '$.kind') = 'profile' AND status <> 'profile'")
    db.execute("""
        CREATE TABLE IF NOT EXISTS activity_index_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            embedding_model TEXT NOT NULL,
            dimensions INTEGER NOT NULL CHECK (dimensions > 0)
        )
    """)
    config_columns = {row["name"] for row in db.execute("PRAGMA table_info(activity_index_config)")}
    if "index_revision" not in config_columns:
        db.execute("ALTER TABLE activity_index_config ADD COLUMN index_revision INTEGER NOT NULL DEFAULT 0")
    config = db.execute(
        "SELECT embedding_model, dimensions, index_revision FROM activity_index_config WHERE id = 1"
    ).fetchone()
    index_exists = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'activity_vectors'").fetchone()
    indexed_ids = {row[0] for row in db.execute("SELECT activity_id FROM activity_vectors")} if index_exists else set()
    if index_exists and (config is None or tuple(config) != (EMBED_MODEL, dimensions, INDEX_REVISION)
                         or indexed_ids != active_ids):
        db.execute("DROP TABLE IF EXISTS activity_vectors")
    db.execute(f"""
        CREATE VIRTUAL TABLE IF NOT EXISTS activity_vectors USING vec0(
            activity_id TEXT PRIMARY KEY, embedding FLOAT[{dimensions}] distance_metric=cosine
        )
    """)
    db.execute("INSERT OR REPLACE INTO activity_index_config VALUES (1, ?, ?, ?)",
               (EMBED_MODEL, dimensions, INDEX_REVISION))


def import_activities(path=SEED):
    activities = load_seed(path)
    with closing(connect(vector=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT receipt FROM imports").fetchone()
        receipt = json.loads(row[0]) if row is not None else {}
        dimensions = receipt.get("dimensions")
        if receipt.get("embedding_model") != EMBED_MODEL or type(dimensions) is not int or dimensions < 1:
            raise ValueError("Import the existing catalog with the configured embedding model first.")
        prepare_tables(db, dimensions, activities.keys())
        existing = {row["activity_id"]: tuple(row) for row in db.execute(
            f"SELECT {', '.join(FIELDS)} FROM activities"
        )}
        vector_ids = {row[0] for row in db.execute("SELECT activity_id FROM activity_vectors")}
        changed = [key for key, activity in activities.items() if
                   key not in vector_ids or existing.get(key) != activity]
        for offset in range(0, len(changed), 16):
            batch = changed[offset:offset + 16]
            rows = [activities[key] for key in batch]
            vectors = embed([activity[EMBEDDING_TEXT_FIELD] for activity in rows], EMBED_MODEL)
            if len(vectors) != len(batch) or any(
                len(vector) != dimensions or not all(map(math.isfinite, vector))
                or not any(vector) for vector in vectors
            ):
                raise ValueError("Ollama returned an invalid activity embedding.")
            db.executemany(f"INSERT OR REPLACE INTO activities ({', '.join(FIELDS)}) "
                           f"VALUES ({', '.join('?' for _ in FIELDS)})", rows)
            for key, vector in zip(batch, vectors, strict=True):
                blob = serialize_float32(vector)
                if key in vector_ids:
                    db.execute("UPDATE activity_vectors SET embedding = ? WHERE activity_id = ?", (blob, key))
                else:
                    db.execute("INSERT INTO activity_vectors VALUES (?, ?)", (key, blob))
        retired = {key for key, row in existing.items() if row[-1] == "active"} - activities.keys()
        db.executemany("UPDATE activities SET status = 'archived' WHERE activity_id = ?", [(key,) for key in retired])
    return {"activities": len(activities), "embedded": len(changed), "retired": len(retired),
            "embedding_model": EMBED_MODEL, "dimensions": dimensions}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, default=SEED)
    args = parser.parse_args()
    print(json.dumps(import_activities(args.seed), indent=2))
