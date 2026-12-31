import re
from pathlib import Path

import pytest

from ci_triage.processing.preprocess import (
    ErrorKind,
    ExcerptConfig,
    clean_line,
    clean_log,
    find_first_fatal,
    preprocess,
    split_raw_lines,
)

LOGS_DIR = Path(__file__).parents[2] / "fixtures" / "logs"

# (case, log) -> (first error line, kind, substring of that line, termination)
# Line numbers are the raw files' own numbering (as `grep -n` prints them).
REAL_LOGS = {
    ("case-01", "maven.log"): (277, ErrorKind.maven_error, "[ERROR] COMPILATION ERROR", None),
    ("case-01", "gradle.log"): (
        259,
        ErrorKind.javac_error,
        "error: no suitable method found for getPet(String,boolean)",
        None,
    ),
    ("case-02", "gradle.log"): (
        239,
        ErrorKind.javac_error,
        "error: package com.google.common.base does not exist",
        None,
    ),
    ("case-03", "maven.log"): (
        4078,
        ErrorKind.out_of_memory,
        "java.lang.OutOfMemoryError: Java heap space",
        None,
    ),
    ("case-03", "gradle.log"): (
        540,
        ErrorKind.test_failure,
        "PetClinicIntegrationTests > findAll() FAILED",
        (550, ErrorKind.cancelled),
    ),
}
# The detail line the model needs, which must also be inside the excerpt window.
KEY_DETAIL = {
    ("case-01", "maven.log"): (
        279,
        "no suitable method found for getPet(java.lang.String,boolean)",
    ),
    # Surefire's fork summary, kept by the tail.
    ("case-03", "maven.log"): (4489, "[ERROR] java.lang.OutOfMemoryError: Java heap space"),
}

NOISE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{7}Z|\x1b\[|##\[(?:end)?group\]")


def _raw(case: str, log: str) -> str:
    return (LOGS_DIR / f"{case}-{log}").read_text(encoding="utf-8")


# ------------------------------------------------------------------- real logs


@pytest.mark.parametrize(("case", "log"), list(REAL_LOGS))
def test_excerpt_contains_expected_first_error(case: str, log: str) -> None:
    line_no, kind, needle, _ = REAL_LOGS[(case, log)]
    ex = preprocess(_raw(case, log))
    assert ex.first_error is not None
    assert ex.first_error.line.number == line_no
    assert ex.first_error.kind is kind
    assert needle in ex.first_error.line.text
    assert ex.first_error.line in ex.lines
    assert f"{line_no}> " in ex.render()


@pytest.mark.parametrize(("case", "log"), list(KEY_DETAIL))
def test_excerpt_window_includes_key_detail(case: str, log: str) -> None:
    line_no, needle = KEY_DETAIL[(case, log)]
    ex = preprocess(_raw(case, log))
    assert any(line.number == line_no and needle in line.text for line in ex.lines)


def test_case03_gradle_detects_cancellation() -> None:
    ex = preprocess(_raw("case-03", "gradle.log"))
    assert ex.termination is not None
    assert ex.termination.kind is ErrorKind.cancelled
    assert ex.termination.line.number == 550
    assert "The operation was canceled" in ex.termination.line.text
    assert "550! " in ex.render()


@pytest.mark.parametrize(("case", "log"), [k for k in REAL_LOGS if REAL_LOGS[k][3] is None])
def test_no_termination_on_plain_failures(case: str, log: str) -> None:
    assert preprocess(_raw(case, log)).termination is None


@pytest.mark.parametrize(("case", "log"), list(REAL_LOGS))
def test_line_numbers_map_back_to_raw_file(case: str, log: str) -> None:
    raw = _raw(case, log)
    raw_lines = split_raw_lines(raw)
    ex = preprocess(raw)
    # Same count `wc -l` gives, plus one if the file lacks a trailing newline.
    assert ex.total_lines == len(raw_lines) == raw.count("\n") + (not raw.endswith("\n"))
    for line in ex.lines:
        assert clean_line(raw_lines[line.number - 1]) == line.text
    first = ex.first_error
    assert first is not None
    # Cleaning only removes prefixes and trailing whitespace from plain lines.
    assert raw_lines[first.line.number - 1].rstrip().endswith(first.line.text)


@pytest.mark.parametrize(("case", "log"), list(REAL_LOGS))
def test_excerpt_is_clean_and_smaller(case: str, log: str) -> None:
    raw = _raw(case, log)
    ex = preprocess(raw)
    rendered = ex.render()
    assert not NOISE.search(rendered)
    assert "﻿" not in rendered
    assert len(ex.lines) < ex.total_lines
    # Nothing after the job's last ##[error] (post-job cleanup) is kept.
    last_error = max(i for i, t in enumerate(split_raw_lines(raw), 1) if "##[error]" in t)
    assert max(line.number for line in ex.lines) == last_error


def test_large_log_is_cut_hard() -> None:
    ex = preprocess(_raw("case-03", "maven.log"))
    cfg = ExcerptConfig()
    assert ex.total_lines > 4000
    assert len(ex.lines) <= cfg.head + cfg.before + cfg.after + 1 + cfg.tail


# ---------------------------------------------------------------- unit: clean


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-11-08T13:32:30.1826870Z [ERROR] boom", "[ERROR] boom"),
        ("﻿2026-11-07T23:36:20.6181564Z Current runner version", "Current runner version"),
        ("2026-11-08T13:32:22.7340937Z \x1b[36;1m./mvnw -B verify\x1b[0m", "./mvnw -B verify"),
        ("2026-11-08T13:32:22.7340689Z ##[group]Run ./mvnw -B verify", "Run ./mvnw -B verify"),
        ("2026-11-08T13:32:22.7340689Z ##[endgroup]", None),
        ("build (17)\tRun ./gradlew build\t2026-11-08T13:32:36.6Z FAILURE: x", "FAILURE: x"),
        (
            "2026-11-07T23:37:20.8Z 2026-11-07T23:37:20.695Z  WARN 2688",
            "2026-11-07T23:37:20.695Z  WARN 2688",
        ),
        ("no prefix at all\r", "no prefix at all\r".rstrip()),
    ],
)
def test_clean_line(raw: str, expected: str | None) -> None:
    assert clean_line(raw) == expected


