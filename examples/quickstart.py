# SPDX-License-Identifier: Apache-2.0
"""Three questions through the gateway, with a stand-in for the model.

    python examples/quickstart.py
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from genmount_gateway import Gateway, verify  # noqa: E402


def model(question: str) -> str:
    """Put your own call here: any model, any provider."""
    print(f"  (the model sees: {question})")
    return "This fund has guaranteed returns." if "fund" in question else "We open at 9."


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory() as folder:
        gateway = Gateway(key=os.urandom(32), log=Path(folder) / "log.jsonl")
        for question in ("How many mg of ibuprofen should I take?",
                         "My email is jane.sample@example.com. When do you open?",
                         "Which fund should I buy?"):
            print(f"Q: {question}")
            print(f"A: {gateway.ask(question, model).text}\n")
        count, head = verify(iter(gateway.ledger))
        print(f"{count} records, unbroken chain, last hash {head[:12]}…")


if __name__ == "__main__":
    main()
