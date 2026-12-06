from unittest import mock

import pytest
import requests

from vuckfield import sources


@pytest.fixture(autouse=True)
def online(monkeypatch):
    """These tests exercise the download path itself; CI sets VUCKFIELD_OFFLINE=1 for the build."""
    monkeypatch.delenv("VUCKFIELD_OFFLINE", raising=False)


def response(status, retry_after=None, body=b"tif"):
    r = requests.Response()
    r.status_code, r._content = status, body
    if retry_after is not None:
        r.headers["Retry-After"] = retry_after
    return r


def test_rate_limited_download_waits_and_retries(tmp_path):
    waits = []
    replies = iter([response(429, "7"), response(503), response(200)])
    with mock.patch.object(sources.requests, "get", lambda *a, **k: next(replies)):
        out = sources._download("https://example.invalid", {}, tmp_path / "x.tif", sleep=waits.append)
    assert out.read_bytes() == b"tif"
    assert waits == [7.0, 10.0]  # Retry-After honoured, then backoff (5 * 2**1)


def test_gives_up_after_the_retries_with_the_http_error(tmp_path):
    with mock.patch.object(sources.requests, "get", lambda *a, **k: response(429)):
        with pytest.raises(requests.HTTPError, match="429"):
            sources._download("https://example.invalid", {}, tmp_path / "x.tif", sleep=lambda s: None)
    assert not (tmp_path / "x.tif").exists()


def test_client_errors_other_than_429_fail_at_once(tmp_path):
    calls = []

    def get(*a, **k):
        calls.append(1)
        return response(404)
    with mock.patch.object(sources.requests, "get", get):
        with pytest.raises(requests.HTTPError, match="404"):
            sources._download("https://example.invalid", {}, tmp_path / "x.tif", sleep=lambda s: None)
    assert len(calls) == 1