def test_split_raw_lines_matches_grep_numbering() -> None:
    assert split_raw_lines("a\r\nb\x0cc\nd\n") == ["a", "b\x0cc", "d"]
    assert split_raw_lines("a\nb") == ["a", "b"]


# --------------------------------------------------------------- unit: detect


def _lines(*texts: str) -> str:
    return "".join(f"2026-11-08T00:00:{i:02d}.0000000Z {t}\n" for i, t in enumerate(texts))


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("[ERROR] Failed to execute goal x", ErrorKind.maven_error),
        ("/src/A.java:12: error: cannot find symbol", ErrorKind.javac_error),
        ("FAILURE: Build failed with an exception.", ErrorKind.gradle_failure),
        ("ATests > b() FAILED", ErrorKind.test_failure),
        ("ATests > Nested > [1] x=1 FAILED", ErrorKind.test_failure),
        ("* What went wrong:", ErrorKind.gradle_failure),
        ("java.lang.OutOfMemoryError: GC overhead limit exceeded", ErrorKind.out_of_memory),
        ("##[error]The operation was canceled.", ErrorKind.cancelled),
        (
            "##[error]The job running on runner X has exceeded the maximum execution time"
            " of 15 minutes.",
            ErrorKind.timeout,
        ),
    ],
)
def test_detects_each_fatal_kind(text: str, kind: ErrorKind) -> None:
    lines, _ = clean_log(_lines("[INFO] ok", text))
    first = find_first_fatal(lines)
    assert first is not None and first.kind is kind and first.line.number == 2


@pytest.mark.parametrize(
    "text",
    [
        "[ERROR] ",  # Maven's blank separator line
        "[INFO] BUILD FAILURE is not a fatal pattern on its own",
        "2026-11-07T23:37:20.695Z ERROR 2688 --- [main] o.s.Foo : spring log line",
        "##[error]Process completed with exit code 1.",
        "-Werror passed to javac",
        "> Task :test FAILED",
        "ATests > b() PASSED",
    ],
)
def test_ignores_non_fatal_lines(text: str) -> None:
    lines, _ = clean_log(_lines(text))
    assert find_first_fatal(lines) is None


def test_first_error_wins_over_later_ones() -> None:
    raw = _lines("start", "/A.java:1: error: x", "FAILURE: Build failed", "OutOfMemoryError")
    ex = preprocess(raw)
    assert ex.first_error is not None and ex.first_error.line.number == 2


def test_no_fatal_error_gives_head_and_tail_only() -> None:
    raw = _lines(*[f"line {i}" for i in range(200)])
    ex = preprocess(raw, ExcerptConfig(head=5, tail=5))
    assert ex.first_error is None and ex.termination is None
    assert [line.number for line in ex.lines] == [1, 2, 3, 4, 5, 196, 197, 198, 199, 200]
    assert "[190 lines omitted]" in ex.render()


# ----------------------------------------------------------- unit: root cause

LONG_CAUSE = "synthetic-long-cause", "maven.log"


def _root_cause(*texts: str) -> str | None:
    cause = preprocess("\n".join(texts)).root_cause
    return cause.text.strip() if cause else None


