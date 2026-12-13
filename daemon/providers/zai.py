"""Z.ai (GLM Coding Plan) provider: ``GET .../api/monitor/usage/quota/limit``.

The endpoint is undocumented. The raw API key goes in ``Authorization`` (no
``Bearer``). The response carries ``data.limits``: entries of type
``CREDIT_LIMIT`` (credit plans) or ``TOKENS_LIMIT`` (older plans) with a
``unit`` (3 = hours, 6 = weeks), a ``number`` of units, ``percentage`` (used
share, 0-100) and an optional ``nextResetTime`` (epoch milliseconds). Unit 3
with ``number`` up to 10 is the five-hour window (``5h``), unit 6 the weekly
one (``Weekly``). ``TIME_LIMIT`` (monthly tool quota) and anything else are
ignored. A window without ``nextResetTime`` reports its full length as the
reset time.

Key sources, first usable hit wins: the ``zai_api_key`` config key, opencode's
SQLite credential store (``${XDG_DATA_HOME:-~/.local/share}/opencode/
opencode.db``, opened read-only for one short read, never written and with no
file created next to it), and
opencode's legacy ``auth.json``. Detection is local only. The key is sent to
the configured usage URL only and never reaches a log or a reason string.

The network is asked at most every ``CACHE_TTL_S`` seconds (a failed fetch is
held as long); between fetches the cached windows are returned with their
reset minutes aged against the current time. There is no automatic fallback to
another host (the mainland-China host is selected with ``zai_usage_url``).
"""

import json
import math
import os
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from .base import DetectResult, ProviderResult, clamp_pct, tilde, window_bar

DEFAULT_USAGE_URL = "https://api.z.ai/api/monitor/usage/quota/limit"
TIMEOUT = 10.0
CACHE_TTL_S = 300
SQLITE_TIMEOUT_S = 1.0
INTEGRATION_IDS = ("zai", "zai-coding-plan")
LIMIT_TYPES = ("CREDIT_LIMIT", "TOKENS_LIMIT")
UNIT_HOURS, UNIT_WEEKS = 3, 6
SHORT_WINDOW_MAX_HOURS = 10
HOUR_MINUTES, WEEK_MINUTES = 60, 10080

# Config accessor injected by the main module (``read_config_value``); same
# hook as kimi.py / grok.py. Default: no config.
read_config: Callable[[str], str | None] = lambda key: None


def _default_log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# Log sink (same line format as the daemon's ``log``); tests capture it.
log: Callable[[str], None] = _default_log
_warned: set[str] = set()


def _warn_once(msg: str) -> None:
    if msg not in _warned:
        _warned.add(msg)
        log(msg)


# --- key lookup ------------------------------------------------------------

def opencode_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".local" / "share"
    return root / "opencode"


def _header_safe(key) -> bool:
    """Printable ASCII without whitespace: usable as an HTTP header value."""
    return (isinstance(key, str) and bool(key)
            and all(0x21 <= ord(c) <= 0x7e for c in key))


def _entry_key(entry) -> str | None:
    """The ``key`` of a ``{"type":"api","key":"..."}`` object, without
    surrounding whitespace (as the config key is read), or None."""
    if isinstance(entry, dict) and isinstance(entry.get("key"), str):
        return entry["key"].strip() or None
    return None


def _query_sqlite(uri: str) -> list[str]:
    conn = sqlite3.connect(uri, uri=True, timeout=SQLITE_TIMEOUT_S)
    try:
        rows = conn.execute(
            "SELECT integration_id, value FROM credential "
            "WHERE active = 1 AND integration_id IN (?, ?)",
            INTEGRATION_IDS).fetchall()
    finally:
        conn.close()
    # ``zai`` first, then ``zai-coding-plan``.
    rows.sort(key=lambda r: INTEGRATION_IDS.index(r[0]))
    keys = []
    for _integration, value in rows:
        try:
            key = _entry_key(json.loads(value))
        except (TypeError, ValueError):
            continue
        if key is not None:
            keys.append(key)
    return keys


def _sqlite_key() -> str | None:
    """First active Z.ai credential in opencode's database, read-only. Any
    failure (missing, locked, not a database, unexpected schema) means no key
    from this source."""
    path = opencode_dir() / "opencode.db"
    try:
        if not path.is_file():
            return None
        base = path.resolve().as_uri()
    except OSError:
        return None
    # opencode keeps the database in WAL mode. A plain read-only connection
    # needs the -wal/-shm files and would create them when they are absent, so
    # a database at rest (no write-ahead log on disk) is read as an immutable
    # file instead, which touches nothing. While opencode has it open the log
    # and its -shm index both exist and the log may hold the newest rows, so
    # that case reads through it. A log left behind without its index (opencode
    # was killed) is not read: recovering it would create the index, so the
    # database file alone is used until opencode opens it again.
    try:
        wal, shm = Path(str(path) + "-wal"), Path(str(path) + "-shm")
        live = wal.is_file() and wal.stat().st_size > 0 and shm.is_file()
    except OSError:
        live = False
    modes = ("mode=ro", "mode=ro&immutable=1") if live else ("mode=ro&immutable=1",)
    for query in modes:
        try:
            keys = _query_sqlite(f"{base}?{query}")
        except (sqlite3.Error, OSError, ValueError):
            continue
        return keys[0] if keys else None
    return None


def _authjson_key() -> str | None:
    path = opencode_dir() / "auth.json"
    try:
        blob = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(blob, dict):
        return None
    for integration in INTEGRATION_IDS:
        key = _entry_key(blob.get(integration))
        if key is not None:
            return key
    return None


