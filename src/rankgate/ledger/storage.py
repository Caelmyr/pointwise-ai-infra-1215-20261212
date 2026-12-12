"""SQLite WAL persistence for release evidence."""

from contextlib import closing
import sqlite3
from rankgate.intake.contracts import canonical
from rankgate.ledger.contracts import Conflict, LedgerState


class Storage:
    def __init__(self, path):
        self.path = str(path)
        if self.path == ":memory:":
            raise ValueError("ranking ledger requires a persistent file")
        with closing(self.open()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            with db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS ledger "
                    "(id INTEGER PRIMARY KEY CHECK(id=1), generation INTEGER NOT NULL, content TEXT NOT NULL)")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS journal "
                    "(generation INTEGER PRIMARY KEY, action TEXT NOT NULL, result TEXT NOT NULL)")
                db.execute("INSERT OR IGNORE INTO ledger VALUES (1,0,?)",
                           (LedgerState().encode(),))

    def open(self):
        db = sqlite3.connect(self.path, timeout=4)
        db.execute("PRAGMA busy_timeout=4000")
        return db

    def get(self, db):
        generation, content = db.execute(
            "SELECT generation,content FROM ledger WHERE id=1").fetchone()
        return LedgerState.from_storage(generation, content)

    def read(self):
        with closing(self.open()) as db:
            return self.get(db)

    def change(self, action, build, expected_generation=None):
        with closing(self.open()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state = self.get(db)
            if expected_generation is not None and expected_generation != state.generation:
                raise Conflict("ledger generation changed")
            before = state.encode()
            result = build(state)
            after = state.encode()
            if before != after:
                state.generation += 1
                db.execute("UPDATE ledger SET generation=?,content=? WHERE id=1",
                           (state.generation, after))
                db.execute("INSERT INTO journal VALUES (?,?,?)",
                           (state.generation, action, canonical(result)))
            return {"generation": state.generation, "result": result}
