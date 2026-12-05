"""Unit tests for tests/run_e2e_tests.py coverage-gate enforcement (T1)."""

from __future__ import annotations

import pytest

import tests.run_e2e_tests as runner


def test_e2e_runner_rejects_deficient_tiers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing, empty, all-skipped, under-threshold, and unexpected-skip tiers return exit code 1."""
    cases = [
        runner.TierResult(1, "T1", "t1.py", exists=False),
        runner.TierResult(1, "T1", "t1.py", exists=True, expected_min=5, tests_run=0, passed=0),
        runner.TierResult(1, "T1", "t1.py", exists=True, expected_min=5, tests_run=5, passed=0, skipped=5),
        runner.TierResult(1, "T1", "t1.py", exists=True, expected_min=10, tests_run=5, passed=5),
        runner.TierResult(
            1, "T1", "t1.py", exists=True, expected_min=5, allowed_skips=2,
            tests_run=6, passed=5, skipped=1, unexpected_skips=1,
        ),
    ]
    for deficient in cases:
        monkeypatch.setattr(runner, "run_tier", lambda **_: deficient)
        assert runner.main(["--tier", "1"]) == 1


def test_e2e_runner_allows_intentional_skips_when_meeting_threshold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Intentional sparse-FS skips within budget still pass when minimum passed threshold is met."""
    ok_res = runner.TierResult(
        tier_id=1,
        title="T1",
        file_name="t1.py",
        exists=True,
        expected_min=65,
        allowed_skips=4,
        tests_run=70,
        passed=66,
        skipped=4,
        unexpected_skips=0,
    )
    monkeypatch.setattr(runner, "run_tier", lambda **_: ok_res)
    assert runner.main(["--tier", "1"]) == 0
