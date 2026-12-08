"""Persist hypothetical scenarios separately from historical billing fixtures."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from config import ROOT
from services.estimate import Resource, validate_resources

SCENARIO_DB = ROOT / "data/local/scenarios.sqlite3"


@dataclass(frozen=True)
class Scenario:
    id: int
    name: str
    resources: tuple[Resource, ...]
    revision: int


class ScenarioStore:
    def __init__(self, path: Path = SCENARIO_DB):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS scenarios (
                    id INTEGER PRIMARY KEY,
                    name TEXT COLLATE NOCASE UNIQUE NOT NULL,
                    resources TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 1
                )
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def list(self) -> list[Scenario]:
        with self.connection() as db:
            rows = db.execute("SELECT * FROM scenarios ORDER BY name").fetchall()
        return [
            Scenario(
                row["id"], row["name"],
                tuple(Resource(**resource) for resource in json.loads(row["resources"])), row["revision"],
            )
            for row in rows
        ]

    def save(
        self, name: str, resources: tuple[Resource, ...], previous: Scenario | None = None
    ) -> Scenario:
        name = name.strip()
        if not 1 <= len(name) <= 80:
            raise ValueError("Enter a scenario name with 1 to 80 characters.")
        validate_resources(resources)
        payload = json.dumps([asdict(resource) for resource in resources])
        try:
            with self.connection() as db:
                if previous is None:
                    cursor = db.execute("INSERT INTO scenarios (name, resources) VALUES (?, ?)", (name, payload))
                    return Scenario(cursor.lastrowid, name, resources, 1)
                cursor = db.execute(
                    "UPDATE scenarios SET name = ?, resources = ?, revision = revision + 1 WHERE id = ? AND revision = ?",
                    (name, payload, previous.id, previous.revision),
                )
                if cursor.rowcount != 1:
                    raise ValueError("This scenario changed in another session. Reload it before saving.")
                return Scenario(previous.id, name, resources, previous.revision + 1)
        except sqlite3.IntegrityError as exc:
            raise ValueError("A scenario with that name already exists.") from exc

    def duplicate(self, original: Scenario, name: str) -> Scenario:
        return self.save(name, original.resources)