def test_root_cause_beyond_the_window_is_kept() -> None:
    raw = _raw(*LONG_CAUSE)
    ex = preprocess(raw)
    assert ex.first_error is not None and ex.root_cause is not None
    assert ex.root_cause.text == "Caused by: java.net.ConnectException: Connection refused"
    assert ex.root_cause.number > ex.first_error.line.number + ExcerptConfig().after
    assert f"{ex.root_cause.number}* Caused by: java.net.ConnectException" in ex.render()

    n = ex.root_cause.number
    kept = {line.number for line in ex.lines}
    assert set(range(n, n + 6)) <= kept
    assert n - 1 not in kept and n + 6 not in kept  # 6 extra lines, no more


def test_root_cause_inside_the_window_adds_nothing() -> None:
    raw = "\n".join(
        ["[ERROR] T.a <<< ERROR!", "a.E: x", "\tat a.B", "Caused by: a.F: y", "\tat a.C"]
        + [f"line {i}" for i in range(200)]
    )
    ex = preprocess(raw, ExcerptConfig(head=0, before=0, after=3, tail=0))
    assert ex.root_cause is not None and ex.root_cause.number == 4
    assert [line.number for line in ex.lines] == [1, 2, 3, 4]


@pytest.mark.parametrize(
    ("case", "log", "kept"),
    [
        ("case-01", "maven.log", 94),
        ("case-01", "gradle.log", 99),
        ("case-02", "gradle.log", 100),
        ("case-03", "maven.log", 186),
        ("case-03", "gradle.log", 76),
    ],
)
def test_root_cause_does_not_grow_real_excerpts(case: str, log: str, kept: int) -> None:
    assert len(preprocess(_raw(case, log)).lines) == kept


def test_first_error_marker_wins_over_root_cause() -> None:
    ex = preprocess(_raw("case-03", "maven.log"))
    assert ex.first_error is not None and ex.root_cause == ex.first_error.line
    assert "4078> " in ex.render()


@pytest.mark.parametrize(("case", "log"), [k for k in REAL_LOGS if k[0] != "case-03"])
def test_compile_errors_have_no_root_cause(case: str, log: str) -> None:
    assert preprocess(_raw(case, log)).root_cause is None


@pytest.mark.parametrize(
    "separator",
    [
        ["[INFO] Running B"],
        ["", "[ERROR] B.b <<< ERROR!"],
        ["B > b() FAILED"],
        ["b.E: another trace"],
    ],
)
def test_root_cause_ignores_a_later_failure(separator: list[str]) -> None:
    trace = ["[ERROR] A.a <<< ERROR!", "a.E: x", "\tat a.B", "Caused by: a.F: mine", "\tat a.C"]
    later = ["b.E: x", "\tat b.B", "Caused by: b.F: other", "\tat b.C"]
    assert _root_cause(*trace, *separator, *later) == "Caused by: a.F: mine"


def test_gradle_cause_without_frames_does_not_reach_the_next_test() -> None:
    assert (
        _root_cause(
            "    Caused by: java.lang.OutOfMemoryError at A.java:1",
            "",
            "BTests > b() FAILED",
            "    b.E at B.java:1",
            "        Caused by: b.F at B.java:2",
        )
        == "Caused by: java.lang.OutOfMemoryError at A.java:1"
    )


def test_root_cause_after_a_multi_line_message() -> None:
    assert (
        _root_cause(
            "[ERROR] A.a <<< ERROR!",
            "a.E: x",
            "\tat a.B",
            "Caused by: a.F: first line",
            "",
            "    second line",
            "\tat a.C",
            "\t... 12 common frames omitted",
            "Caused by: a.G: deepest",
        )
        == "Caused by: a.G: deepest"
    )


def test_root_cause_ignores_suppressed_exceptions() -> None:
    head = ["[ERROR] A.a <<< ERROR!", "a.E: x", "\tat a.B"]
    suppressed = ["\tSuppressed: s.E: y", "\t\tat s.B", "\tCaused by: s.F: z", "\t\t... 3 more"]
    assert _root_cause(*head, *suppressed) is None
    own = ["Caused by: a.F: mine", "\tat a.C"]
    assert _root_cause(*head, *suppressed, *own) == "Caused by: a.F: mine"
    assert _root_cause(*head, *own, *suppressed) == "Caused by: a.F: mine"


def test_gradle_short_format_names_the_test_and_its_cause() -> None:
    ex = preprocess(_raw("case-03", "gradle.log"))
    assert ex.root_cause is not None and ex.root_cause.number == 543
    assert "java.lang.OutOfMemoryError" in ex.root_cause.text


def test_gradle_full_format_names_the_test_and_its_cause() -> None:
    ex = preprocess(_raw("generated-test-failure", "gradle.log"))
    assert ex.first_error is not None and ex.root_cause is not None
    assert ex.first_error.kind is ErrorKind.test_failure
    assert ex.first_error.line.text == "OwnerRepositoryTests > shouldFindOwners() FAILED"
    # The deepest cause of this test, not the next test's NullPointerException.
    assert ex.root_cause.text.strip() == "java.net.ConnectException: Connection refused"
    assert ex.root_cause in ex.lines
