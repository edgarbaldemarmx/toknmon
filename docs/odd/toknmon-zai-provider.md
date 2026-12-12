# ToknMon — Z.ai (GLM Coding Plan) as a fifth provider

Objective: the meter shows the Z.ai coding plan's five-hour and weekly usage on its own page, with its own accent and mascot, without changing anything about the four existing providers. Branch `feat/zai-provider` from `main` `10b713a`; delivery strategy `ask-on-risk` (forecast above 400 authored lines: daemon unit ≈ 450, firmware unit ≈ 350 plus art grids); runners `HTTPS_PROXY=http://127.0.0.1:9 daemon/.venv/bin/python -m pytest daemon/tests -q`, `node --test tools/test/`, the sim tests under `tools/test/shell/`.

## Specs

- **S1** — The daemon reads the plan's usage (L1: "Ahora tengo otra sub de z ai, ya tengo instalado el desktop app y lo configuré también en opencode. Como puedo agregar el metter de uso?"). New provider id `zai`: `GET https://api.z.ai/api/monitor/usage/quota/limit` with the header `Authorization: <api key>` (the raw key, no `Bearer`), cached 5 minutes. The response observed on the user's Max plan (2026-12-12):

  ```json
  {"code":200,"msg":"Operation successful","success":true,"data":{"level":"max","limits":[
    {"type":"CREDIT_LIMIT","unit":3,"number":5,"usage":28000,"currentValue":0,"remaining":28000,"percentage":0},
    {"type":"CREDIT_LIMIT","unit":6,"number":1,"usage":140000,"currentValue":0,"remaining":140000,"percentage":0,"nextResetTime":1797376105999}]}}
  ```

  `unit` 3 is hours (`number` 5 → the five-hour window → bar `5h`), `unit` 6 is weeks (`number` 1 → bar `Weekly`); `percentage` is the used share (0–100); `nextResetTime` is epoch milliseconds and can be absent. Entries of type `CREDIT_LIMIT` and of the older `TOKENS_LIMIT` (plans from before the credit system) are read the same way; `TIME_LIMIT` (the monthly tool quota) and any other type or unit are ignored. A window the response does not carry is omitted from the payload. Assumption (the 5h entry had no `nextResetTime` at 0 % use; behaviour above 0 % is not observed yet): when a window has no `nextResetTime`, its reset is reported as the full window length (300 or 10080 minutes). The endpoint is undocumented; a response that is not HTTP 200 with `success` true and a usable `limits` list makes the provider report no data (`ok: false`) and log the reason once, never with the key.
- **S2** — The key needs no extra setup. Sources, first hit wins: the `zai_api_key` key in the ToknMon config (`~/.config/toknmon/config`); then opencode's stored credential for the integration `zai` (also `zai-coding-plan`): opencode 2.x keeps it in `${XDG_DATA_HOME:-~/.local/share}/opencode/opencode.db`, table `credential`, columns `integration_id`, `active`, `value` (JSON `{"type":"api","key":"…"}`), and older opencode releases in `${XDG_DATA_HOME:-~/.local/share}/opencode/auth.json` as `{"zai": {"type":"api","key":"…"}}`. With `providers = auto` the provider is detected when one of those yields a key, from local files only. The usage host can be changed with a `zai_usage_url` config key (for example the mainland-China host `https://open.bigmodel.cn/api/monitor/usage/quota/limit`); the daemon never falls back to another host by itself.
- **S3** — Nothing existing changes (L2: "Lo de zai no debe chocar o entrar en conflicto con lo que ya tenemos o demás suscripciones").
  - Daemon: `zai` is appended after `grok` in the registry, so the `auto` order and the payloads of Claude, Codex, Kimi and Grok are unchanged; a machine without a Z.ai key polls and sends exactly what it does today. opencode's database is opened read-only, for one short read, and is never written, locked for writing, or left open; a locked, missing or unreadable database means "no key", not an error for the other providers. The key is sent only to the configured usage URL.
  - Firmware: the existing view numbers (0 Claude, 1 Codex, 2 Kimi, 3 Grok, 4 Fable), the pick saved in NVS, the serial `slot N` command, `SIM_SLOT` and the carousel order of the existing pages keep their meaning; Z.ai is view 5 and pages last. A firmware without this change ignores a `zai` packet (`provider_index()` returns -1 → `PARSE_IGNORED`, already the case), so a new daemon with an old board is safe.
- **S4** — The board shows a Z.ai page: weekly figure on top and the regular `CURRENT · 5H` block below (the layout Claude and Kimi use), with Z.ai's accent, name and corner mascot. Splash-mode art follows S5.
- **S5** — Art and mascot are proposed for approval before they are final (L2: "Si, pero proponme su art y mascota también para poder aprobarlos"). Original pixel art in the repo's grid format (`assets/animations/zai.*.txt`), not the Z.ai logo; an accent that is not already used by a provider, the Focus app or the enterprise pace colours.
- **S6** — Installer (`install-mac.sh` provider list), `daemon/config.example`, the menu-bar app's provider list, docs (README, `docs/providers.md`, `docs/install-macos.md`, `docs/troubleshooting.md`, `docs/animations.md`, `docs/media/README.md`, `CLAUDE.md`), CHANGELOG, sim scenario lines and tests follow the "Adding a provider" steps in `docs/providers.md`.

