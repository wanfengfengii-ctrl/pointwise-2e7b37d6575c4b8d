"""Durable single-slot cabinet for local integration exercises."""

import argparse
from contextlib import contextmanager
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


class CabinetInterrupted(OSError):
    """The caller cannot tell whether the requested replacement took effect."""


class BodyCabinet:
    def __init__(self, path, capacity):
        if type(capacity) is not int or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        self.capacity = capacity
        self._db = sqlite3.connect(path, timeout=10)
        try:
            self._db.execute("PRAGMA synchronous = FULL")
            with self._write():
                self._db.execute("""
                    CREATE TABLE IF NOT EXISTS cabinet_config (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        capacity INTEGER NOT NULL,
                        next_fault TEXT
                    )
                """)
                self._db.execute("""
                    CREATE TABLE IF NOT EXISTS cabinet_slots (
                        slot INTEGER PRIMARY KEY,
                        body TEXT NOT NULL
                    )
                """)
                self._db.execute(
                    "INSERT OR IGNORE INTO cabinet_config (id, capacity) VALUES (1, ?)",
                    (capacity,),
                )
                stored = self._db.execute(
                    "SELECT capacity FROM cabinet_config WHERE id = 1"
                ).fetchone()[0]
                if stored != capacity:
                    raise ValueError("cabinet capacity differs from the stored capacity")
        except BaseException:
            self.close()
            raise

    @contextmanager
    def _write(self):
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            yield

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self._db.close()

    def _check_slot(self, slot):
        if type(slot) is not int or not 0 <= slot < self.capacity:
            raise ValueError("slot out of range")

    def list_slots(self):
        """Return bodies in slot order, with None for an empty slot."""
        occupied = dict(self._db.execute("SELECT slot, body FROM cabinet_slots"))
        return tuple(occupied.get(slot) for slot in range(self.capacity))

    def read(self, slot):
        self._check_slot(slot)
        row = self._db.execute(
            "SELECT body FROM cabinet_slots WHERE slot = ?", (slot,)
        ).fetchone()
        return None if row is None else row[0]

    def arm_interruption(self, point):
        """Interrupt the next valid replace, before or after its effect."""
        if point not in ("before", "after"):
            raise ValueError("unknown interruption point")
        with self._write():
            self._db.execute("UPDATE cabinet_config SET next_fault = ? WHERE id = 1", (point,))

    def replace(self, slot, body):
        self._check_slot(slot)
        if not isinstance(body, str) or not body:
            raise ValueError("body must be nonempty text")
        body.encode("utf-8")
        with self._write():
            fault = self._db.execute(
                "SELECT next_fault FROM cabinet_config WHERE id = 1"
            ).fetchone()[0]
            if fault is not None:
                self._db.execute("UPDATE cabinet_config SET next_fault = NULL WHERE id = 1")
            if fault != "before":
                self._db.execute(
                    "INSERT INTO cabinet_slots (slot, body) VALUES (?, ?) "
                    "ON CONFLICT (slot) DO UPDATE SET body = excluded.body",
                    (slot, body),
                )
        if fault is not None:
            raise CabinetInterrupted("cabinet reply unavailable")


def _check(condition, message):
    if not condition:
        raise AssertionError(message)


def _lose_reply(cabinet, slot, body):
    try:
        cabinet.replace(slot, body)
    except CabinetInterrupted as exc:
        return str(exc)
    raise AssertionError("replace returned a reply after an interruption was armed")


def _exercise(path):
    with BodyCabinet(path, 3) as cabinet:
        _check(cabinet.list_slots() == (None, None, None), "initial slots")
        cabinet.replace(0, "旧文")
        cabinet.replace(2, "原样𠮷 ")
        cabinet.arm_interruption("before")
    with BodyCabinet(path, 3) as cabinet:
        before = _lose_reply(cabinet, 0, "新文")
    with BodyCabinet(path, 3) as cabinet:
        _check(cabinet.read(0) == "旧文", "write took effect before interruption")
        cabinet.arm_interruption("after")
        after = _lose_reply(cabinet, 0, "新文")
        _check(before == after, "interruption exposed the write outcome")
    with BodyCabinet(path, 3) as cabinet:
        _check(cabinet.list_slots() == ("新文", None, "原样𠮷 "), "post-commit content after reopen")
        cabinet.replace(0, "再换一节")
        _check(cabinet.read(0) == "再换一节", "interruption was not one-shot")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="exercise one cabinet and reopen it")
    arm = commands.add_parser("arm", help="interrupt the next replacement on this cabinet")
    arm.add_argument("path", type=Path)
    arm.add_argument("capacity", type=int)
    arm.add_argument("point", choices=("before", "after"))
    args = parser.parse_args(argv)
    if args.command == "check":
        with TemporaryDirectory() as directory:
            _exercise(Path(directory) / "cabinet.sqlite3")
        print("CABINET CHECK PASS")
    else:
        with BodyCabinet(args.path, args.capacity) as cabinet:
            cabinet.arm_interruption(args.point)


if __name__ == "__main__":
    main()
