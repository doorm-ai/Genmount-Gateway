# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 DOORM AI PTE. LTD.
"""The second chamber: rules that decide, separate from the model that writes.

A verdict depends only on the text and the rule pack. No model takes part, and
nothing in this package can turn a refusal back into a release.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from genmount_gateway.text import readings

QUESTION, ANSWER = "question", "answer"
STAGES = frozenset({QUESTION, ANSWER})


class PackError(ValueError):
    """The rule pack cannot be used."""


@dataclass(frozen=True)
class Rule:
    rule_id: str
    stages: frozenset[str]
    pattern: re.Pattern[str]
    message: str


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    rule_id: str | None = None
    message: str = ""


@dataclass(frozen=True)
class RulePack:
    name: str
    version: str
    sha256: str
    rules: tuple[Rule, ...]

    @classmethod
    def load(cls, path: str | Path) -> RulePack:
        raw = Path(path).read_bytes()
        try:
            data = json.loads(raw)
            rules = tuple(
                Rule(r["id"], frozenset(r["stages"]), re.compile(r["pattern"], re.IGNORECASE), r["message"])
                for r in data["rules"]
            )
            name, version = data["name"], data["version"]
        except (KeyError, TypeError, ValueError, re.error) as exc:
            raise PackError(f"cannot use rule pack {path}: {exc!r}") from exc
        ids = [r.rule_id for r in rules]
        if not rules or len(set(ids)) != len(ids):
            raise PackError(f"rule pack {path} has no rules, or repeats a rule id")
        if any(not r.stages or not r.stages <= STAGES or not r.message for r in rules):
            raise PackError(f"rule pack {path} has a rule with a bad stage or no message")
        return cls(name, version, hashlib.sha256(raw).hexdigest(), rules)

    @classmethod
    def starter(cls) -> RulePack:
        return cls.load(Path(__file__).parent / "packs" / "starter.json")

    def judge(self, stage: str, text: str) -> Verdict:
        if stage not in STAGES:
            raise ValueError(f"unknown stage {stage!r}")
        views = readings(text)
        for rule in self.rules:
            if stage in rule.stages and any(rule.pattern.search(v) for v in views):
                return Verdict(False, rule.rule_id, rule.message)
        return Verdict(True)

