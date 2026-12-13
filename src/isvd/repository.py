"""SQLite schema and transactional scan history."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from isvd.model import Prediction
from isvd.source import Source

SCHEMA = """
BEGIN;
CREATE TABLE model (
    version TEXT PRIMARY KEY, schema TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE TABLE scan (
    id TEXT PRIMARY KEY, filename TEXT NOT NULL, function_name TEXT NOT NULL,
    source TEXT NOT NULL, started TEXT NOT NULL
);
CREATE TABLE prediction (
    scan_id TEXT PRIMARY KEY REFERENCES scan(id) ON DELETE CASCADE,
    flagged INTEGER NOT NULL CHECK (flagged IN (0,1)),
    score REAL NOT NULL CHECK (score BETWEEN 0 AND 1),
    threshold REAL NOT NULL CHECK (threshold BETWEEN 0 AND 1),
    inference_ms REAL NOT NULL, model_version TEXT NOT NULL REFERENCES model(version)
);
CREATE TABLE report (
    scan_id TEXT PRIMARY KEY REFERENCES prediction(scan_id) ON DELETE CASCADE,
    payload TEXT NOT NULL
);
CREATE INDEX scan_date ON scan(started DESC, id DESC);
PRAGMA user_version = 1;
COMMIT;
"""

_SELECT = """
SELECT s.id, s.filename, s.function_name, s.started,
       coalesce(d.flagged, p.flagged) AS flagged, p.score, p.threshold, p.inference_ms, p.model_version,
       p.flagged AS model_flagged, json_extract(d.payload, '$.decision') AS decision,
       m.schema AS graph_schema, m.sha256 AS weights_sha256
FROM scan s LEFT JOIN prediction p ON p.scan_id=s.id LEFT JOIN model m ON m.version=p.model_version
LEFT JOIN detection d ON d.scan_id=s.id
"""

MIGRATE_DETECTION = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS detection (
    scan_id TEXT PRIMARY KEY REFERENCES scan(id) ON DELETE CASCADE,
    flagged INTEGER NOT NULL CHECK (flagged IN (0,1)), payload TEXT NOT NULL
);
CREATE TABLE report_v2 (
    scan_id TEXT PRIMARY KEY REFERENCES scan(id) ON DELETE CASCADE, payload TEXT NOT NULL
);
INSERT INTO report_v2 SELECT scan_id, payload FROM report;
DROP TABLE report;
ALTER TABLE report_v2 RENAME TO report;
PRAGMA user_version = 2;
COMMIT;
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def summary(row):
    result = dict(row)
    result["flagged"] = bool(result["flagged"])
    if result["model_flagged"] is not None:
        result["model_flagged"] = bool(result["model_flagged"])
    return result


class Repository:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                conn.executescript(SCHEMA)
                version = 1
            if version == 1:
                conn.executescript(MIGRATE_DETECTION)
            elif version != 2:
                raise RuntimeError("Unknown history database version.")

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=3)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA secure_delete = ON")
            with conn:
                yield conn
        finally:
            conn.close()

    def save(self, key: str, start: str, source: Source, prediction: Prediction | None, report: dict,
             detection: dict | None = None) -> None:
        if prediction is None and detection is None:
            raise ValueError("Scan requires a model prediction or detector result.")
        with self.connection() as conn:
            conn.execute("INSERT INTO scan VALUES (?, ?, ?, ?, ?)",
                         (key, source.filename, source.function, source.text, start))
            if prediction is not None:
                conn.execute("INSERT INTO model VALUES (?, ?, ?) ON CONFLICT(version) DO NOTHING",
                             (prediction.model_version, prediction.graph_schema, prediction.weights_sha256))
                conn.execute("INSERT INTO prediction VALUES (?, ?, ?, ?, ?, ?)",
                             (key, int(prediction.flagged), prediction.score, prediction.threshold,
                              prediction.inference_ms, prediction.model_version))
            if detection is not None:
                conn.execute("INSERT INTO detection VALUES (?, ?, ?)",
                             (key, int(detection["flagged"]), json.dumps(detection)))
            if report["status"] != "not_requested":
                conn.execute("INSERT INTO report VALUES (?, ?)", (key, json.dumps(report)))

    def get(self, key: str) -> dict | None:
        with self.connection() as conn:
            row = conn.execute(
                f"""SELECT record.*, scan.source, report.payload, detection.payload AS detection_payload
                    FROM ({_SELECT}) AS record
                    JOIN scan ON scan.id=record.id LEFT JOIN report ON report.scan_id=record.id
                    LEFT JOIN detection ON detection.scan_id=record.id
                    WHERE record.id = ?""", (key,),
            ).fetchone()
            if row is None:
                return None
        result = summary(row)
        payload = result.pop("payload")
        result["explanation"] = json.loads(payload) if payload else {"status": "not_requested"}
        detection = result.pop("detection_payload")
        result["detection"] = json.loads(detection) if detection else None
        return result

    def finish_report(self, key: str, report: dict) -> bool:
        with self.connection() as conn:
            return conn.execute(
                "UPDATE report SET payload=? WHERE scan_id=? AND json_extract(payload, '$.status')='pending'",
                (json.dumps(report), key),
            ).rowcount == 1

    def recover_pending_reports(self) -> None:
        with self.connection() as conn:
            conn.execute("UPDATE report SET payload=? WHERE json_extract(payload, '$.status')='pending'",
                         (json.dumps({"status": "unavailable", "reason": "Guidance was interrupted by a restart."}),))

    def history(self, query: str = "", flagged: bool | None = None, limit: int = 50, offset: int = 0) -> dict:
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        match = f"%{escaped}%"
        where = " WHERE (s.filename LIKE ? ESCAPE char(92) OR s.id LIKE ? ESCAPE char(92))"
        params = [match, match]
        if flagged is not None:
            where += " AND coalesce(d.flagged, p.flagged) = ?"
            params.append(int(flagged))
        with self.connection() as conn:
            counts = conn.execute("SELECT count(*), coalesce(sum(flagged), 0) FROM (" + _SELECT + ")").fetchone()
            matching = conn.execute("SELECT count(*) FROM (" + _SELECT + where + ")", params).fetchone()[0]
            rows = conn.execute(_SELECT + where + " ORDER BY s.started DESC, s.id DESC LIMIT ? OFFSET ?",
                                (*params, limit, offset)).fetchall()
        return {"items": [summary(row) for row in rows], "matching": matching, "total": counts[0],
                "flagged": counts[1], "unflagged": counts[0] - counts[1]}

    def delete(self, key: str) -> bool:
        with self.connection() as conn:
            return conn.execute("DELETE FROM scan WHERE id = ?", (key,)).rowcount == 1
