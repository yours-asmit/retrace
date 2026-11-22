"""SQLite storage for scripts, runs and every LLM call."""
import json
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar

from . import config

SCHEMA = """
create table if not exists scripts(id integer primary key, key text unique, template text, start_url text,
  version integer, steps text, learned_with text, created real, updated real);
create table if not exists versions(script_id integer, version integer, steps text, reason text, created real);
create table if not exists runs(id integer primary key, script_id integer, template text, start_url text, inputs text,
  mode text, kind text, provider text, model text, status text, output text, error text, started real, seconds real,
  llm_calls integer default 0, tokens_in integer default 0, tokens_out integer default 0, cost real default 0,
  repairs integer default 0, changes text, verdict text, downloads text default '[]');
create table if not exists steps(run_id integer, idx integer, body text, primary key(run_id, idx));
create table if not exists llm_calls(id integer primary key, run_id integer, purpose text, provider text, model text,
  tokens_in integer, tokens_out integer, cost real, seconds real, created real);
"""
# In public mode each visitor has a folder of their own. Otherwise there is one, in config.DATA.
folder = ContextVar("folder", default=None)
JSON_FIELDS = {"steps", "inputs", "changes", "body", "downloads"}


def home():
    return folder.get() or config.DATA


@contextmanager
def connect(where=None):
    where = where or home()
    where.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(where / "retrace.db", timeout=15)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def init(where=None):
    with connect(where) as con:
        con.execute("pragma journal_mode=wal")
        con.executescript(SCHEMA)


def close_interrupted():
    """Runs left over from a server that was stopped would otherwise look busy for ever."""
    with connect() as con:
        con.execute("update runs set status='failed', error='Interrupted' where status='running' and mode not like 'bench:%'")


def _row(row):
    return row and {k: json.loads(row[k]) if k in JSON_FIELDS and row[k] else row[k] for k in row.keys()}


def rows(sql, *args):
    with connect() as con:
        return [_row(r) for r in con.execute(sql, args)]


def one(sql, *args):
    return next(iter(rows(sql, *args)), None)


def _encode(fields):
    return {k: json.dumps(v) if k in JSON_FIELDS else v for k, v in fields.items()}


def insert(table, **fields):
    f = _encode(fields)
    # Spending is counted in one place, so the cap covers everyone together.
    with connect(config.DATA if table == "llm_calls" else None) as con:
        return con.execute(f"insert or replace into {table}({','.join(f)}) values({','.join('?' * len(f))})",
                           list(f.values())).lastrowid


def update(table, row_id, **fields):
    f = _encode(fields)
    with connect() as con:
        con.execute(f"update {table} set {','.join(k + '=?' for k in f)} where id=?", [*f.values(), row_id])


def save_script(key, template, start_url, steps, reason, learned_with):
    """Create the script, or store the changed steps as its next version."""
    now = time.time()
    old = one("select * from scripts where key=?", key)
    if old:
        script_id, version = old["id"], old["version"] + 1
        update("scripts", script_id, steps=steps, version=version, updated=now, learned_with=learned_with)
    else:
        version = 1
        script_id = insert("scripts", key=key, template=template, start_url=start_url, version=1, steps=steps,
                           learned_with=learned_with, created=now, updated=now)
    insert("versions", script_id=script_id, version=version, steps=steps, reason=reason, created=now)
    return script_id


def delete_script(script_id):
    with connect() as con:
        con.execute("delete from versions where script_id=?", (script_id,))
        con.execute("delete from scripts where id=?", (script_id,))


def spent(provider):
    with connect(config.DATA) as con:
        return con.execute("select coalesce(sum(cost),0) from llm_calls where provider=?", (provider,)).fetchone()[0]
