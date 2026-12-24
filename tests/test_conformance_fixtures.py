"""Contract tests for the shared conformance fixtures' Cognee environment gating.

Each case runs the real conformance suite in a controlled subprocess with the proof
environment variables stripped, so outcomes do not depend on the caller's shell.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PROOF_ENV_VARS = ("COGNEE_API_BASE", "COGNEE_API_KEY", "MEM0_API_BASE", "MEM0_API_KEY")
COGNEE_PAIRS = (
    "in_memory-to-cognee",
    "sqlite-to-cognee",
    "mem0-to-cognee",
    "cognee-to-in_memory",
    "cognee-to-sqlite",
    "cognee-to-mem0",
    "cognee-to-cognee",
)
MIXED_PAIRS = ("mem0-to-cognee", "cognee-to-mem0")
ROUND_TRIP_TEST = "test_round_trip_preserves_content_scope_and_retrieval"
PLACEHOLDER_KEY = "test-only-not-a-credential"
SUBPROCESS_TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class CaseOutcome:
    name: str
    status: str
    message: str


def _text(element: ET.Element | None) -> str:
    if element is None:
        return ""
    return element.get("message") or element.text or ""


def _parse_report(path: Path) -> list[CaseOutcome]:
    root = ET.parse(path).getroot()
    outcomes: list[CaseOutcome] = []
    for case in root.iter("testcase"):
        name = case.get("name", "")
        if (skipped := case.find("skipped")) is not None:
            outcomes.append(CaseOutcome(name, "skipped", _text(skipped)))
        elif (failed := case.find("failure")) is not None:
            outcomes.append(CaseOutcome(name, "failed", _text(failed)))
        elif (errored := case.find("error")) is not None:
            outcomes.append(CaseOutcome(name, "error", _text(errored)))
        else:
            outcomes.append(CaseOutcome(name, "passed", ""))
    return outcomes


def _run_conformance(
    tmp_path: Path,
    *args: str,
    overrides: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[CaseOutcome]]:
    env = os.environ.copy()
    for var in (*PROOF_ENV_VARS, "PYTEST_ADDOPTS"):
        env.pop(var, None)
    if overrides:
        env.update(overrides)
    report = tmp_path / "report.xml"
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", *args, "-q", "--tb=no", f"--junitxml={report}"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
        check=False,
    )
    assert report.exists(), (
        f"pytest produced no JUnit report:\nstdout:\n{completed.stdout}\n"
        f"stderr:\n{completed.stderr}"
    )
    return completed, _parse_report(report)


MISSING_COGNEE_CASES = [
    pytest.param({}, id="all-proof-vars-unset"),
    pytest.param({"COGNEE_API_BASE": "http://127.0.0.1:9"}, id="only-COGNEE_API_BASE-set"),
    pytest.param({"COGNEE_API_KEY": PLACEHOLDER_KEY}, id="only-COGNEE_API_KEY-set"),
    pytest.param(
        {"COGNEE_API_BASE": "", "COGNEE_API_KEY": PLACEHOLDER_KEY},
        id="COGNEE_API_BASE-empty",
    ),
    pytest.param(
        {"COGNEE_API_BASE": "http://127.0.0.1:9", "COGNEE_API_KEY": ""},
        id="COGNEE_API_KEY-empty",
    ),
]


@pytest.mark.parametrize("overrides", MISSING_COGNEE_CASES)
def test_missing_cognee_settings_skip_every_cognee_case(
    tmp_path: Path, overrides: dict[str, str]
) -> None:
    completed, outcomes = _run_conformance(
        tmp_path, "tests/conformance", "-k", "cognee", overrides=overrides
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr

    names = {outcome.name for outcome in outcomes}
    assert "test_get_returns_the_memory[cognee]" in names
    for pair in COGNEE_PAIRS:
        assert f"{ROUND_TRIP_TEST}[{pair}]" in names, (
            f"missing pair case {pair}; collected {sorted(names)}"
        )

    not_skipped = [outcome for outcome in outcomes if outcome.status != "skipped"]
    assert not not_skipped, f"expected only skips, got {not_skipped}"

    for outcome in outcomes:
        message = outcome.message
        assert "cognee" in message.lower(), f"{outcome.name}: {message!r}"
        assert "COGNEE_API_BASE" in message, f"{outcome.name}: {message!r}"
        assert "COGNEE_API_KEY" in message, f"{outcome.name}: {message!r}"

    mixed_names: set[str] = set()
    for outcome in outcomes:
        pair = next((p for p in MIXED_PAIRS if outcome.name.endswith(f"[{p}]")), None)
        if pair is None:
            continue
        mixed_names.add(outcome.name)
        message = outcome.message
        assert "mem0" in message.lower(), f"{pair}: {message!r}"
        assert "MEM0_API_BASE" in message, f"{pair}: {message!r}"
        assert "MEM0_API_KEY" in message, f"{pair}: {message!r}"
    assert len(mixed_names) == len(MIXED_PAIRS)


def test_configured_but_unreachable_cognee_fails_not_skips(tmp_path: Path) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
        completed, outcomes = _run_conformance(
            tmp_path,
            "tests/conformance/test_required.py::test_get_returns_the_memory[cognee]",
            overrides={
                "COGNEE_API_BASE": f"http://127.0.0.1:{port}",
                "COGNEE_API_KEY": PLACEHOLDER_KEY,
            },
        )
    assert completed.returncode != 0, completed.stdout + completed.stderr
    assert [outcome.name for outcome in outcomes] == ["test_get_returns_the_memory[cognee]"]
    assert outcomes[0].status in {"failed", "error"}, outcomes[0]
