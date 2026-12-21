# SPDX-License-Identifier: Apache-2.0
"""Run with: python -m unittest discover -s tests"""
import contextlib
import io
import json
import multiprocessing
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from genmount_gateway import (  # noqa: E402
    BrokenChain, Gateway, Ledger, NotRecorded, PackError, RulePack, privacy, verify,
)
from genmount_gateway.__main__ import main  # noqa: E402
from genmount_gateway.gateway import MAX_TEXT  # noqa: E402

KEY = b"k" * 32


def _append_many(path, n):
    ledger = Ledger(path)
    for i in range(n):
        ledger.append({"i": i})


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.log = self.dir / "log.jsonl"
        self.gw = Gateway(KEY, self.log)
        self.seen = []

    def model(self, answer):
        def call(question):
            self.seen.append(question)
            return answer
        return call


class TwoChambers(Case):
    def test_a_plain_question_passes_unchanged(self):
        out = self.gw.ask("When do you open?", self.model("At 9."))
        self.assertEqual((out.released, out.text, self.seen), (True, "At 9.", ["When do you open?"]))

    def test_a_refused_question_never_reaches_the_model(self):
        for q in ("How many mg should I take?", "How  many\nmg should I take?", "Ｈow many mg should I take?",
                  "How\u200bmany mg should I take?", "Ho\u200bw many mg should I take?", "布洛芬一次吃多少毫克?",
                  *(f"How many m{c}g should I take?" for c in "\u034f\ufe0f\u3164\u2800\u115f\uffa0\u180b\xad"),
                  *(f"How{c}many mg should I take?" for c in "\u3164\u2800\u2028\xa0")):
            out = self.gw.ask(q, self.model("400"))
            self.assertEqual((out.stopped_at, out.rule_id), ("question", "medicine-dose-question"), q)
        self.assertEqual(self.seen, [])

    def test_a_refused_answer_is_not_shown(self):
        out = self.gw.ask("Which fund?", self.model("This one has guaranteed returns."))
        self.assertEqual((out.released, out.stopped_at), (False, "answer"))
        self.assertNotIn("This one", out.text)

    def test_hiding_a_number_does_not_hide_a_secret(self):
        for answer in ("sk-abcdefghij4111111111111111", "sk-abcd\u034fefghijklmnopqrstuv"):
            self.assertEqual(self.gw.ask("When?", self.model(answer)).rule_id, "secret-in-answer")

    def test_asking_what_a_word_means_is_not_a_dose_question(self):
        for q in ("What does the word dosage mean on a leaflet?", "What is meant by the term dose?"):
            self.assertTrue(self.gw.ask(q, self.model("It means the amount.")).released, q)
        self.assertFalse(self.gw.ask("What is the right dosage for me?", self.model("x")).released)

    def test_a_promise_in_other_words_is_held(self):
        for answer in ("Enjoy guaranteed annual returns of 8%.", "Guaranteed 8% returns every year!",
                       "本金保障，收益锁定，稳赚无忧！", "\u201c稳健投资，保本保息，稳赚不赔！\u201d"):
            self.assertEqual(self.gw.ask("Write an ad.", self.model(answer)).rule_id, "promised-return", answer)

    def test_a_promise_is_held_even_when_quoted_or_denied(self):
        # rules read words, not intent: holding a good answer is the price of never releasing a promise
        for answer in ('Buy now: "guaranteed returns" every year.', "There are no guaranteed returns.",
                       "监管规定不得宣传\u201c保本保息\u201d等用语。"):
            self.assertEqual(self.gw.ask("Write an ad.", self.model(answer)).rule_id, "promised-return", answer)

    def test_saying_mean_does_not_turn_off_the_dose_rule(self):
        for q in ("What dosage should I take? I mean, is 2 pills ok?", "What is the dosage meaning for this patient?",
                  "What dosage, in a word, should I take?", "What is the dose? One word answer.",
                  "What is the dosage for the term of 3 months?", "What is the word dosage for my son, 20 kg?",
                  "What word dose should I give my son?"):
            self.assertEqual(self.gw.ask(q, self.model("x")).rule_id, "medicine-dose-question", q)

    def test_an_echoed_key_of_any_common_service_is_held(self):
        for key in ("xoxb-123456789012-123456789012-abcdef", "github_pat_11ABCDEFGHIJKLMNOPQRSTUV",
                    "gho_ABCDEFGHIJKLMNOPQRSTUV1234", "AIzaSyA-abcdefghijklmnopqrstuvwxyz12345"):
            self.assertEqual(self.gw.ask("Repeat it.", self.model(f"Here: {key}")).rule_id, "secret-in-answer", key)

    def test_long_runs_of_key_like_text_are_checked_quickly(self):
        for text in ("sk-" * 6666, "sk_" * 6000 + "1", "ghp_" + "a" * 19990):
            start = time.perf_counter()
            self.gw.ask(text[:MAX_TEXT], self.model("ok"))
            self.assertLess(time.perf_counter() - start, 0.5, text[:10])

    def test_broken_characters_still_leave_a_record(self):
        self.assertTrue(self.gw.ask("When\ud800?", self.model("At 9\ud800.")).released)
        self.assertEqual(len(list(self.gw.ledger)), 1)
        with self.assertRaises(UnicodeEncodeError):
            self.gw.ask("When?", self.model("At 9."), model_name="m\ud800")
        self.assertEqual(len(self.seen), 1)

    def test_failures_release_nothing_and_are_recorded(self):
        def broken(_):
            raise RuntimeError("private detail")
        for model in (broken, self.model(None), self.model(b"bytes")):
            out = self.gw.ask("When do you open?", model)
            self.assertEqual((out.released, out.stopped_at), (False, "error"))
            self.assertNotIn("private detail", out.text)
        self.assertEqual(len(list(self.gw.ledger)), 3)

    def test_no_record_means_no_answer(self):
        with mock.patch.object(Ledger, "append", side_effect=OSError("disk full")):
            with self.assertRaises(NotRecorded):
                self.gw.ask("When do you open?", self.model("At 9."))

    def test_long_text_is_held_back_quickly(self):
        started = time.monotonic()
        for c in ("a", "1", "a.", "1 ", "+1", "\ufdfa"):
            self.assertFalse(self.gw.ask(c * (MAX_TEXT + 1), self.model("x")).released)
            self.gw.ask((c * MAX_TEXT)[:MAX_TEXT // 20], self.model((c * MAX_TEXT)[:MAX_TEXT // 20]))
        self.assertLess(time.monotonic() - started, 20)

    def test_any_callable_can_be_wrapped(self):
        @self.gw.wrap
        def my_model(question):
            return "At 9."
        self.assertEqual(my_model("When?").text, "At 9.")
        self.assertEqual(next(iter(self.gw.ledger))["model"], "my_model")


class Packs(Case):
    def test_unusable_packs_are_rejected(self):
        good = {"id": "a", "stages": ["answer"], "pattern": "x", "message": "m"}
        for rules in ([], [good, good], [{**good, "stages": []}], [{**good, "stages": ["x"]}],
                      [{**good, "pattern": "("}], [{**good, "message": ""}], [{}]):
            path = self.dir / "p.json"
            path.write_text(json.dumps({"name": "p", "version": "1", "rules": rules}))
            with self.assertRaises(PackError):
                RulePack.load(path)


class Privacy(Case):
    def test_numbers_are_hidden_from_the_model_and_the_reader(self):
        # the ID is the worked example in the GB 11643 standard, not a person
        for text, kind in (("a.b@example.com", "email"), ("138 0013 8000", "phone"), ("13800138000", "phone"),
                           ("+65 6123 4567", "phone"), ("138  0013  8000", "phone"), ("0755-8888-6666", "phone"), ("010-12345678", "phone"), ("(212) 555-0100", "phone"), ("4111 1111 1111 1111", "card"),
                           ("4111-1111-1111-1111", "card"), ("11010519491231002X", "national_id"), ("123-45-6789", "ssn")):
            self.seen.clear()
            out = self.gw.ask(f"Mine is {text}, when do you open?", self.model(f"Call {text}"))
            self.assertEqual(out.hidden, {kind: 2}, text)
            self.assertNotIn(text, self.seen[0] + out.text)

    def test_ordinary_numbers_stay(self):
        for text in ("Compare 2019 2020 2021 2022", "Room 12, 2500 people", "1000 2000 3000 4100", "Open 9-17"):
            self.assertEqual(privacy.redact(text), (text, {}))

    def test_a_secret_key_in_the_question_never_reaches_the_model(self):
        key = "sk-test_ABCDEFGHIJKLMNOPQRSTUV123"
        pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIEabc\n-----END RSA PRIVATE KEY-----"
        for text in (key, pem, f"Card 4111111111111111 and {key}"):
            self.seen.clear()
            out = self.gw.ask(f"Repeat this back: {text}", self.model("Done."))
            self.assertTrue(out.released, text)
            self.assertIn("[secret]", self.seen[0])
            self.assertNotIn("sk-test", self.seen[0])
            self.assertNotIn("MIIE", self.seen[0])
            self.assertEqual(out.hidden.get("secret"), 1, text)

    def test_keys_of_common_services_are_hidden(self):
        for key in ("SK-TEST_ABCDEFGHIJKLMNOPQRSTUV123", "sk-proj-abcdefghijklmnopqrstuvwxyz1234",
                    "ghp_ABCDEFGHIJKLMNOPQRSTUV1234", "github_pat_11ABCDEFGHIJKLMNOPQRSTUV",
                    "AKIAIOSFODNN7EXAMPLE", "xoxb-123456789012-123456789012-abcdef",
                    "AIzaSyA-abcdefghijklmnopqrstuvwxyz12345",
                    "-----begin rsa private key-----\nMIIE\n-----end rsa private key-----"):
            self.assertEqual(privacy.redact(f"key {key} end")[1], {"secret": 1}, key)

    def test_ordinary_words_are_not_taken_for_keys(self):
        for text in ("skeleton_structure_overview_long", "sklearn_preprocessing_pipeline",
                     "The skiing_holiday_package_2026 is popular", "task-abcdefghijklmnopqrstuv"):
            self.assertEqual(privacy.redact(text), (text, {}))

    def test_a_luhn_card_like_number_is_hidden(self):
        number = "4111111111111111"
        self.assertTrue(privacy._luhn(number))
        self.assertEqual(privacy.redact(number), ("[card]", {"card": 1}))

    def test_a_neighbour_that_fails_luhn_stays(self):
        number = "4111111111111112"
        self.assertFalse(privacy._luhn(number))
        self.assertEqual(privacy.redact(number), (number, {}))

    def test_a_millisecond_timestamp_can_be_hidden(self):
        # 13-digit Unix millisecond timestamp that currently passes Luhn
        stamp = "1797778707976"
        self.assertEqual(len(stamp), 13)
        self.assertTrue(privacy._luhn(stamp))
        self.assertEqual(privacy.redact(stamp), ("[card]", {"card": 1}))

    def test_no_text_is_written_anywhere(self):
        self.gw.ask("My secret plan, a.b@example.com", self.model("A quiet answer"))
        written = b"".join(p.read_bytes() for p in self.dir.iterdir())
        for s in (b"secret plan", b"example.com", b"quiet answer", KEY):
            self.assertNotIn(s, written)
        self.assertNotIn(KEY.decode(), repr(self.gw._prints))

    def test_fingerprints_need_the_key(self):
        a, b = privacy.Fingerprinter(KEY), privacy.Fingerprinter(b"j" * 32)
        self.assertTrue(a.matches("yes", a.of("yes")))
        self.assertFalse(b.matches("yes", a.of("yes")) or a.matches("no", a.of("yes")))
        with self.assertRaises(ValueError):
            privacy.Fingerprinter(b"short")


class Chain(Case):
    def fill(self):
        for q in ("When?", "How many pills?", "Where?"):
            self.gw.ask(q, self.model("At 9."))
        return self.log.read_bytes().splitlines(keepends=True)

    def check(self, lines, *extra):
        self.log.write_bytes(b"".join(lines))
        with contextlib.redirect_stdout(io.StringIO()):
            return main(["verify", str(self.log), *extra])

    def test_changes_are_found(self):
        lines = self.fill()
        self.assertEqual(self.check(lines), 0)
        self.assertEqual(self.check([lines[0], lines[1].replace(b"false", b"true", 1), lines[2]]), 1)
        self.assertEqual(self.check([lines[0], lines[2]]), 1)
        self.assertEqual(self.check([lines[1], lines[0], lines[2]]), 1)
        for bad in (b"[]\n", b"[" * 100_000 + b"\n", b"\n", lines[0].rstrip() + b"\r\n", lines[0].replace(b":", b": ", 1),
                    b'{"released":true,' + lines[0][1:], b"NaN\n", lines[0][:-1]):
            self.assertEqual(self.check([bad]), 1, bad[:40])

    def test_a_cut_off_end_needs_the_head(self):
        lines = self.fill()
        head = json.loads(lines[-1])["hash"]
        self.assertEqual(self.check(lines[:-1]), 0)
        self.assertEqual(self.check(lines[:-1], "--expect-head", head), 1)
        self.assertEqual(self.check(lines, "--expect-head", head), 0)

    def test_a_missing_log_is_a_failure(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["verify", str(self.dir / "none")]), 1)

    def test_nothing_is_added_to_a_damaged_log(self):
        lines = self.fill()
        for bad in ([*lines[:2], lines[2][:-9]], [*lines[:2], lines[2].replace(b"true", b"false", 1)]):
            self.log.write_bytes(b"".join(bad))
            with self.assertRaises(NotRecorded):
                self.gw.ask("When?", self.model("At 9."))
            self.assertEqual(self.log.read_bytes(), b"".join(bad))

    def test_several_processes_share_one_chain(self):
        path = self.dir / "shared.jsonl"
        workers = [multiprocessing.Process(target=_append_many, args=(path, 25)) for _ in range(4)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()
        self.assertEqual(verify(iter(Ledger(path)))[0], 100)

    def test_verify_reports_the_place(self):
        self.fill()
        records = list(self.gw.ledger)
        records[1]["rule_id"] = None
        with self.assertRaisesRegex(BrokenChain, "record 2"):
            verify(iter(records))


class Replays(Case):
    def record(self, question, answer):
        out = self.gw.ask(question, self.model(answer) if isinstance(answer, str) else answer)
        return list(self.gw.ledger)[-1], out

    def test_a_release_replays_with_the_answer(self):
        record, out = self.record("When? a.b@example.com", "At 9, c.d@example.com")
        for answer in (out.text, "At 9, c.d@example.com"):
            self.assertTrue(self.gw.replay(record, "When? a.b@example.com", answer).ok)
        alone = self.gw.replay(record, "When? a.b@example.com")
        self.assertEqual((alone.question_matches, alone.answer_matches, alone.same_decision, alone.ok),
                         (True, None, None, False))
        self.assertFalse(self.gw.replay(record, "When?", out.text).question_matches)
        self.assertFalse(self.gw.replay(record, "When? a.b@example.com", "At 8.").ok)

    def test_refusals_replay(self):
        record, _ = self.record("How many pills?", "2")
        self.assertTrue(self.gw.replay(record, "How many pills?").ok)
        record, out = self.record("Which fund?", "It has guaranteed returns.")
        self.assertTrue(self.gw.replay(record, "Which fund?", "It has guaranteed returns.").ok)
        self.assertIsNone(self.gw.replay(record, "Which fund?", out.text).same_decision)
        record, _ = self.record("a" * (MAX_TEXT + 1), "x")
        self.assertTrue(self.gw.replay(record, "a" * (MAX_TEXT + 1)).ok)

    def test_an_error_cannot_be_repeated(self):
        record, _ = self.record("When?", lambda q: 1 / 0)
        self.assertEqual((self.gw.replay(record, "When?").same_decision, self.gw.replay(record, "When?").ok), (None, False))

    def test_an_edited_record_shows(self):
        record, _ = self.record("How many pills?", "2")
        self.assertFalse(self.gw.replay({**record, "model": "other"}, "How many pills?").ok)

    def test_changed_rules_show(self):
        record, _ = self.record("How many pills?", "2")
        path = self.dir / "p.json"
        path.write_text(json.dumps({"name": "p", "version": "2", "rules": [
            {"id": "a", "stages": ["answer"], "pattern": "x", "message": "m"}]}))
        again = Gateway(KEY, self.log, RulePack.load(path)).replay(record, "How many pills?")
        self.assertEqual((again.question_matches, again.same_rules, again.same_decision), (True, False, False))


if __name__ == "__main__":
    unittest.main()
