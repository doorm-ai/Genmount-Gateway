# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 DOORM AI PTE. LTD.
"""Hide personal numbers and secret keys before the model sees them, and keep fingerprints, not text.

A fingerprint is a keyed hash. Without the key, a short text cannot be guessed
by hashing likely candidates; with the key and the text, anyone you trust can
check that it is the same text. The text itself is never written down here.
Python cannot promise that freed memory is wiped, so this package does not
claim it.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from dataclasses import dataclass
from typing import Callable

from genmount_gateway.text import fold

MIN_KEY_BYTES = 32


class Fingerprinter:
    def __init__(self, key: bytes) -> None:
        if len(key) < MIN_KEY_BYTES:
            raise ValueError(f"the fingerprint key must be at least {MIN_KEY_BYTES} bytes")
        self._key = key
        self.key_id = hmac.new(key, b"genmount-gateway key id", hashlib.sha256).hexdigest()[:16]

    def __repr__(self) -> str:
        return f"Fingerprinter(key_id={self.key_id!r})"

    def of(self, text: str) -> str:
        same = unicodedata.normalize("NFC", text).encode("utf-8", "surrogatepass")
        return hmac.new(self._key, b"text\x00" + same, hashlib.sha256).hexdigest()

    def matches(self, text: str, fingerprint: str) -> bool:
        return hmac.compare_digest(self.of(text), fingerprint)


def _digits(text: str) -> str:
    return re.sub(r"[^0-9Xx]", "", text)


def _luhn(text: str) -> bool:
    total = 0
    for i, c in enumerate(reversed(_digits(text))):
        n = int(c) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def _cn_id(text: str) -> bool:
    d = _digits(text).upper()
    weights = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)
    return "10X98765432"[sum(int(a) * w for a, w in zip(d, weights)) % 11] == d[-1]


@dataclass(frozen=True)
class Pattern:
    kind: str
    pattern: re.Pattern[str]
    check: Callable[[str], bool] = lambda _: True


_GAP = r"[\s.\-\u2010-\u2015]{0,3}"
PATTERNS: tuple[Pattern, ...] = (
    # first, so the digits inside a key are not taken for a card or a phone number
    Pattern("secret", re.compile(
        r"(?<![A-Za-z0-9])(?:"
        r"(?i:sk)[-_](?=[A-Za-z0-9_-]{0,200}\d)[A-Za-z0-9_-]{16,200}"   # OpenAI, Anthropic, Stripe; real keys hold digits
        r"|gh[pousr]_[A-Za-z0-9]{20,255}|github_pat_\w{20,255}"      # GitHub
        r"|AKIA[0-9A-Z]{16}"                                    # AWS access key id
        r"|xox[abposr]-[A-Za-z0-9-]{10,255}"                       # Slack
        r"|AIza[0-9A-Za-z_-]{35}"                               # Google
        r")(?![A-Za-z0-9])"
        r"|(?i:-----BEGIN [A-Z ]{0,30}PRIVATE KEY-----)(?:.*?(?i:-----END [A-Z ]{0,30}PRIVATE KEY-----)|.*)",
        re.DOTALL)),
    Pattern("email", re.compile(r"[A-Za-z0-9_.+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})+")),
    Pattern("national_id", re.compile(rf"(?<!\d)\d(?:{_GAP}\d){{16}}{_GAP}[\dXx](?!\d)"), _cn_id),
    Pattern("card", re.compile(rf"(?<!\d)\d(?:{_GAP}\d){{12,18}}(?!\d)"), _luhn),
    Pattern("phone", re.compile(
        rf"(?<![\d+])(?:\+\d{{1,3}}{_GAP})?1[3-9]\d{_GAP}\d{{4}}{_GAP}\d{{4}}(?!\d)"
        r"|(?<!\d)(?:\+1[\s.-]?)?\(?[2-9]\d{2}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)"
        r"|(?<!\d)0\d{2,3}[\s-]\d{3,4}[\s-]?\d{4}(?!\d)"
        r"|\+\d(?:[\s.-]?\d){7,14}(?!\d)")),
    Pattern("ssn", re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")),
)


def redact(text: str) -> tuple[str, dict[str, int]]:
    """The text with personal numbers and secret keys replaced, and how many of each kind."""
    found: dict[str, int] = {}
    clean = fold(text)
    for p in PATTERNS:
        def swap(match: re.Match[str], p: Pattern = p) -> str:
            if not p.check(match.group()):
                return match.group()
            found[p.kind] = found.get(p.kind, 0) + 1
            return f"[{p.kind}]"
        clean = p.pattern.sub(swap, clean)
    return (clean, found) if found else (text, found)
