# Providers

The daemon monitors up to five AI coding assistants and pushes one BLE
payload per provider. The board keeps one usage slot per provider and shows
them as a carousel with a palette and a mascot of their own.

| Provider | Config id | Data source | Network | What the board shows |
| --- | --- | --- | --- | --- |
| Claude Code | `claude` | `GET https://api.anthropic.com/api/oauth/usage` with the Claude Code OAuth token (Keychain service `Claude Code-credentials`, or `~/.claude/.credentials.json`) | one GET per poll, **no token spend** | **Weekly** on top and a compact **Current · 5h** block, plus a separate **Fable** view (the model-scoped weekly limit as a grid of small Clawds) when the subscription has one (accounts without a five-hour limit get Fable in the 5h block's place instead); reset countdowns; the Clawd corner mascot |
| OpenAI Codex CLI | `codex` | `GET https://chatgpt.com/backend-api/wham/usage` with the Codex CLI's ChatGPT sign-in (`${CODEX_HOME:-~/.codex}/auth.json`); fallback: newest `rate_limits` entry in `${CODEX_HOME:-~/.codex}/sessions/**/rollout-*.jsonl` modified in the last 7 days | one GET every 5 minutes plus the hourly reset-credit GETs; **none** with an API-key login or `codex_credits = off` (local files only) | the weekly percentage in large type over a full-width track, the reset time, and the **RESET CREDITS** panel when the account has reset credits (otherwise "N% remaining"); the Bsod pet mascot |
| Kimi Code | `kimi` | `GET ${KIMI_CODE_BASE_URL:-https://api.kimi.com/coding/v1}/usages` with the freshest token in `~/.kimi-code/credentials/*.json` | one GET per poll, plus a token refresh when needed | the same weekly + **Current · 5h** module in pastel blue; the crescent-moon mascot |
| Grok Build CLI | `grok` | `GET ${GROK_CLI_CHAT_PROXY_BASE_URL:-https://cli-chat-proxy.grok.com/v1}/billing?format=credits` with the `key` in `${GROK_HOME:-~/.grok}/auth.json`; fallback: the newest `billing: fetched credits config` line in `~/.grok/logs/unified.jsonl` when it is newer than 6 h | one GET per poll, plus a token refresh (Grok's own OIDC protocol) when needed | the weekly credit percentage in large type over a full-width track and "N% remaining" (Grok has no 5-hour window); the black-hole Grokbot-style ball mascot |
| Z.ai GLM Coding Plan | `zai` | `GET https://api.z.ai/api/monitor/usage/quota/limit` (override: `zai_usage_url`) with the Z.ai API key in the `Authorization` header; the key comes from `zai_api_key` in the config, or from the credential opencode stores when you sign in to Z.ai | one GET at most every 5 minutes, **no token spend** | the same weekly + **Current · 5h** module in lime |

Palettes (H14 design tokens, `firmware/src/theme.h`): one dark background
(`#0B0F14`), surface `#121A23`, track `#33414F`, text `#F2F5F7`, muted
`#AAB5C0`; each provider contributes only its accent — Claude terracotta
(`#E3A18B`), Codex monochrome (`#F2F5F7`; ice blue `#B8DDFF` is kept as a
commented alternative), Kimi pastel blue (`#9DB7FF`), Grok silver
(`#CDD5DF`), Z.ai lime (`#C6F26B`) — applied to the title, the filled track, the credit segments,
the remaining / 5h figures and the footer dot, so nothing on a Codex, Kimi
or Grok screen reads as Claude's terracotta.

## Choosing providers

The `providers` key in `~/.config/toknmon/config` decides what is polled:

```ini
providers = auto                 # default: detect what is installed, every poll
providers = claude, codex        # explicit list, any order
providers = claude, grok         # Claude and Grok only
```

- **`auto`** (default, also used when the key is absent): on every poll the
  daemon checks which providers are usable on this Mac and sends only those.
  Detection is local and never touches the network:

  | Provider | Counts as available when |
  | --- | --- |
  | `claude` | an OAuth token exists in the macOS Keychain (`Claude Code-credentials`) or in `<config_dir>/.credentials.json` for any dir in `config_dirs` |
  | `codex` | at least one `rollout-*.jsonl`, or a compressed `rollout-*.jsonl.zst`, exists under `${CODEX_HOME:-~/.codex}/sessions` (any age) |
  | `kimi` | a credential file with an access token exists under `~/.kimi-code/credentials` (an expired token is fine, the daemon refreshes it) |
  | `grok` | `${GROK_HOME:-~/.grok}/auth.json` has an entry with a non-empty `key` (an expired token is fine, the daemon refreshes it) |
  | `zai` | `zai_api_key` is set in the ToknMon config, or opencode holds an active Z.ai credential (`${XDG_DATA_HOME:-~/.local/share}/opencode/opencode.db`, or the older `auth.json` next to it) |

  Logging in to a new tool or running it once is picked up within a minute,
  no reinstall and no restart. The daemon logs the resolved set whenever it
  changes: `Providers (auto): claude, codex — kimi skipped: Kimi Code CLI not
  found: ~/.kimi-code/credentials has no credential files. …`
- **Explicit list** (`providers = claude, codex`): only the named providers
  are polled, even ones detection would reject. A listed provider that has no
  data this cycle sends `{"p": "<id>", "ok": false}`, the board marks that
  slot stale and the carousel skips it; the others are unaffected. Unknown
  names are logged and ignored; a list with no known name falls back to
  `auto`. `auto` cannot be combined with a list.
- The installer runs the same detection and prints what it found and how to
  enable anything missing:

  ```text
  +-- Provider detection (this Mac) -----------------------------------
  | claude: found
  | codex: found
  | kimi: not found
  |   Kimi Code CLI not found: ~/.kimi-code/credentials has no credential files. Install the Kimi Code CLI and run it once to log in.
  |   Once it is installed and logged in, 'auto' picks it up on the next
  |   poll — no reinstall, no restart.
  +--------------------------------------------------------------------
  ```

  The raw report is available any time (one line per provider,
  `<id>: available` or `<id>: unavailable — <reason>`, exit code 0):

  ```bash
  daemon/.venv/bin/python daemon/claude_usage_daemon.py --detect
  ```
- `./install-mac.sh --providers auto|<list>` sets the key without prompting
  (an unknown name is an error there).

### Enabling each provider

- **Claude**: run `claude` and log in (`/login`). The daemon reads the OAuth
  token from the Keychain on every poll, so re-logging in is enough after an
  expiry; `~/Library/Logs/toknmon.err.log` shows `token expired` / `HTTP 401`
  otherwise. Several plans in separate config dirs (`CLAUDE_CONFIG_DIR`) can be
  polled together with `config_dirs = ~/.claude, ~/.claude-work`; the board
  shows the plan whose usage rose most recently.
- **Codex**: sign in to the Codex CLI with ChatGPT and run it once. The daemon
  reads the rate limits live from `wham/usage` with that sign-in, so the slot
  stays current after weeks without Codex. The token is only read, never
  refreshed: Codex refreshes it whenever it runs, and a token that expired
  while Codex sat unused falls back to the local logs until Codex runs again.
  The local fallback is the newest `rate_limits` entry in an uncompressed
  `rollout-*.jsonl` under `~/.codex/sessions/` from the last 7 days; current
  Codex releases compress finished sessions to `rollout-*.jsonl.zst`, which the
  daemon does not read. With an API-key login or `codex_credits = off` only
  those local logs count, so the slot goes stale a week after the last Codex
  session.
- **Kimi**: log in once with the Kimi Code CLI. Kimi access tokens live about
  15 minutes; when the freshest one is expired or within 60 s of expiring, the
  daemon posts the refresh grant to `kimi_token_url` (default
  `https://auth.kimi.com/api/oauth/token`, HTTPS only) and writes the rotated
  tokens back to the same file atomically with mode 0600, exactly like the
  CLI does. A failed refresh logs one line and sends `ok: false`; it never
  loops.
- **Grok**: run `grok login` once (Grok Build CLI). The daemon sends the `key`
  from `~/.grok/auth.json` as a bearer to the CLI's own credits endpoint with
  the headers `x-grok-client-version` (from `~/.grok/version.json`) and
  `x-grok-client-mode: cli`. A `GROK_CLI_CHAT_PROXY_BASE_URL` override must
  be `https://`; any other value is ignored (logged once) and the default
  endpoint is used.
- **Grok token refresh**: when the token is expired or within 300 s of
  expiring (Grok's own `GROK_AUTH_EARLY_INVALIDATION_SECS` default), the
  daemon refreshes it the way Grok does, so the slot stays live while Grok is
  closed:
  1. It takes Grok's cross-process lock, an exclusive `flock` on
     `~/.grok/auth.json.lock`, and writes `<pid>:<epoch>` into it like Grok.
     If Grok holds the lock, the daemon skips the refresh for this poll.
  2. Under the lock it re-reads `auth.json`; if another process already
     stored a fresh token, it uses that one and sends nothing.
  3. It posts `grant_type=refresh_token`, `refresh_token` and
     `client_id=<oidc_client_id>` to the issuer's `token_endpoint`,
     discovered from `<oidc_issuer>/.well-known/openid-configuration`
     (currently `https://auth.x.ai/oauth2/token`) or set with the
     `grok_token_url` config key. The issuer and the endpoint must be HTTPS.
  4. It writes `key`, the rotated `refresh_token` (when the response has one)
     and `expires_at` back atomically (temp file + rename, mode 0600); every
     other entry and field stays as it was.

  A rejected grant (`invalid_grant`) leaves `auth.json` untouched, reports
  "Grok sign-in expired; run `grok login`" and is not retried until the
  refresh token changes. Any other failure also leaves the file untouched,
  and the daemon sends no new token request for 5 minutes. The token
  request is abandoned after 8 s so Grok never waits long on the lock.
  If the write-back fails, the daemon keeps the new tokens in memory, uses
  them and retries the write on later polls (skipping it while Grok holds
  the lock); if `auth.json` meanwhile holds credentials the daemon did not
  produce (Grok refreshed, or `grok login`), those win and the kept tokens
  are dropped. The kept tokens do not survive a daemon restart; after one,
  run `grok` or `grok login` once. Tokens never appear in the log.
- **Grok fallback**: when there is no usable token or the endpoint fails, the
  daemon reads the newest `billing: fetched credits config` line that the CLI
  logged in `~/.grok/logs/unified.jsonl` (scanned off the event loop, at most
  the last 8 MiB). That value is used only when the line is newer than 6 h;
  an older one, or no line at all, sends `ok: false` so the slot drops out
  instead of showing an old value as live. The endpoint failure is logged
  once per change of state, not on every poll. Grok reports one credit window
  (`currentPeriod`, weekly or monthly); it lands on the weekly keys `w`/`wr`
  and the countdown runs to the real period end. A period whose end has
  passed reads 0 %.
- **Z.ai** (GLM Coding Plan): the daemon needs your Z.ai API key and looks
  for it in this order, first usable hit wins:
  1. `zai_api_key` in `~/.config/toknmon/config`.
  2. The credential opencode stores when you sign in to Z.ai (`opencode
     auth login`, provider "Z.AI" or "Z.AI Coding Plan"): table `credential`
     of `${XDG_DATA_HOME:-~/.local/share}/opencode/opencode.db`, the active
     row of integration `zai`, then `zai-coding-plan`.
  3. opencode's older `auth.json` in the same directory.

  opencode's database is only ever read, never written: while opencode has
  it open the daemon reads through its write-ahead log, and when it is at
  rest the daemon reads the file as immutable, so no `-wal` / `-shm` file is
  created next to it and opencode is never blocked (a locked or unreadable
  database just means "no key from this source"). A log left behind
  without its index, after opencode was killed, is not read either: the
  database file alone is used until opencode opens it again. The ZCode desktop app
  keeps its own sign-in in a form the daemon cannot use; the limit is
  per plan, so what you spend there should count too (not verified).

  The key is sent as the raw `Authorization` header (no `Bearer`) to the
  usage URL and nowhere else, and it never reaches the log. The URL must be
  HTTPS and redirects are not followed; `zai_usage_url` overrides it (for
  the mainland-China host use
  `https://open.bigmodel.cn/api/monitor/usage/quota/limit`; the daemon never
  switches hosts by itself). The endpoint is the one Z.ai's own usage
  plugin calls; Z.ai does not document it, so it may change.

  The response lists the plan's limits; the daemon maps the five-hour one
  (`unit: 3`) to `s`/`sr` and the weekly one (`unit: 6`) to `w`/`wr`, with
  `percentage` as the used share and `nextResetTime` as the reset. A limit
  without `nextResetTime` (seen on an untouched window) reports its full
  length as the reset time. The monthly tool quota (`TIME_LIMIT`) is not
  shown. The network is asked at most every 5 minutes; between fetches the
  countdowns keep aging. A failed fetch sends `ok: false` for up to 5
  minutes (the slot drops out of paging) rather than an old value as live.

### Removing a provider

Set an explicit list without it, or log out / remove the tool and keep
`auto`. The board drops the slot from the carousel after 90 s without a fresh
payload.

## What the screens show

Every provider page is the same module (the H14 design system, see
`docs/odd/toknmon-h14-ui-redesign.md`): a header with the title in the
provider's accent, the corner mascot right after it, the clock (when the
daemon sends `t`) and the provider name in muted small caps, the battery and
a hairline; then `WEEKLY USAGE`, the percentage **used** in large type, a
full-width track filled to it, and "Resets in …" ("Reset unavailable" when
the daemon sends no window). The lower third changes per provider, and the
footer is a dot in the accent plus the status verb.

- **Claude** (terracotta): the weekly window on top; under the reset line a
  compact `CURRENT · 5H` block with its own track, percentage and reset time.
  Accounts without a five-hour limit (verified Ultra plans report no
  `session` window, so the payload has no `s`) show the model-scoped limit
  there instead, as a `FABLE · WEEKLY` block (the `fl` label in capitals),
  and the separate Fable view is not offered until the five-hour window
  comes back. The corner Clawd plays busier acts as your usage rate climbs. An attention
  alert from Claude Code (see
  [`install-macos.md`](install-macos.md#attention-alerts-from-claude-code-optional))
  rides on this payload only.
- **Fable**: the model-scoped weekly limit (`f`/`fr`, label `fl`) gets its
  own view after Claude, titled with the model label and tagged `CLAUDE`.
  The track gives way to a 5 × 4 grid of Clawds (48 × 32 px each) across the
  working width, one per 5 % (`round(pct / 5)` filled, 0–20), filled in
  terracotta with the rest in the track colour; the reset time sits under
  the figure row, above the grid. On the C6 boards (no canvas) it stays a
  third bar on the Claude view. Without a five-hour window it joins the
  Claude view on every board (see above).
- **Codex** (monochrome, the white accent): weekly track and, when the
  payload carries reset credits (`rc`/`ru`, see
  [Codex reset credits](#codex-reset-credits)), a `RESET CREDITS` panel:
  "N available", one segment per credit (solid = held, outlined = used in
  the last 30 days; six at most, then five plus "+N") and a metadata line
  such as "1 used · Next expires in 13d", "Available" or "3 used" when
  nothing is held. Without credits the lower third reads "63% remaining".
  The panel also shows on the C6 boards (it needs no canvas). A plan with
  the five-hour limit (`s`/`sr` next to `w`/`wr`) keeps its five-hour window
  instead of the panel: a compact block, `5H · RESETS IN 2H 20M` with the
  figure and the bar, over a credit row (`CREDITS`, as many segments as fit
  before the count, then one fewer plus "+N", and "N available") and the same
  metadata line, so the next expiry stays on screen. With nothing held or
  used (`rc: 0, ru: 0`) it is the plain `CURRENT · 5H` block of Claude and
  Kimi. The Bsod pet sits in the corner.
- **Kimi** (pastel blue): the same two-window module as Claude; the moon in
  the corner.
- **Grok** (silver): weekly (or monthly) credit window on the track and
  "95% remaining"; Grok has no 5-hour window. The Grokbot-style ball sits in
  the corner.
- **Z.ai** (lime): the same two-window module as Claude and Kimi, weekly on
  top and the `CURRENT · 5H` block under it; Zig, the zigzag creature, sits
  in the corner. It is the last page of the carousel, after Grok.
- **Carousel**: the meter stays on the slot you picked (stored on the board,
  restored after a reboot); tap or swipe left/right to page; the title shows
  the provider name in its accent. Data older than 90 s is stale (the daemon
  polls every 60 s); paging skips a stale slot, but the picked one stays on
  screen with its last values.

## Payload format

One JSON object per provider per poll, written to the BLE RX characteristic
(`4c41555a-4465-7669-6365-000000000002`); each write is a complete update.

```json
{"p":"claude","s":17,"sr":110,"w":73,"wr":860,"f":1,"fr":860,"st":"allowed","ok":true,"t":1760000000,"tf":24}
{"p":"codex","w":40,"wr":5000,"st":"allowed","ok":true,"t":1760000000,"tf":24}
{"p":"grok","w":5,"wr":7200,"st":"allowed","ok":true,"t":1760000000,"tf":24}
{"p":"zai","s":62,"sr":140,"w":37,"wr":3000,"st":"allowed","ok":true,"t":1760000000,"tf":24}
{"p":"kimi","ok":false}
```

| Key | Meaning |
| --- | --- |
| `p` | provider id (`claude`, `codex`, `kimi`, `grok`, `zai`); missing means `claude` (compatible with Clawdmeter payloads). A firmware that does not know the id ignores the payload |
| `s`, `sr` | session (5h) percent used and minutes until it resets; omitted when the plan has no such window |
| `w`, `wr` | weekly percent used and minutes until reset (Grok: its credit window, weekly or monthly); omitted when the plan has no such window |
| `f`, `fr` | model-scoped weekly window (Fable) percent and minutes; Claude only, only when present |
| `fl` | that window's model name (printable ASCII, at most 11 characters; dropped after `m` when a write would overflow); the board shows "Fable" without it |
| `st` | status string from the API (`allowed`, …) |
| `rc` | Codex reset credits held (integer); Codex only, omitted when the credits are unavailable |
| `ru` | Codex reset credits used in the trailing 30 days (integer); Codex only, omitted with `rc` |
| `rm` | minutes until the soonest held Codex reset credit expires; omitted when nothing is held or the expiry is unknown |
| `ok` | `true` when the poll succeeded; `false` carries no numbers and marks the slot unavailable |
| `t`, `tf` | host local time (epoch seconds with the UTC offset applied) and hour format (`12`/`24`) for the on-screen clock |
| `c` | chime on session reset (`chime = on`); Claude only |
| `b`, `m`, `x` | attention alert: beep once, message text, end the alert; Claude only |
| `acct` | account kind (`pro`, `ent`, …); Claude only |

Payloads stay under 180 bytes; when one would still overflow a write, the
daemon shortens `m`, then drops `m`, then `rc`/`ru`/`rm` together, then `fl`.
The firmware acks on the TX characteristic (`…0003`) and asks for a refresh
on `…0004` once per connection.

### Codex reset credits

OpenAI grants Codex users **reset credits** ("banked resets"): each one clears
an exhausted rate limit early and expires 30 days after it was granted. The
daemon reports them as `rc` (held), `ru` (used in the trailing 30 days) and
`rm` (minutes until the soonest held credit expires).

Every Codex network call uses the Codex CLI's own ChatGPT sign-in from
`${CODEX_HOME:-~/.codex}/auth.json` (`auth_mode: chatgpt`; the file is only
read, the token is never refreshed, and an API-key login has neither live usage
nor credits):

- `https://chatgpt.com/backend-api/wham/usage`, at most every 5 minutes. Its
  `rate_limit.primary_window` / `secondary_window` (`used_percent`,
  `limit_window_seconds`, `reset_at`, or `reset_after_seconds` when `reset_at`
  is missing) become the Codex bars with the same rules as the rollout entries
  (a window up to 10 h is the 5h bar, a longer one the weekly bar). When a
  rollout entry is newer than the last fetch, the rollout entry wins.
- `…/wham/rate-limit-reset-credits` and `…/wham/rate-limit-reset-credits/history`,
  once an hour per daemon process. Together with the
  `rate_limit_reset_credits.available_count` of the `wham/usage` body at that
  moment they give `rc`, `ru` and `rm`, which therefore refresh hourly.

Without a ChatGPT sign-in the daemon logs `Codex: reset credits unavailable
(… has no ChatGPT sign-in)` once and uses the local rollout logs. Any other
failure (HTTP error such as an expired token, timeout, unexpected response) is
logged once as `Codex: live usage unavailable (…)` and/or `Codex: reset
credits unavailable (…)`: the bars fall back to the local rollout logs, and a
failed hourly credit refresh omits the credit keys until the next one. Set
`codex_credits = off` in the config to never make a call.

## Adding a provider

1. Create `daemon/providers/<id>.py` returning a `ProviderResult(id, bars,
   status, ok, extra)` where `bars` is a list of `(label, percent,
   reset_minutes)`; `base.py` maps labels to the payload keys above.
2. Register its `poll` and `detect` in `PROVIDERS` and `DETECTORS` in
   `daemon/providers/__init__.py` (registry order is the `auto` order), and
   add it to the installer's provider list (`install-mac.sh`).
3. Firmware: add a slot at the end (`PROVIDER_COUNT`, `provider_name()` and
   `provider_short()` in `data.h`), a palette in `theme.h`, a view id in
   `ui.h` and its place in `VIEW_ORDER` (`ui.cpp`), and a mascot spec and
   provider set in `splash.cpp` ([`animations.md`](animations.md)). View ids
   are what the board stores as the picked page and what `slot N` and
   `SIM_SLOT` carry, so an existing id never changes: a new provider takes
   the next free one (Z.ai is slot 4 and view 5, because view 4 is Fable).
4. Add fixtures and tests under `daemon/tests/` (`test_providers_*.py`) and a
   scenario for the sim (`firmware/sim/zai.jsonl` and
   `tools/test/shell/test_sim_zai_view.sh` are the model: the new page
   follows its payload and every older page draws what it drew before).
