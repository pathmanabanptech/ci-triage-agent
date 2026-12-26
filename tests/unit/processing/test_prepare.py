"""The order of clean, redact and cut. Fake secrets are assembled at runtime."""

from ci_triage.processing.prepare import prepare_log
from ci_triage.processing.preprocess import ExcerptConfig, preprocess

TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
KEY_BODY = "MIIEpAIBAAKCAQEA" + "A1b2C3d4E5f6G7h8I9j0"
LABEL = "RSA PRIVATE KEY-----"
KEY = ["-----BEGIN " + LABEL, *[KEY_BODY] * 6, "-----END " + LABEL]
SMALL = ExcerptConfig(head=1, before=3, after=1, tail=1)


def test_private_key_cut_by_the_excerpt_does_not_leak() -> None:
    raw = "\n".join(["start", "x", *KEY, "/A.java:1: error: boom", "end"])
    # The window opens inside the key, so its BEGIN line is not in the excerpt.
    cut = preprocess(raw, SMALL).render()
    assert KEY_BODY in cut and "BEGIN" not in cut

    prepared = prepare_log(raw, SMALL)
    assert KEY_BODY not in prepared.text
    assert "[REDACTED:private_key]" in prepared.text
    assert prepared.redactions == {"private_key": 1}


def test_truncated_key_in_gh_cli_format_does_not_leak() -> None:
    prefix = "build\tRun tests\t2026-11-08T13:32:36.6000000Z "
    raw = "\n".join(prefix + line for line in ["start", *KEY[:-1], "FAILURE: boom"])
    assert KEY_BODY not in prepare_log(raw).text


def test_token_after_a_colour_code_does_not_leak() -> None:
    prepared = prepare_log(f"token \x1b[32m{TOKEN}\x1b[0m\nFAILURE: boom")
    assert TOKEN not in prepared.text
    assert prepared.redactions == {"github_token": 1}


def test_line_numbers_still_match_the_raw_log() -> None:
    raw = "\n".join(["##[group]a", "##[endgroup]", *KEY, "FAILURE: boom"])
    first = prepare_log(raw).excerpt.first_error
    assert first is not None and first.line.number == raw.split("\n").index("FAILURE: boom") + 1


def test_empty_log() -> None:
    assert prepare_log("").text == ""
