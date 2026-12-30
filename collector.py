# Fetch sources on a schedule and save every table found to SQLite
import io
import json
import logging
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

DB = "data/snapshots.db"
SOURCES = "sources.json"
KEEP_DAYS = 30


def _cell(value):
    # Nested values are stored as text so they can be displayed
    return json.dumps(value) if isinstance(value, (dict, list)) else value


def _clean(df):
    names, seen = [], {}
    for col in df.columns:
        name = " ".join(map(str, col)) if isinstance(col, tuple) else str(col)
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    df.columns = names
    return df.apply(lambda s: s.map(_cell) if s.dtype == object else s)


def find_tables(obj, path="root"):
    # Find every list of records, however deeply it sits in the JSON
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            return {path: pd.json_normalize(obj)}
        return {path: pd.DataFrame({"value": obj})} if obj and path == "root" else {}
    tables = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            tables.update(find_tables(value, f"{path}.{key}"))
        simple = {k: v for k, v in obj.items() if not isinstance(v, (dict, list))}
        if path == "root" and simple:
            tables["details"] = pd.DataFrame([simple])
    return tables


def parse(text, kind=""):
    # Turn JSON, CSV or HTML text into a dict of named tables
    body = text.lstrip("\ufeff \t\r\n")
    if "json" in kind or body.startswith(("{", "[")):
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = json.loads(body.replace(": True", ": true")
                                     .replace(": False", ": false"))
        tables = find_tables(payload)
    elif "csv" in kind:
        tables = {"csv": pd.read_csv(io.StringIO(body))}
    else:
        found = pd.read_html(io.StringIO(body))
        tables = {f"table_{i}": df for i, df in enumerate(found, 1)}
    if not tables:
        raise ValueError("No tables found in this source")
    return {name: _clean(df) for name, df in tables.items()}


def fetch(source, api_key=None):
    # A source has either a "url" or a local "path"
    if path := source.get("path"):
        with open(path, encoding="utf-8-sig") as f:
            return parse(f.read(), os.path.splitext(path)[1].lower())

    headers = {"User-Agent": "Mozilla/5.0 (personal data collector)"}
    if not api_key and (env := source.get("api_key_env")):
        api_key = os.environ[env]
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    response = requests.get(source["url"], headers=headers, timeout=30)
    response.raise_for_status()
    return parse(response.text, response.headers.get("Content-Type", "").lower())


def connect():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB, timeout=30)
    con.execute("CREATE TABLE IF NOT EXISTS snapshots "
                "(source TEXT, name TEXT, fetched_at TEXT, data TEXT)")
    return con


def collect(source):
    tables = fetch(source)
    now = datetime.now(timezone.utc)
    with closing(connect()) as con, con:
        for name, df in tables.items():
            con.execute("INSERT INTO snapshots VALUES (?, ?, ?, ?)",
                        (source["name"], name, now.isoformat(),
                         df.to_json(orient="split", date_format="iso", index=False)))
        cutoff = (now - timedelta(days=KEEP_DAYS)).isoformat()
        con.execute("DELETE FROM snapshots WHERE fetched_at < ?", (cutoff,))


def latest(source_name):
    # Return (time fetched, tables) for the newest snapshot of a source
    with closing(connect()) as con:
        rows = con.execute(
            "SELECT name, fetched_at, data FROM snapshots WHERE source = ? AND "
            "fetched_at = (SELECT MAX(fetched_at) FROM snapshots WHERE source = ?)",
            (source_name, source_name)).fetchall()
    tables = {}
    for name, _, data in rows:
        d = json.loads(data)
        tables[name] = pd.DataFrame(d["data"], columns=d["columns"])
    return (rows[0][1] if rows else None), tables


def load_sources():
    with open(SOURCES, encoding="utf-8") as f:
        return json.load(f)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    next_run = {}
    while True:
        try:
            for source in load_sources():  # re-read, so edits apply live
                name = source["name"]
                if time.time() < next_run.get(name, 0):
                    continue
                next_run[name] = time.time() + max(source["every_minutes"], 1) * 60
                try:
                    collect(source)
                    logging.info("Collected %s", name)
                except Exception:
                    logging.exception("Failed: %s", name)
        except Exception:
            logging.exception("Could not process %s", SOURCES)
        time.sleep(10)


if __name__ == "__main__":
    main()