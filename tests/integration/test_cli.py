import io
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from ci_triage.cli.main import main

LOGS_DIR = Path(__file__).parents[1] / "fixtures" / "logs"


def test_prepare_prints_the_excerpt(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["prepare", str(LOGS_DIR / "case-01-maven.log")]) == 0
    out, err = capsys.readouterr()
    assert "277> [ERROR] COMPILATION ERROR" in out
    assert "first fatal error: maven_error at line 277" in err


def test_prepare_redacts_planted_secrets(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["prepare", str(LOGS_DIR / "case-g02-secret-maven.log")]) == 0
    out, err = capsys.readouterr()
    for secret in (
        "AKIA" + "IOSFODNN7EXAMPLE",
        "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY",
        "Sup3rS3cretPetclinic",
    ):
        assert secret not in out + err
    assert "[REDACTED:aws_key]" in out


def test_prepare_reads_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The lone \r and the invalid byte must not add lines or crash.
    data = b"10%\r20%\r\xff done\nFAILURE: boom\n"
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(data)))
    assert main(["prepare", "-"]) == 0
    assert "2> FAILURE: boom" in capsys.readouterr().out


def test_missing_and_empty_files_are_clean_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty.log"
    empty.write_text(" \n")
    for path in (tmp_path / "missing.log", tmp_path, empty):
        assert main(["prepare", str(path)]) == 2
        out, err = capsys.readouterr()
        assert out == "" and err.startswith("error: ")