## Tasks

| ID | Specs | Route | Status | Commit |
| --- | --- | --- | --- | --- |
| T1 | S1, S2, S3 (daemon), S6 (installer, config example, menu-bar list, daemon tests) | delegated writer (parallel with T2/T3: independent unit, disjoint files, several hundred lines); parent review added the WAL-safe read and the malformed-URL guard | done | `e0d9673` |
| T2 | S5 proposals: three mascots, three accents, shown to the user | inline | done (artifact "Z.ai Mascot Proposals"; the user picked Zig + lime `C6F26B`) | — |
| T3 | S3 (firmware), S4, sim scenario and test | inline | done | see L5 |
| T4 | S5 final art after the user's pick: `zai.icon`, `zai.idle`, `zai.zip`, `zai.bike` | inline | done | see L5 |
| T5 | S6 docs and CHANGELOG (shared files: the parent writes them) | inline | done | see L5 |
| T6 | independent verification (Risk items 1 saved pick, 2 API key handling, 3 view numbers and payload, 5 installer) | one verifier at the feature's end | pending | — |
| T7 | install on the user's Mac, board check, publish | inline, each step on the user's go | pending | — |

## Log

- **L1** (2026-12-12, user, verbatim): "Ahora tengo otra sub de z ai, ya tengo instalado el desktop app y lo configuré también en opencode. Como puedo agregar el metter de uso?"
- **L1a** Findings (2026-12-12). opencode 2.5.1 lists `Z.AI … stored`; the key is in `opencode.db` (`credential`, `integration_id` `zai`, JSON value with `type` and `key`), there is no `auth.json`. The ZCode desktop app keeps opaque OAuth blobs in `~/.zcode/v2/credentials.json`, not usable by the daemon. A live request with the opencode key returned the body quoted in S1 (raw `Authorization` header, HTTP 200). The endpoint is not in Z.ai's documentation; third-party tools use it. The firmware has four provider slots; `UI_VIEW_FABLE` equals `PROVIDER_COUNT` and the saved pick stores a view number.
- **L2** (2026-12-12, user, verbatim, answering the proposal "proveedor nuevo en el daemon y quinta página en el firmware con color e icono propios, sin animaciones de pantalla completa"): "Si, pero proponme su art y mascota también para poder aprobarlos. Lo de zai no debe chocar o entrar en conflicto con lo que ya tenemos o demás suscripciones"
- **L3** (2026-12-12) T1 review. The writer's daemon unit passed its own suite (444). Parent review found two gaps and fixed them test-first (both RED before the fix): (a) opencode keeps its database in WAL mode, and a plain `mode=ro` connection creates `-wal` / `-shm` files next to a database at rest, which broke "never written, nothing created"; the lookup now reads an at-rest database as immutable and goes through the write-ahead log only while opencode has it open; (b) a malformed `zai_usage_url` raised `httpx.InvalidURL` out of `poll()`; it now reports no data. Suite: 447 passed, 2 skipped. The writer wrote `zai.py` before its tests, so its own cases were never seen RED; the two above were.
- **L4** (2026-12-12, user, after seeing the proposals, verbatim): "listo ya elegi mascota y color". The page cannot report the selection, so the parent asked; answers: mascot "Zig", colour "Lima C6F26B".
- **L5** (2026-12-12) T3-T5. Z.ai is provider slot 4 and view 5 (`UI_VIEW_ZAI`); `UI_VIEW_FABLE` is now the literal 4 instead of `PROVIDER_COUNT`, with `view_provider()` / `provider_view()` converting, so no saved pick, `slot N` or `SIM_SLOT` value changed meaning. Evidence:
  - `tools/test/shell/test_sim_zai_view.sh` (new, in CI): 22 checks pass on the change; on a build of `main` 9 fail (the Z.ai payload is ignored, view 5 does not exist, `SIM_NEXT` is unknown) and the 13 "nothing else moves" checks pass.
  - Differential against a build of `main` (`10b713a`): 41 captures (views 0-4 over six scenarios, the four mascot screens at two moments, apps, Focus, parade); 37 byte-identical in full. The other 4 (`scenario.jsonl` views 1-3, parade) are captures of a running splash animation: both builds produce the same two frames across repeated runs (6 runs each: the same two hashes).
  - `test_sim_codex_window.sh` 9/9, `test_sim_sticky_view.sh` clean, `node --test tools/test/` 10/10, daemon suite 447 passed.
  - Builds: `sim`, `waveshare_amoled_216` (flash 77.3 %, as before), `waveshare_amoled_216_c6`, `waveshare_amoled_18`.
  - Not done: no hardware check yet (T7), other board sizes not looked at.
  - Open: what Z.ai returns for the five-hour window once it has usage (`nextResetTime` present?) was not observed; the account was at 0 %.

