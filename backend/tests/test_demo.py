"""Demo visitors (P21.3, ADR-0026): private accounts, short life, small limits."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from app.detectors.types import PiiType
from app.policy.beliefs import InMemoryBeliefStore, prior
from app.services import auth as auth_mod
from app.services import clock
from app.services.retention import run_retention
from tests.api_helpers import Api, api

DEMO = "/api/v1/auth/demo"
ME = "/api/v1/auth/me"
SCANS = "/api/v1/scans"
TEXT = "Patient Rahul Sharma asked Priya to call."


@contextmanager
def demo_api(tmp: Path) -> Iterator[Api]:
    with api(tmp) as a:
        a.c.settings = a.c.settings.model_copy(update={"demo_enabled": True})
        yield a


def start(a: Api) -> str:
    """Start a demo as a new browser; returns its cookie."""
    a.http.cookies.clear()
    r = a.post(DEMO)
    assert r.status_code == 204, r.text
    cookie = a.http.cookies.get("pg_session")
    assert cookie
    return cookie


def test_off_by_default(tmp_path: Path) -> None:
    with api(tmp_path) as a:
        assert a.http.get(DEMO).json() == {"available": False}
        r = a.post(DEMO)
        assert r.status_code == 404 and "set-cookie" not in r.headers
        assert a.c.auth.users.count() == 0


def test_start_logs_in_a_plain_user_with_an_end_time(tmp_path: Path) -> None:
    with demo_api(tmp_path) as a:
        assert a.http.get(DEMO).json() == {"available": True}
        start(a)
        me = a.http.get(ME).json()
        assert me["role"] == "user" and me["email"].endswith("@demo.invalid")
        assert me["demo_ends_at"] > clock.iso(clock.now())
        assert a.http.get("/api/v1/admin/rules").status_code == 403


def test_normal_users_have_no_demo_end(tmp_path: Path) -> None:
    with demo_api(tmp_path) as a:
        a.user("a@x.io")
        assert a.login("a@x.io").get(ME).json()["demo_ends_at"] is None


def test_foreign_origin_cannot_start_a_demo(tmp_path: Path) -> None:
    with demo_api(tmp_path) as a:
        r = a.http.post(DEMO, headers={"Origin": "https://evil.example"})
        assert r.status_code == 400 and a.c.auth.users.count() == 0


def test_visitors_cannot_see_each_others_scans(tmp_path: Path) -> None:
    with demo_api(tmp_path) as a:
        start(a)
        sid = a.post(SCANS, data={"text": TEXT}).json()["id"]
        a.drain()
        assert a.http.get(f"{SCANS}/{sid}").status_code == 200
        start(a)
        assert a.http.get(SCANS).json()["items"] == []
        for path in ("", "/result", "/download"):
            assert a.http.get(f"{SCANS}/{sid}{path}").status_code == 404


def test_visitor_answers_teach_only_that_visitor(tmp_path: Path) -> None:
    with demo_api(tmp_path) as a:
        start(a)
        sid = a.post(SCANS, data={"text": TEXT}).json()["id"]
        a.drain()
        items = a.http.get(f"{SCANS}/{sid}").json()["review"]["items"]
        body = {"answers": [{"index": i["index"], "verdict": "not_pii"} for i in items]}
        assert items and a.post(f"{SCANS}/{sid}/answers", json=body).status_code == 202
        a.drain()
        assert a.http.get(f"{SCANS}/{sid}").json()["status"] == "done"
        p = PiiType.PERSON
        assert a.c.learner.store.get("default", p) == prior(p)
        (mine,) = a.c.visitor_beliefs.values()
        assert mine.get("default", p).precision.mean < prior(p).precision.mean


def test_small_limits(tmp_path: Path) -> None:
    with demo_api(tmp_path) as a:
        start(a)
        r = a.post(SCANS, data={"text": "a" * 5001})
        assert r.status_code == 422 and r.json()["error"]["field"] == "text"
        big = {"file": ("a.txt", b"a" * (1024 * 1024 + 1), "text/plain")}
        assert a.post(SCANS, files=big).status_code == 413
        assert a.post(SCANS, data={"text": "a" * 5000}).status_code == 202


def test_start_is_rate_limited_per_ip(tmp_path: Path) -> None:
    with demo_api(tmp_path) as a:
        for _ in range(5):
            start(a)
        r = a.post(DEMO)
        assert r.status_code == 429 and "retry-after" in r.headers


def test_full_demo_says_busy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth_mod, "MAX_VISITORS", 1)
    with demo_api(tmp_path) as a:
        start(a)
        assert a.post(DEMO).json()["error"]["code"] == "busy"


def test_activity_never_extends_a_demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with demo_api(tmp_path) as a:
        start(a)
        t0 = clock.now()
        monkeypatch.setattr(clock, "now", lambda: t0 + clock.timedelta(minutes=110))
        assert a.http.get(ME).status_code == 200
        monkeypatch.setattr(clock, "now", lambda: t0 + clock.timedelta(minutes=121))
        assert a.http.get(ME).status_code == 401


def test_everything_is_deleted_when_the_demo_ends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with demo_api(tmp_path) as a:
        a.user("a@x.io")
        start(a)
        sid = a.post(SCANS, data={"text": TEXT}).json()["id"]
        a.drain()
        ends = a.http.get(ME).json()["demo_ends_at"]
        assert a.http.get(f"{SCANS}/{sid}").json()["expires_at"] == ends
        a.c.visitor_beliefs[a.http.get(ME).json()["id"]] = InMemoryBeliefStore()
        later = clock.now() + clock.timedelta(hours=2, minutes=1)
        monkeypatch.setattr(clock, "now", lambda: later)
        counts = run_retention(a.c)
        assert counts["scans"] == 1 and counts["visitors"] == 1
        assert sid not in a.c.files.scan_ids() and a.c.visitor_beliefs == {}
        assert a.c.auth.users.visitor_count() == 0
        assert a.c.auth.users.by_email("a@x.io") is not None
