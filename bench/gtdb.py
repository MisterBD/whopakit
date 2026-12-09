"""Ground-truth access: Cypher on a read-only COPY of the Relate store (never the file locked by the app server).

Usage from Python (with the relate-db venv): from gtdb import q; q("MATCH ... RETURN ...", {...})
Store path: env GT_STORE, default ./gt-copy.rl next to this file.
"""
import os
import sys

os.environ.setdefault("RELATE_TELEMETRY", "0")
HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.environ.get("GT_STORE", os.path.join(HERE, "gt-copy.rl"))

_db = None


def db():
    global _db
    if _db is None:
        import relate
        if not os.path.exists(STORE):
            sys.exit(f"store copy not found: {STORE} (copy store/sameplant.rl there first)")
        _db = relate.connect(STORE, read_only=True)
    return _db


def q(cypher, params=None):
    return [{k: r[k] for k in r.keys()} for r in db().execute(cypher, params or {})]


if __name__ == "__main__":
    import json
    print(json.dumps(q(sys.argv[1]), ensure_ascii=False, default=str, indent=1))
