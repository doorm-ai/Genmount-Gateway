# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 DOORM AI PTE. LTD.
"""An append-only file in which every record carries the hash of the one before."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import threading
from collections.abc import Iterator
from pathlib import Path

GENESIS = "0" * 64

if os.name == "nt":
    import msvcrt

    def _lock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX)

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


class BrokenChain(ValueError):
    """A record was changed, removed or added out of order."""


def _line(record: dict) -> bytes:
    """JSON with sorted keys, no spaces, non-ASCII kept as written."""
    return json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def record_hash(record: dict) -> str:
    """SHA-256 over the record's line without its own hash."""
    return hashlib.sha256(_line({k: v for k, v in record.items() if k != "hash"})).hexdigest()


def _parse(line: bytes, place: str) -> dict:
    """The record on this line, which has to be exactly as it was written."""
    try:
        record = json.loads(line)
        if isinstance(record, dict) and _line(record) == line:
            return record
    except (ValueError, RecursionError):
        pass
    raise BrokenChain(f"{place} is damaged or was rewritten")


class Ledger:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._thread_lock = threading.Lock()

    @contextlib.contextmanager
    def _exclusive(self) -> Iterator[None]:
        """One writer at a time, across threads and processes."""
        with self._thread_lock:
            fd = os.open(f"{self.path}.lock", os.O_RDWR | os.O_CREAT, 0o600)
            try:
                _lock(fd)
                try:
                    yield
                finally:
                    _unlock(fd)
            finally:
                os.close(fd)

    def _last_hash(self) -> str:
        if not self.path.exists() or not self.path.stat().st_size:
            return GENESIS
        with self.path.open("rb") as fh:
            end = fh.seek(0, os.SEEK_END)
            tail, start = b"", end
            while start and tail.rstrip(b"\n").count(b"\n") < 1:
                step = min(4096, start)
                start -= step
                fh.seek(start)
                tail = fh.read(step) + tail
        if not tail.endswith(b"\n"):
            raise BrokenChain("the last record is incomplete")
        last = _parse(tail[:-1].split(b"\n")[-1], "the last record")
        if last.get("hash") != record_hash(last):
            raise BrokenChain("the last record was changed")
        return last["hash"]

    def append(self, fields: dict) -> dict:
        with self._exclusive():
            record = {**fields, "prev": self._last_hash()}
            record["hash"] = record_hash(record)
            with self.path.open("ab") as fh:
                fh.write(_line(record) + b"\n")
                fh.flush()
                os.fsync(fh.fileno())
        return record

    def __iter__(self) -> Iterator[dict]:
        if self.path.exists():
            with self.path.open("rb") as fh:
                for n, line in enumerate(fh, 1):
                    if not line.endswith(b"\n"):
                        raise BrokenChain(f"record {n} is incomplete")
                    yield _parse(line[:-1], f"record {n}")


def verify(records: Iterator[dict], expect_head: str | None = None) -> tuple[int, str]:
    """(number of records, last hash), or BrokenChain at the first problem.

    Someone holding the file can cut off its end or rebuild it from scratch.
    Only `expect_head`, a latest hash you kept elsewhere, shows that.
    """
    prev, count = GENESIS, 0
    for count, record in enumerate(records, 1):
        if not isinstance(record, dict) or record.get("prev") != prev:
            raise BrokenChain(f"record {count} does not follow the one before it")
        if record.get("hash") != record_hash(record):
            raise BrokenChain(f"record {count} was changed")
        prev = record["hash"]
    if expect_head is not None and expect_head != prev:
        raise BrokenChain("the last record is not the expected one")
    return count, prev
