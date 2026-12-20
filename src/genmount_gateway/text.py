# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 DOORM AI PTE. LTD.
"""One way of reading text, shared by the rules and the privacy patterns."""
from __future__ import annotations

import unicodedata

# Characters that show as nothing or as a blank but are not in category Cf.
_BLANK = frozenset(
    [0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0]
    + [*range(0x180B, 0x1810), *range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)]
)


def _invisible(c: str) -> bool:
    return ord(c) in _BLANK or unicodedata.category(c) == "Cf"


def fold(text: str, invisible: str = "") -> str:
    """Full-width and similar forms made plain, invisible characters replaced."""
    plain = unicodedata.normalize("NFKC", text)
    return "".join(invisible if _invisible(c) else c for c in plain)


def readings(text: str) -> tuple[str, str]:
    """On one line with single spaces. An invisible character may split a word or
    stand in for a space, so both readings are given."""
    return " ".join(fold(text).split()), " ".join(fold(text, " ").split())
