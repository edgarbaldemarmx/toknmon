"""Z.ai provider: GET .../api/monitor/usage/quota/limit with the raw key from
the ToknMon config, opencode's SQLite store or opencode's legacy auth.json.

Every request goes through ``httpx.MockTransport``; keys are fake and the real
home directory is never read.
"""

import asyncio
import json
import sqlite3
from pathlib import Path

import httpx
import pytest

from daemon.providers import DETECTORS, PROVIDERS, ProviderResult, to_payload, zai

FIXTURES = Path(__file__).parent / "fixtures"
QUOTA = json.loads((FIXTURES / "zai_quota.json").read_text())
LEGACY = json.loads((FIXTURES / "zai_quota_legacy.json").read_text())
KEY = "test-key-000"
URL = "https://api.z.ai/api/monitor/usage/quota/limit"
RESET_MS = 1797376105999
NOW = RESET_MS / 1000.0 - 3000 * 60       # 3000 minutes before the weekly reset


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """No real home, no config, empty cache, captured log."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(zai, "read_config", lambda key: None)
    monkeypatch.setattr(zai, "_cache", zai._empty_cache())
    monkeypatch.setattr(zai, "_warned", set())
    lines: list[str] = []
    monkeypatch.setattr(zai, "log", lines.append)
    return lines


def _config(monkeypatch, **values):
    monkeypatch.setattr(zai, "read_config", lambda key: values.get(key))


def _opencode_dir(tmp_path: Path) -> Path:
    d = tmp_path / "data" / "opencode"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _make_db(tmp_path: Path, rows: list[tuple]) -> Path:
    path = _opencode_dir(tmp_path) / "opencode.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE credential (id TEXT, integration_id TEXT, label TEXT, value TEXT, "
                 "connector_id TEXT, method_id TEXT, active INTEGER, time_created INTEGER, "
                 "time_updated INTEGER)")
    for i, (integration, value, active) in enumerate(rows):
        conn.execute("INSERT INTO credential VALUES (?,?,?,?,?,?,?,?,?)",
                     (f"c{i}", integration, "", value, "", "", active, i, i))
    conn.commit()
    conn.close()
    return path


def _api(key: str) -> str:
    return json.dumps({"type": "api", "key": key})


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _ok_handler(seen: list, body=QUOTA):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=body)
    return handler


# --- registry ----------------------------------------------------------------

def test_registry_ends_with_zai():
    assert list(PROVIDERS)[-1] == "zai" and list(DETECTORS)[-1] == "zai"


# --- request + parsing (S1) ----------------------------------------------------

def test_poll_requests_the_usage_url_with_the_raw_key_and_maps_both_windows(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    seen: list[httpx.Request] = []
    res = _run(zai.poll(client=_client(_ok_handler(seen)), now=NOW))
    assert len(seen) == 1
    req = seen[0]
    assert req.method == "GET" and str(req.url) == URL
    assert req.headers["authorization"] == KEY
    assert req.headers["accept-language"] == "en-US,en"
    assert req.headers["content-type"] == "application/json"
    # 5h has no nextResetTime: full window length; weekly resets in 3000 min.
    assert res.ok and res.bars == [("5h", 0, 300), ("Weekly", 0, 3000)]
    assert to_payload(res) == {"p": "zai", "s": 0, "sr": 300, "w": 0, "wr": 3000,
                               "st": "allowed", "ok": True}


def test_poll_reads_used_percentage_and_reset_time(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    body = json.loads(json.dumps(QUOTA))
    body["data"]["limits"][0].update(percentage=42.4, nextResetTime=int((NOW + 90 * 60) * 1000))
    body["data"]["limits"][1]["percentage"] = 100
    res = _run(zai.poll(client=_client(_ok_handler([], body)), now=NOW))
    assert res.bars == [("5h", 42, 90), ("Weekly", 100, 3000)]


def test_legacy_tokens_limit_is_read_and_time_limit_ignored(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    res = _run(zai.poll(client=_client(_ok_handler([], LEGACY)), now=1797300000 - 60 * 60))
    assert res.ok and res.bars == [("5h", 42, 60)]
    assert "w" not in to_payload(res)


def test_unit_6_number_2_is_a_two_week_window_and_unknown_units_are_ignored(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    body = {"success": True, "data": {"limits": [
        {"type": "CREDIT_LIMIT", "unit": 6, "number": 2, "percentage": 7},
        {"type": "CREDIT_LIMIT", "unit": 3, "number": 24, "percentage": 9},
        {"type": "CREDIT_LIMIT", "unit": 1, "number": 5, "percentage": 9}]}}
    res = _run(zai.poll(client=_client(_ok_handler([], body)), now=NOW))
    assert res.bars == [("Weekly", 7, 2 * 10080)]


def test_first_entry_wins_and_non_finite_percentage_is_skipped(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    body = {"success": True, "data": {"limits": [
        {"type": "CREDIT_LIMIT", "unit": 3, "number": 5, "percentage": float("nan")},
        {"type": "CREDIT_LIMIT", "unit": 3, "number": 5, "percentage": 11},
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 99}]}}
    handler = lambda request: httpx.Response(
        200, content=json.dumps(body).encode(), headers={"content-type": "application/json"})
    res = _run(zai.poll(client=_client(handler), now=NOW))
    assert res.bars == [("5h", 11, 300)]


def test_no_usable_window_is_not_ok(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    body = {"success": True, "data": {"limits": [{"type": "TIME_LIMIT", "unit": 5, "number": 1,
                                                  "percentage": 3}]}}
    res = _run(zai.poll(client=_client(_ok_handler([], body)), now=NOW))
    assert not res.ok and to_payload(res) == {"p": "zai", "ok": False}


def test_http_401_and_success_false_report_no_data_and_log_once_without_the_key(
        monkeypatch, isolated):
    _config(monkeypatch, zai_api_key=KEY)
    res = _run(zai.poll(client=_client(lambda r: httpx.Response(401, json={})), now=NOW))
    assert not res.ok and res.extra["reason"] == "HTTP 401"
    monkeypatch.setattr(zai, "_cache", zai._empty_cache())
    bad = {"code": 1001, "msg": "bad token", "success": False}
    res = _run(zai.poll(client=_client(_ok_handler([], bad)), now=NOW))
    assert not res.ok
    assert len(isolated) == 2 and all(KEY not in line for line in isolated)
    monkeypatch.setattr(zai, "_cache", zai._empty_cache())
    _run(zai.poll(client=_client(_ok_handler([], bad)), now=NOW))
    assert len(isolated) == 2                      # same reason: logged once


def test_network_error_never_logs_the_key(monkeypatch, isolated):
    _config(monkeypatch, zai_api_key=KEY)

    def boom(request):
        raise httpx.ConnectError(f"cannot reach {request.headers['authorization']}")

    res = _run(zai.poll(client=_client(boom), now=NOW))
    assert not res.ok
    assert isolated and all(KEY not in line for line in isolated)
    assert KEY not in repr(res)


def test_usage_url_override_must_be_https(monkeypatch, isolated):
    _config(monkeypatch, zai_api_key=KEY, zai_usage_url="https://open.bigmodel.cn/x/limit")
    seen: list[httpx.Request] = []
    _run(zai.poll(client=_client(_ok_handler(seen)), now=NOW))
    assert str(seen[0].url) == "https://open.bigmodel.cn/x/limit"

    monkeypatch.setattr(zai, "_cache", zai._empty_cache())
    _config(monkeypatch, zai_api_key=KEY, zai_usage_url="http://evil.example/limit")
    seen.clear()
    _run(zai.poll(client=_client(_ok_handler(seen)), now=NOW))
    assert str(seen[0].url) == URL
    assert len(isolated) == 1 and "https://" in isolated[0]


def test_redirects_are_not_followed(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(302, headers={"location": "https://other.example/x"})

    res = _run(zai.poll(client=_client(handler), now=NOW))
    assert not res.ok and len(seen) == 1


# --- cache ---------------------------------------------------------------------

def test_network_is_asked_every_five_minutes_and_reset_minutes_age(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    seen: list[httpx.Request] = []
    client = _client(_ok_handler(seen))
    first = _run(zai.poll(client=client, now=NOW))
    later = _run(zai.poll(client=client, now=NOW + 299))
    assert len(seen) == 1
    assert first.bars[1][2] == 3000 and later.bars[1][2] == 2995   # aged against now
    _run(zai.poll(client=client, now=NOW + 300))
    assert len(seen) == 2


def test_failed_fetch_after_success_reports_no_data_and_is_held_five_minutes(monkeypatch):
    _config(monkeypatch, zai_api_key=KEY)
    state = {"fail": False, "n": 0}

    def handler(request):
        state["n"] += 1
        return httpx.Response(500) if state["fail"] else httpx.Response(200, json=QUOTA)

    client = _client(handler)
    assert _run(zai.poll(client=client, now=NOW)).ok
    state["fail"] = True
    assert not _run(zai.poll(client=client, now=NOW + 300)).ok
    assert not _run(zai.poll(client=client, now=NOW + 360)).ok
    assert state["n"] == 2


def test_no_key_makes_no_request_and_reports_no_data():
    def handler(request):
        raise AssertionError("no request without a key")

    res = _run(zai.poll(client=_client(handler), now=NOW))
    assert not res.ok and res.extra["reason"] == "no API key"


# --- key lookup (S2, S3) -------------------------------------------------------

def test_key_precedence_config_then_sqlite_then_auth_json(tmp_path, monkeypatch):
    _make_db(tmp_path, [("zai", _api("sqlite-key-1"), 1)])
    (_opencode_dir(tmp_path) / "auth.json").write_text(json.dumps({"zai": {"type": "api", "key": "auth-key-1"}}))
    assert zai.find_key()[0] == "sqlite-key-1"
    _config(monkeypatch, zai_api_key="config-key-1")
    assert zai.find_key()[0] == "config-key-1"
    _config(monkeypatch)
    (_opencode_dir(tmp_path) / "opencode.db").unlink()
    assert zai.find_key()[0] == "auth-key-1"


def test_sqlite_accepts_zai_coding_plan_and_skips_inactive_and_malformed_rows(tmp_path):
    _make_db(tmp_path, [("zai", _api("inactive-key"), 0),
                        ("zai", "not json", 1),
                        ("zai", json.dumps({"type": "api", "key": ""}), 1),
                        ("openai", _api("other-provider-key"), 1),
                        ("zai-coding-plan", _api("plan-key-1"), 1)])
    assert zai.find_key()[0] == "plan-key-1"


def test_inactive_row_alone_is_no_key(tmp_path):
    _make_db(tmp_path, [("zai", _api("inactive-key"), 0)])
    assert zai.find_key() is None


def test_missing_corrupt_and_schemaless_databases_are_no_key(tmp_path):
    assert zai.find_key() is None                                  # missing
    path = _opencode_dir(tmp_path) / "opencode.db"
    path.write_bytes(b"this is not a database" * 50)
    assert zai.find_key() is None                                  # corrupt
    path.unlink()
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE other (x)")
    conn.commit()
    conn.close()
    assert zai.find_key() is None                                  # no credential table


def test_locked_database_does_not_raise_and_is_never_written(tmp_path):
    path = _make_db(tmp_path, [("zai", _api("sqlite-key-1"), 1)])
    before = path.read_bytes()
    locker = sqlite3.connect(path, isolation_level=None)
    locker.execute("BEGIN EXCLUSIVE")
    try:
        found = zai.find_key()
        assert found is None or found[0] == "sqlite-key-1"          # never an error
    finally:
        locker.execute("ROLLBACK")
        locker.close()
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == ["opencode.db"]   # no -wal/-shm/-journal


def test_read_only_open_creates_no_files_next_to_the_database(tmp_path):
    path = _make_db(tmp_path, [("zai", _api("sqlite-key-1"), 1)])
    assert zai.find_key()[0] == "sqlite-key-1"
    assert sorted(p.name for p in path.parent.iterdir()) == ["opencode.db"]


def test_xdg_data_home_is_honoured(tmp_path, monkeypatch):
    other = tmp_path / "elsewhere"
    monkeypatch.setenv("XDG_DATA_HOME", str(other))
    (other / "opencode").mkdir(parents=True)
    (other / "opencode" / "auth.json").write_text(json.dumps({"zai-coding-plan": {"key": "xdg-key-1"}}))
    assert zai.find_key()[0] == "xdg-key-1"


def test_default_data_dir_is_under_home_local_share(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_DATA_HOME")
    d = Path.home() / ".local" / "share" / "opencode"
    d.mkdir(parents=True)
    (d / "auth.json").write_text(json.dumps({"zai": {"type": "api", "key": "home-key-1"}}))
    assert zai.find_key()[0] == "home-key-1"


# --- key hygiene ---------------------------------------------------------------

@pytest.mark.parametrize("bad", ["clé-000-ñ", "with space", "tab\there", "new\nline"])
def test_unusable_key_is_never_sent_and_never_logged(monkeypatch, isolated, bad):
    _config(monkeypatch, zai_api_key=bad)

    def handler(request):
        raise AssertionError("no request with an unusable key")

    res = _run(zai.poll(client=_client(handler), now=NOW))
    assert not res.ok
    assert zai.detect().available is False
    assert isolated and all(bad not in line and bad.strip() not in line for line in isolated)
    assert bad not in zai.detect().reason and bad not in repr(res)


def test_unusable_config_key_falls_through_to_the_next_source(tmp_path, monkeypatch):
    _config(monkeypatch, zai_api_key="ключ-000")
    _make_db(tmp_path, [("zai", _api("sqlite-key-1"), 1)])
    assert zai.find_key()[0] == "sqlite-key-1"


# --- detection -------------------------------------------------------------------

def test_detect_is_network_free_and_names_where_the_key_comes_from(tmp_path, monkeypatch):
    res = zai.detect()
    assert not res.available
    assert "zai_api_key" in res.reason and "opencode" in res.reason
    _config(monkeypatch, zai_api_key=KEY)
    res = zai.detect()
    assert res.available and "config" in res.reason and KEY not in res.reason
    _config(monkeypatch)
    _make_db(tmp_path, [("zai", _api(KEY), 1)])
    res = zai.detect()
    assert res.available and "opencode" in res.reason and KEY not in res.reason


def test_detect_reason_renders_paths_with_tilde(monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
    assert "~/.local/share/opencode/opencode.db" in zai.detect().reason


# --- opencode's database in WAL mode (how opencode 2.x keeps it) ----------------

def _make_wal_db(tmp_path: Path) -> tuple[Path, sqlite3.Connection]:
    """An empty WAL-mode credential store plus the connection that wrote it."""
    path = _opencode_dir(tmp_path) / "opencode.db"
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute("CREATE TABLE credential (id TEXT, integration_id TEXT, label TEXT, value TEXT, "
                 "connector_id TEXT, method_id TEXT, active INTEGER, time_created INTEGER, "
                 "time_updated INTEGER)")
    return path, conn


def test_wal_database_at_rest_is_read_without_creating_wal_or_shm_files(tmp_path):
    path, conn = _make_wal_db(tmp_path)
    conn.execute("INSERT INTO credential VALUES ('c0','zai','',?,'','',1,0,0)", (_api("wal-key-1"),))
    conn.close()                                   # checkpoints and removes -wal / -shm
    assert sorted(p.name for p in path.parent.iterdir()) == ["opencode.db"]
    before = path.read_bytes()
    assert zai.find_key()[0] == "wal-key-1"
    assert sorted(p.name for p in path.parent.iterdir()) == ["opencode.db"]
    assert path.read_bytes() == before


def test_wal_database_in_use_yields_the_row_that_is_still_in_the_wal(tmp_path):
    path, conn = _make_wal_db(tmp_path)
    try:
        conn.execute("INSERT INTO credential VALUES ('c0','zai','',?,'','',1,0,0)", (_api("wal-key-2"),))
        assert (path.parent / "opencode.db-wal").stat().st_size > 0     # not checkpointed yet
        names = sorted(p.name for p in path.parent.iterdir())
        assert zai.find_key()[0] == "wal-key-2"
        # the writer (opencode) is not blocked and nothing new appears next to the database
        conn.execute("INSERT INTO credential VALUES ('c1','other','','{}','','',1,1,1)")
        assert sorted(p.name for p in path.parent.iterdir()) == names
    finally:
        conn.close()


def test_malformed_usage_url_reports_no_data_instead_of_raising(monkeypatch, isolated):
    _config(monkeypatch, zai_api_key=KEY, zai_usage_url="https://exa mple.invalid:port/x")
    res = _run(zai.poll(client=httpx.AsyncClient(), now=NOW))
    assert res.ok is False
    assert not any(KEY in line for line in isolated)


def test_stale_wal_without_shm_is_read_without_creating_a_shm_file(tmp_path):
    """After opencode is killed a write-ahead log can stay behind without its
    -shm index. Reading through it would create the index next to opencode's
    database, so the database file alone is read."""
    src = tmp_path / "src"
    src.mkdir()
    conn = sqlite3.connect(src / "opencode.db", isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA wal_autocheckpoint=0")
    conn.execute("CREATE TABLE credential (id TEXT, integration_id TEXT, label TEXT, value TEXT, "
                 "connector_id TEXT, method_id TEXT, active INTEGER, time_created INTEGER, "
                 "time_updated INTEGER)")
    conn.execute("INSERT INTO credential VALUES ('c0','zai','',?,'','',1,0,0)", (_api("wal-key-3"),))
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")              # the row is in the database file
    conn.execute("UPDATE credential SET time_updated = 1")       # and the log is not empty
    target = _opencode_dir(tmp_path)
    try:
        for name in ("opencode.db", "opencode.db-wal"):
            (target / name).write_bytes((src / name).read_bytes())
    finally:
        conn.close()
    assert (target / "opencode.db-wal").stat().st_size > 0
    before = {p.name: p.read_bytes() for p in target.iterdir()}
    assert zai.find_key()[0] == "wal-key-3"
    assert {p.name: p.read_bytes() for p in target.iterdir()} == before


def test_key_from_opencode_with_surrounding_whitespace_is_used_like_the_config_key(tmp_path):
    _make_db(tmp_path, [("zai", _api("  sqlite-key-9\n"), 1)])
    assert zai.find_key()[0] == "sqlite-key-9"
