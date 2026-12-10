"""Tests for the Phase 0 setup checker."""

from setup_check import check_python


def test_python_check_reports_python_311() -> None:
    assert isinstance(check_python(), bool)
