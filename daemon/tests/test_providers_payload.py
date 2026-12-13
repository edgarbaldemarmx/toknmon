"""Provider-agnostic payload contract, config parsing and the daemon's
per-provider payload collection (no BLE, no network)."""

import asyncio
import json
from pathlib import Path

from daemon.providers import (
    AUTO, DETECTORS, PROVIDERS, DetectResult, ProviderResult, parse_providers_setting,
    to_payload,
)
import daemon.claude_usage_daemon as mod


def _run(coro):
    return asyncio.run(coro)


# --- to_payload ------------------------------------------------------------

def test_to_payload_maps_bars_in_contract_order():
    res = ProviderResult(id="claude", bars=[("Current", 17, 110), ("Weekly", 73, 860), ("Fable", 1, 860)],
                         extra={"acct": "pro"})
    assert to_payload(res) == {
        "p": "claude", "s": 17, "sr": 110, "w": 73, "wr": 860, "f": 1, "fr": 860, "fl": "Fable",
        "st": "allowed", "acct": "pro", "ok": True,
    }


def test_to_payload_two_bars_has_no_f():
    payload = to_payload(ProviderResult(id="codex", bars=[("5h", 12, 240), ("Weekly", 40, 5000)]))
    assert payload == {"p": "codex", "s": 12, "sr": 240, "w": 40, "wr": 5000, "st": "allowed", "ok": True}


def test_to_payload_maps_bars_by_label_not_position():
    """A weekly-only result must land on w/wr even though it is bars[0]."""
    payload = to_payload(ProviderResult(id="codex", bars=[("Weekly", 18, 5000)]))
    assert payload == {"p": "codex", "w": 18, "wr": 5000, "st": "allowed", "ok": True}
    payload = to_payload(ProviderResult(id="claude", bars=[("Fable", 1, 860)]))
    assert payload == {"p": "claude", "f": 1, "fr": 860, "fl": "Fable", "st": "allowed", "ok": True}
    payload = to_payload(ProviderResult(id="kimi", bars=[("5h", 3, 200)]))
    assert payload == {"p": "kimi", "s": 3, "sr": 200, "st": "allowed", "ok": True}


def test_to_payload_model_label_is_short_ascii():
    """fl fits the firmware's 12-byte label buffer: printable ASCII only,
    whitespace collapsed, at most 11 characters."""
    payload = to_payload(ProviderResult(id="claude", bars=[("Opus 5 \u00b7  extended thinking", 9, 600)]))
    assert payload["fl"] == "Opus 5 exte"
    assert payload["f"] == 9 and payload["fr"] == 600


def test_to_payload_model_label_without_ascii_is_omitted():
    payload = to_payload(ProviderResult(id="claude", bars=[("\u30d5\u30a7\u30a4\u30d6\u30eb", 9, 600)]))
    assert payload == {"p": "claude", "f": 9, "fr": 600, "st": "allowed", "ok": True}


def test_encode_payload_drops_the_model_label_before_overflowing():
    payload = {"p": "claude", "s": 100, "sr": 99999, "f": 100, "fr": 99999, "fl": "Claude Fabl", "ok": True}
    full = json.dumps(payload, separators=(",", ":")).encode()
    assert mod.encode_payload(payload, len(full)) == full
    short = mod.encode_payload(payload, len(full) - 1)
    assert json.loads(short) == {k: v for k, v in payload.items() if k != "fl"}


def test_to_payload_failure_is_minimal():
    assert to_payload(ProviderResult(id="kimi", bars=[], ok=False)) == {"p": "kimi", "ok": False}


def test_to_payload_fits_ble_write_budget():
    res = ProviderResult(id="claude", bars=[("Current", 100, 99999), ("Weekly", 100, 99999), ("Claude Fable 5", 100, 99999)],
                         status="rejected", extra={"acct": "pro"})
    payload = {**to_payload(res), "c": 1, "t": 1791788329, "tf": 24}
    assert len(json.dumps(payload, separators=(",", ":"))) <= mod.DEFAULT_MAX_WRITE


# --- parse_providers_setting ----------------------------------------------

def test_parse_providers_default_is_auto():
    """An absent or empty key means "poll what is installed here" (see
    test_provider_detection.py); the legacy Claude-only default is now the
    auto resolution on a machine where only Claude is logged in."""
    assert parse_providers_setting(None) is AUTO
    assert parse_providers_setting("") is AUTO


def test_parse_providers_splits_lowercases_and_dedupes():
    assert parse_providers_setting("Claude, CODEX ,kimi, codex") == ["claude", "codex", "kimi"]
    assert parse_providers_setting("GROK, claude") == ["grok", "claude"]


def test_parse_providers_ignores_unknown_names():
    logged = []
    assert parse_providers_setting("claude, gemini", log=logged.append) == ["claude"]
    assert any("gemini" in line for line in logged)


def test_parse_providers_all_unknown_falls_back_to_auto():
    assert parse_providers_setting("gemini") is AUTO


def test_registry_has_all_providers_in_auto_order():
    assert list(PROVIDERS) == ["claude", "codex", "kimi", "grok", "zai"]
    assert list(PROVIDERS)[-1] == "zai"


# --- read_providers (config) ----------------------------------------------

def test_read_providers_from_config(tmp_path, monkeypatch):
    cfg = tmp_path / "config"
    cfg.write_text("providers = claude, kimi   # comment\n")
    monkeypatch.setattr(mod, "CONFIG_FILE", cfg)
    assert mod.read_providers() == ["claude", "kimi"]


