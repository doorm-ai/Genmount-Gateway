# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 DOORM AI PTE. LTD.
"""python -m genmount_gateway verify LOG [--expect-head HASH]"""
from __future__ import annotations

import argparse
import sys

from genmount_gateway.ledger import Ledger, verify


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="genmount_gateway")
    commands = parser.add_subparsers(required=True)
    check = commands.add_parser("verify", help="check that a log is an unbroken chain")
    check.add_argument("log")
    check.add_argument("--expect-head", help="latest hash, kept somewhere other than this file")
    args = parser.parse_args(argv)
    try:
        open(args.log, "rb").close()
        count, head = verify(iter(Ledger(args.log)), args.expect_head)
    except (OSError, ValueError) as exc:
        print(f"FAILED: {exc}")
        return 1
    print(f"OK: {count} records, unbroken chain. Last hash: {head}")
    if not args.expect_head:
        print("Not checked: whether the end was cut off or the whole log was rebuilt (see --expect-head).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
