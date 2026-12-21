<p align="center">
  <a href="https://genmount.com/en/gateway">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="./.github/readme/logo-dark.png" />
      <img src="./.github/readme/logo-light.png" width="120" height="120" alt="Genmount logo" />
    </picture>
  </a>
</p>

<h1 align="center">Genmount Gateway</h1>

<p align="center"><strong>Keep your model. Put governance around it.</strong></p>

<p align="center">
  <strong>English</strong> ·
  <a href="./README.zh-CN.md">中文</a> ·
  <a href="https://genmount.com/en/gateway">Website</a> ·
  <a href="https://doi.org/10.5281/zenodo.25450967">Paper</a> ·
  <a href="mailto:service@doorm.ai">Contact</a>
</p>

<p align="center">
  <a href="https://doi.org/10.5281/zenodo.25450967"><img src="https://img.shields.io/badge/DOI-10.5281%2Fzenodo.25450967-1682d4" alt="DOI" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue" alt="License: Apache 2.0" /></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776ab?logo=python&amp;logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/dependencies-none-758d7b" alt="No dependencies" />
  <img src="https://img.shields.io/badge/status-early%20preview-orange" alt="Status: early preview" />
</p>

Anyone who uses a language model in healthcare, finance or law ends up writing the same things again: hide personal data, stop what must not be said, keep a record, be able to check it later. This package does that part, around any model.

```python
import os
from genmount_gateway import Gateway

gateway = Gateway(key=bytes.fromhex(os.environ["GATEWAY_KEY"]), log="log.jsonl")

@gateway.wrap
def ask(question: str) -> str:
    return call_your_model(question)      # any model, any provider

print(ask("When do you open?").text)      # the only text to show
```

Make a key once with `python -c "import secrets; print(secrets.token_hex(32))"` and keep it like a password.

## Three parts

**Two chambers.** The model writes; rules decide. The question is judged before the model sees it, the answer before your user does. No model can overturn a rule. If anything breaks, nothing is released.

**Fingerprints, not text.** Email addresses, phone, card and ID numbers in common formats, and strings that look like API keys or private keys are hidden before the model sees them. The log keeps a keyed fingerprint of each text and never the text itself.

**A record you can check.** Every answer and every refusal is one line in a hash chain. Change or remove a line and it shows. If you supply the question and the model's answer, you can replay a record and see whether the same rules still decide the same way. A record of an error cannot be replayed.

```bash
python -m genmount_gateway verify log.jsonl --expect-head <latest hash, kept elsewhere>
```

Without `--expect-head` the check cannot tell whether the end was cut off or the whole log was rebuilt.

## Try it

```bash
git clone https://github.com/doorm-ai/Genmount-Gateway
python Genmount-Gateway/examples/quickstart.py
```

## Your own rules

A rule pack is a JSON file: an `id`, the `stages` it applies to (`question`, `answer`), a `pattern` and a `message`. [`starter.json`](src/genmount_gateway/packs/starter.json) holds three rules as examples. It is not enough for real use.

```python
from genmount_gateway import Gateway, RulePack
gateway = Gateway(key, "log.jsonl", RulePack.load("my-rules.json"))
```

## What it does not do

- It does not make answers correct or a system safe. Rules are text patterns and will miss things, such as names, indirect questions and look-alike letters from other alphabets. They also hold some good answers that only mention a banned phrase, for example to warn against it.
- It does not check sources. The [paper](https://doi.org/10.5281/zenodo.25450967) describes all 11 gates; this package covers only part of them.
- It keeps no text on disk, but Python cannot promise that memory is wiped. Your model provider has its own rules on what it keeps.
- It works on any function that takes and returns text. We have not yet published tests with particular models.
- It is not a medical device, legal advice or a certification under any law.
- Roughly one in ten unrelated 13 to 19 digit numbers, such as order numbers and millisecond timestamps, passes the card check and is hidden as a card.

## Not in this repository

Industry rule packs, a hosted service and enterprise installation are available by agreement: service@doorm.ai.

## License

[Apache 2.0](LICENSE). The Genmount name and logo are not included, see [NOTICE](NOTICE). Copyright 2026 DOORM AI PTE. LTD.