def test_read_providers_absent_config_is_auto_detected(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", tmp_path / "config")
    monkeypatch.setattr(mod, "_last_auto_resolution", None)
    monkeypatch.setattr(mod, "log", lambda _m: None)
    for pid, ok in (("claude", True), ("codex", False), ("kimi", False), ("grok", False), ("zai", False)):
        monkeypatch.setitem(DETECTORS, pid, lambda ok=ok: DetectResult(ok, "fake"))
    assert mod.read_providers() == ["claude"]


# --- collect_payloads (daemon loop body) ---------------------------------

CLAUDE = {"p": "claude", "s": 17, "sr": 110, "w": 73, "wr": 860, "st": "allowed", "acct": "pro", "ok": True}


def test_collect_claude_only_omits_p_for_backward_compat(monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", Path("/nonexistent/config"))
    payloads = _run(mod.collect_payloads(["claude"], dict(CLAUDE), False, {"b": 1, "m": "hi"}))
    assert payloads == [{"s": 17, "sr": 110, "w": 73, "wr": 860, "st": "allowed", "acct": "pro", "ok": True,
                         "b": 1, "m": "hi"}]


def test_collect_claude_only_dead_token_is_plain_no_data(monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", Path("/nonexistent/config"))
    assert _run(mod.collect_payloads(["claude"], None, True, {"x": 1})) == [{"ok": False, "x": 1}]


def test_collect_claude_transient_failure_sends_nothing_for_claude(monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", Path("/nonexistent/config"))
    assert _run(mod.collect_payloads(["claude"], None, False, {})) == []


def test_collect_multi_provider_keeps_p_and_polls_others_in_order(monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", Path("/nonexistent/config"))

    async def fake_codex():
        return ProviderResult(id="codex", bars=[("5h", 12, 240), ("Weekly", 40, 5000)])

    async def fake_kimi():
        return ProviderResult(id="kimi", bars=[], ok=False)

    monkeypatch.setitem(PROVIDERS, "codex", fake_codex)
    monkeypatch.setitem(PROVIDERS, "kimi", fake_kimi)

    payloads = _run(mod.collect_payloads(["claude", "codex", "kimi"], dict(CLAUDE), False, {"b": 1}))
    assert payloads[0] == {**CLAUDE, "b": 1}          # extras ride only on Claude
    assert payloads[1] == {"p": "codex", "s": 12, "sr": 240, "w": 40, "wr": 5000, "st": "allowed", "ok": True}
    assert payloads[2] == {"p": "kimi", "ok": False}


def test_collect_multi_provider_dead_claude_token_tags_no_data(monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", Path("/nonexistent/config"))
    monkeypatch.setitem(PROVIDERS, "codex", lambda: _ok_codex())
    payloads = _run(mod.collect_payloads(["claude", "codex"], None, True, {}))
    assert payloads[0] == {"p": "claude", "ok": False}
    assert payloads[1]["p"] == "codex"


async def _ok_codex():
    return ProviderResult(id="codex", bars=[("5h", 1, 2), ("Weekly", 3, 4)])


def test_collect_provider_exception_becomes_not_ok(monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", Path("/nonexistent/config"))

    async def boom():
        raise RuntimeError("disk on fire")

    monkeypatch.setitem(PROVIDERS, "codex", boom)
    monkeypatch.setitem(PROVIDERS, "kimi", lambda: _ok_kimi())
    payloads = _run(mod.collect_payloads(["claude", "codex", "kimi"], dict(CLAUDE), False, {}))
    assert payloads[1] == {"p": "codex", "ok": False}
    assert payloads[2]["ok"] is True   # one failing provider never breaks the others


async def _ok_kimi():
    return ProviderResult(id="kimi", bars=[("5h", 3, 200), ("Weekly", 9, 6000)])


def test_collect_other_providers_get_clock_fields(tmp_path, monkeypatch):
    cfg = tmp_path / "config"
    cfg.write_text("clock = 24\n")
    monkeypatch.setattr(mod, "CONFIG_FILE", cfg)
    monkeypatch.setitem(PROVIDERS, "kimi", lambda: _ok_kimi())
    payloads = _run(mod.collect_payloads(["claude", "kimi"], dict(CLAUDE), False, {}))
    assert payloads[1]["tf"] == 24 and "t" in payloads[1]


def test_collect_without_claude_polls_only_listed_providers(monkeypatch):
    monkeypatch.setattr(mod, "CONFIG_FILE", Path("/nonexistent/config"))
    monkeypatch.setitem(PROVIDERS, "kimi", lambda: _ok_kimi())
    payloads = _run(mod.collect_payloads(["kimi"], None, True, {}))
    assert [p["p"] for p in payloads] == ["kimi"]


def test_providers_package_imports_as_script_sibling(monkeypatch):
    """launchd runs daemon/claude_usage_daemon.py as a script, so `providers`
    must also import as a top-level package from the daemon/ directory."""
    import importlib
    import sys

    daemon_dir = str(Path(mod.__file__).parent)
    monkeypatch.syspath_prepend(daemon_dir)
    for name in [n for n in sys.modules if n == "providers" or n.startswith("providers.")]:
        monkeypatch.delitem(sys.modules, name)
    pkg = importlib.import_module("providers")
    assert set(pkg.PROVIDERS) == {"claude", "codex", "kimi", "grok", "zai"}
