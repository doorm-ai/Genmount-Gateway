# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 DOORM AI PTE. LTD.
"""Put the three parts around any function that takes a question and returns an answer."""
from __future__ import annotations

import functools
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from genmount_gateway import privacy
from genmount_gateway.judge import ANSWER, QUESTION, RulePack, Verdict
from genmount_gateway.ledger import Ledger, record_hash
from genmount_gateway.text import fold

MAX_TEXT = 20_000
TOO_LONG = "This text is too long to check, so it was held back."
FAILED = "The answer could not be checked, so it was held back."


class NotRecorded(RuntimeError):
    """The record could not be written, so no answer is given."""


@dataclass(frozen=True)
class Outcome:
    released: bool
    text: str                                   # the only text to show
    trace_id: str
    record_hash: str
    stopped_at: str | None = None               # "question", "answer" or "error"
    rule_id: str | None = None
    hidden: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Replay:
    """What could be confirmed. None means: not with what was supplied."""

    record_intact: bool
    question_matches: bool
    answer_matches: bool | None
    same_rules: bool
    same_decision: bool | None

    @property
    def ok(self) -> bool:
        """Everything about this record was confirmed, the decision included."""
        return (self.record_intact and self.question_matches and self.answer_matches is not False
                and self.same_rules and self.same_decision is True)


class Gateway:
    def __init__(self, key: bytes, log: str | Path, pack: RulePack | None = None) -> None:
        self.pack = pack or RulePack.starter()
        self.ledger = Ledger(log)
        self._prints = privacy.Fingerprinter(key)

    def ask(self, question: str, model: Callable[[str], str], *, model_name: str = "") -> Outcome:
        """Judge the question, call `model` with the cleaned question, judge the answer."""
        model_name.encode("utf-8")              # a name that cannot be logged fails before the call
        stopped, rule, hidden, answer = None, None, {}, None
        try:
            clean, hidden, verdict = self._judge(QUESTION, question)
            if not verdict.allowed:
                stopped, rule, text = QUESTION, verdict.rule_id, verdict.message
            else:
                answer = model(clean)
                text, more, verdict = self._judge(ANSWER, answer)
                hidden = {k: hidden.get(k, 0) + more.get(k, 0) for k in {*hidden, *more}}
                if not verdict.allowed:
                    stopped, rule, text = ANSWER, verdict.rule_id, verdict.message
        except Exception:                       # a failed check or model call releases nothing
            stopped, text = "error", FAILED
        try:
            record = self.ledger.append({
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "trace_id": uuid.uuid4().hex,
                "released": stopped is None, "stopped_at": stopped, "rule_id": rule, "hidden": hidden,
                "question_fp": self._print(question), "answer_fp": self._print(answer),
                "text_fp": self._print(text), "key_id": self._prints.key_id, "model": model_name,
                "pack": f"{self.pack.name}@{self.pack.version}", "pack_sha256": self.pack.sha256,
            })
        except Exception as exc:
            raise NotRecorded("the record could not be written; nothing was released") from exc
        return Outcome(stopped is None, text, record["trace_id"], record["hash"], stopped, rule, hidden)

    def wrap(self, model: Callable[[str], str], *, model_name: str = "") -> Callable[[str], Outcome]:
        """`model` with the gateway around it. Also usable as a decorator."""
        @functools.wraps(model)
        def governed(question: str) -> Outcome:
            return self.ask(question, model, model_name=model_name or getattr(model, "__name__", ""))
        return governed

    def replay(self, record: dict, question: str, answer: str | None = None) -> Replay:
        """Judge again with the original texts, which the caller has to supply.

        `answer` is what the model wrote, or the text that was released. The
        model is not called, and a record of an error cannot be repeated. This
        looks at one record only: run `verify` on the whole log as well.
        """
        stopped, matches, again = record["stopped_at"], None, None
        asked = self._judge(QUESTION, question)[2].allowed
        if answer is not None:
            matches = any(record[f] and self._prints.matches(answer, record[f]) for f in ("answer_fp", "text_fp"))
        if stopped == QUESTION:
            again = not asked
        elif stopped != "error":
            original = record["released"] or (record["answer_fp"] and answer is not None
                                              and self._prints.matches(answer, record["answer_fp"]))
            if not asked:
                again = False
            elif matches and original:
                again = self._judge(ANSWER, answer)[2].allowed == record["released"]
        return Replay(
            record_intact=record.get("hash") == record_hash(record),
            question_matches=self._prints.matches(question, record["question_fp"]), answer_matches=matches,
            same_rules=record["pack_sha256"] == self.pack.sha256, same_decision=again)

    def _judge(self, stage: str, text: str) -> tuple[str, dict[str, int], Verdict]:
        """The cleaned text, what was hidden in it, and the rules' decision."""
        if not isinstance(text, str):
            raise TypeError("expected text")
        if len(text) > MAX_TEXT or len(fold(text)) > MAX_TEXT:
            return "", {}, Verdict(False, "too-long", TOO_LONG)
        clean, hidden = privacy.redact(text)
        verdict = self.pack.judge(stage, text)  # before hiding anything, and after
        return clean, hidden, verdict if not verdict.allowed else self.pack.judge(stage, clean)

    def _print(self, text: object) -> str | None:
        return self._prints.of(text) if isinstance(text, str) else None
