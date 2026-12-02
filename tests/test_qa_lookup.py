"""Offline coverage of the required lookup route in the deployment QA gate."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import qa_live


@pytest.mark.parametrize(
    ("result", "passes", "detail"),
    [
        (200, True, "HTTP 200"),
        (404, False, "HTTP 404"),
        (503, False, "HTTP 503"),
        (None, False, "no response"),
        (TimeoutError("fixture timeout"), False, "request failed: TimeoutError"),
    ],
)
def test_lookup_gate(result, passes, detail, monkeypatch):
    page = Mock()
    if isinstance(result, Exception):
        page.request.get.side_effect = result
    elif result is None:
        page.request.get.return_value = None
    else:
        page.request.get.return_value = SimpleNamespace(status=result)

    monkeypatch.setattr(qa_live, "ok", [])
    monkeypatch.setattr(qa_live, "fails", [])
    qa_live._check_lookup_page(page, "http://fixture.invalid")

    page.request.get.assert_called_once_with("http://fixture.invalid/lookup")
    entry = f"/lookup page HTTP200 :: {detail}"
    assert qa_live.ok == ([entry] if passes else [])
    assert qa_live.fails == ([] if passes else [entry])