def find_key() -> tuple[str, str] | None:
    """``(key, source label)`` from the first source with a usable key. A key
    that cannot be an HTTP header value is skipped (logged once, key-free)."""
    sources = (
        ("the ToknMon config", lambda: (read_config("zai_api_key") or "").strip() or None),
        (f"opencode ({tilde(opencode_dir() / 'opencode.db')})", _sqlite_key),
        (f"opencode ({tilde(opencode_dir() / 'auth.json')})", _authjson_key),
    )
    for label, reader in sources:
        try:
            key = reader()
        except Exception:  # a broken source never takes the provider down
            key = None
        if key is None:
            continue
        if not _header_safe(key):
            _warn_once(f"Z.ai: the API key from {label} is not usable "
                       "(it must be printable ASCII without spaces); ignoring it")
            continue
        return key, label
    return None


def detect() -> DetectResult:
    """Available when a usable Z.ai API key can be found locally. Never
    touches the network."""
    found = find_key()
    if found is not None:
        return DetectResult(True, f"Z.ai API key found ({found[1]})")
    return DetectResult(False, "Z.ai API key not found: set zai_api_key in the ToknMon config "
                               "(~/.config/toknmon/config), or sign in to Z.ai in opencode "
                               f"({tilde(opencode_dir() / 'opencode.db')}).")


def usage_url() -> str:
    configured = (read_config("zai_usage_url") or "").strip()
    if not configured:
        return DEFAULT_USAGE_URL
    if configured.lower().startswith("https://"):
        return configured
    _warn_once("Z.ai: zai_usage_url must start with https://; using the default URL")
    return DEFAULT_USAGE_URL


# --- parsing ---------------------------------------------------------------

# One parsed window: (label, percentage, reset epoch seconds or None, full
# window length in minutes). Kept raw so cached windows can be aged.
Window = tuple[str, float, float | None, int]


def _num(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def parse_limits(body) -> list[Window] | None:
    """Windows from a response body, or None when the body is not a successful
    quota response with a usable ``limits`` list."""
    if not isinstance(body, dict) or body.get("success") is not True:
        return None
    data = body.get("data")
    limits = data.get("limits") if isinstance(data, dict) else None
    if not isinstance(limits, list):
        return None
    windows: list[Window] = []
    seen: set[str] = set()
    for item in limits:
        if not isinstance(item, dict) or item.get("type") not in LIMIT_TYPES:
            continue
        unit, number, pct = _num(item.get("unit")), _num(item.get("number")), _num(item.get("percentage"))
        if unit is None or number is None or pct is None or number <= 0:
            continue
        if unit == UNIT_HOURS and number <= SHORT_WINDOW_MAX_HOURS:
            label, full = "5h", int(number * HOUR_MINUTES)
        elif unit == UNIT_WEEKS:
            label, full = "Weekly", int(number * WEEK_MINUTES)
        else:
            continue
        if label in seen:
            continue
        seen.add(label)
        reset_ms = _num(item.get("nextResetTime"))
        windows.append((label, pct, reset_ms / 1000.0 if reset_ms is not None else None, full))
    return windows or None


def _result(windows: list[Window], now: float) -> ProviderResult:
    bars = []
    for label, pct, reset_epoch, full in windows:
        if reset_epoch is None:
            bars.append((label, clamp_pct(pct), full))
        else:
            bars.append(window_bar(label, pct, reset_epoch, now))
    return ProviderResult(id="zai", bars=bars)


# --- fetch + cache ---------------------------------------------------------

def _empty_cache() -> dict:
    # ``at``: epoch of the last fetch (success or failure); ``windows``: parsed
    # windows or None after a failure (``error`` then holds the log-safe
    # reason); ``ident``: (url, key) the entry belongs to, so a changed key or
    # URL is fetched at once.
    return {"at": None, "windows": None, "error": None, "ident": None}


_cache: dict = _empty_cache()


def _fail(reason: str) -> ProviderResult:
    return ProviderResult(id="zai", bars=[], ok=False, extra={"reason": reason})


async def _fetch(client: httpx.AsyncClient, url: str, key: str) -> list[Window]:
    """Parsed windows; raises ``ValueError`` with a key-free reason."""
    headers = {"Authorization": key, "Accept-Language": "en-US,en",
               "Content-Type": "application/json"}
    try:
        resp = await client.get(url, headers=headers, follow_redirects=False)
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise ValueError(f"request failed ({type(e).__name__})") from None
    if resp.status_code != 200:
        raise ValueError(f"HTTP {resp.status_code}")
    try:
        body = resp.json()
    except ValueError:
        raise ValueError("invalid JSON") from None
    windows = parse_limits(body)
    if windows is None:
        raise ValueError("no usable quota data in the response")
    return windows


async def poll(client: httpx.AsyncClient | None = None, now: float | None = None) -> ProviderResult:
    """Z.ai usage. Any failure (no key, HTTP or network error, a response
    without usable windows) yields ``ok=False``; the failure is logged once
    and never contains the key. A failed fetch is not served from older data:
    the other providers keep no stale bound either."""
    now = time.time() if now is None else now
    found = find_key()
    if found is None:
        return _fail("no API key")
    key = found[0]
    url = usage_url()
    cache = _cache
    ident = (url, key)
    if cache["at"] is None or cache["ident"] != ident or now - cache["at"] >= CACHE_TTL_S:
        own_client = client is None
        client = client or httpx.AsyncClient(timeout=TIMEOUT)
        try:
            cache["windows"], cache["error"] = await _fetch(client, url, key), None
        except ValueError as e:
            cache["windows"], cache["error"] = None, str(e)
            _warn_once(f"Z.ai: usage unavailable ({e})")
        finally:
            if own_client:
                await client.aclose()
        cache["at"], cache["ident"] = now, ident
    if cache["windows"] is None:
        return _fail(cache["error"] or "unavailable")
    return _result(cache["windows"], now)
