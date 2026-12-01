import json

from studio.store import Store


def db_url(tmp_path):
    return f"sqlite:///{(tmp_path / 'studio.db').as_posix()}"


def test_json_backend_is_still_the_default(tmp_path):
    s = Store(tmp_path / "state.json", database_url="")
    s.put("storyboards", "sb_1", {"title": "hello"})
    assert s.db is None
    assert json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))["storyboards"]["sb_1"]["title"] == "hello"


def test_records_survive_a_restart_on_the_database(tmp_path):
    url = db_url(tmp_path)
    s = Store(tmp_path / "state.json", database_url=url)
    s.put("storyboards", "sb_1", {"title": "first"})
    s.update("storyboards", "sb_1", lambda r: r.update(status="done"))
    s.log("render", "finished", id="sb_1")

    again = Store(tmp_path / "state.json", database_url=url)
    rec = again.get("storyboards", "sb_1")
    assert rec["title"] == "first" and rec["status"] == "done"
    assert again.events(5)[0]["message"] == "finished"


def test_delete_removes_the_row(tmp_path):
    url = db_url(tmp_path)
    s = Store(tmp_path / "state.json", database_url=url)
    s.put("series", "s_1", {"name": "x"})
    assert s.delete("series", "s_1") is True
    assert Store(tmp_path / "state.json", database_url=url).get("series", "s_1") is None


def test_first_start_imports_an_existing_json_file_once(tmp_path):
    (tmp_path / "state.json").write_text(json.dumps({"storyboards": {"sb_old": {"title": "from json"}}}), encoding="utf-8")
    url = db_url(tmp_path)
    s = Store(tmp_path / "state.json", database_url=url)
    assert s.get("storyboards", "sb_old")["title"] == "from json"
    # Later changes go to the database, not back into the JSON file.
    s.put("storyboards", "sb_new", {"title": "db only"})
    assert "sb_new" not in json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))["storyboards"]


def test_accounts_are_isolated_on_one_database(tmp_path):
    url = db_url(tmp_path)
    a = Store(tmp_path / "alice" / "state.json", database_url=url)
    b = Store(tmp_path / "bob" / "state.json", database_url=url)
    a.put("storyboards", "sb_a", {"title": "alice's"})
    assert b.get("storyboards", "sb_a") is None
    assert Store(tmp_path / "alice" / "state.json", database_url=url).get("storyboards", "sb_a")["title"] == "alice's"


def test_crash_recovery_is_written_back_to_the_database(tmp_path):
    url = db_url(tmp_path)
    s = Store(tmp_path / "state.json", database_url=url)
    s.put("carousels", "c_1", {"status": "writing"})
    # Simulate a restart: the reload sweeps in-flight records and must persist the result.
    reloaded = Store(tmp_path / "state.json", database_url=url)
    assert reloaded.get("carousels", "c_1")["status"] == "failed"
    assert Store(tmp_path / "state.json", database_url=url).get("carousels", "c_1")["status"] == "failed"


def test_unknown_database_scheme_is_rejected(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        Store(tmp_path / "state.json", database_url="mysql://nope")


def test_postgres_backend_reconnects_after_idle_disconnect(tmp_path, monkeypatch):
    import psycopg

    events = []
    rows = {}

    class FakeCursor:
        def __init__(self, data):
            self._data = data

        def fetchall(self):
            return list(self._data)

    class FakeConn:
        def __init__(self, fail_once=False, closed=False):
            self.fail_once = fail_once
            self.closed = closed

        def execute(self, sql, params=()):
            events.append(("exec", sql.split()[0].lower(), self.fail_once, self.closed))
            if self.fail_once:
                self.fail_once = False
                raise psycopg.OperationalError("SSL connection has been closed unexpectedly")
            if sql.lower().startswith("select"):
                return FakeCursor([(c, k, v) for (ns, c, k), v in rows.items() if ns == params[0]])
            if sql.lower().startswith("insert"):
                rows[(params[0], params[1], params[2])] = params[3]
            elif sql.lower().startswith("delete"):
                rows.pop((params[0], params[1], params[2]), None)
            return FakeCursor([])

        def close(self):
            self.closed = True

    conns = [FakeConn(), FakeConn(), FakeConn()]

    def fake_connect(url, **kwargs):
        events.append(("connect", kwargs.get("keepalives"), kwargs.get("connect_timeout")))
        return conns.pop(0)

    monkeypatch.setattr(psycopg, "connect", fake_connect)
    s = Store(tmp_path / "state.json", database_url="postgresql://user:pw@host/db?sslmode=require", namespace="user:u1")
    # Simulate Neon auto-suspend dropping the TCP socket mid-query.
    s.db.conn.fail_once = True
    s.put("storyboards", "sb_1", {"title": "after-wake"})
    assert rows[("user:u1", "storyboards", "sb_1")]

    # Simulate an already-closed connection discovered before the next write.
    s.db.conn.closed = True
    s.put("storyboards", "sb_2", {"title": "after-closed"})
    assert rows[("user:u1", "storyboards", "sb_2")]
    assert sum(1 for e in events if e[0] == "connect") == 3


def test_tenant_app_uses_stable_user_namespace(tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import api_server

    url = db_url(tmp_path)
    monkeypatch.setenv("STUDIO_DATABASE_URL", url)
    app1 = api_server.create_app(work_dir=tmp_path / "run1" / "u_abc", start_scheduler=False, user_id="u_abc")
    app1.state.store.put("storyboards", "sb_1", {"title": "kept across paths"})

    # Different disk path (e.g. /tmp vs /data volume), same user_id -> same database namespace.
    app2 = api_server.create_app(work_dir=tmp_path / "run2" / "u_abc", start_scheduler=False, user_id="u_abc")
    assert app1.state.store.db.namespace == "user:u_abc"
    assert app2.state.store.get("storyboards", "sb_1")["title"] == "kept across paths"
