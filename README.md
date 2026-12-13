# ToknMon

[![CI](https://github.com/edgarbaldemarmx/toknmon/actions/workflows/ci.yml/badge.svg)](https://github.com/edgarbaldemarmx/toknmon/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Host: macOS 13+](https://img.shields.io/badge/host-macOS%2013%2B-lightgrey)
![Target: ESP32-S3](https://img.shields.io/badge/target-ESP32--S3-E7352C)
![Built with PlatformIO](https://img.shields.io/badge/built%20with-PlatformIO-orange)

<p align="center">
  <img src="docs/media/screens/hw-claude.png" width="360" alt="ToknMon showing Claude Code usage on the Waveshare 2.16 AMOLED: weekly bar, 5-hour block and the Clawd mascot in the header">
</p>

**ToknMon** is a desk-side usage meter for AI coding assistants. A pocket-size
ESP32-S3 board with a round-cornered AMOLED shows the rate-limit windows of
**Claude Code**, **OpenAI Codex CLI**, **Kimi Code**, **Grok Build CLI** and the
**Z.ai GLM Coding Plan** side by side, each
with its own colors and pixel-art mascot, fed over Bluetooth by a small daemon
on your Mac. The meter stays on screen until you touch it; a tap, swipe or
long-press brings up the animations.

It is a fork of [Clawdmeter](https://github.com/HermannBjorgvin/Clawdmeter) by
Hermann Bjorgvin, which monitors Claude Code only. ToknMon adds the
multi-provider daemon, the per-provider screens and mascots, mascot mode, the
parade, gesture navigation, Codex reset credits and pets, a Focus timer, a
macOS menu-bar app, a configurable Bluetooth name and the tooling to
draw your own animations as text. It is a personal project: issues and pull
requests are welcome, support is best-effort.

### Showreel

<p align="center">
  <a href="https://github.com/edgarbaldemarmx/toknmon/releases/download/v1.1.0/ToknMon-showreel.mp4">
    <img src="docs/media/showreel-preview.webp" width="720" alt="Showreel preview: four ToknMon boards with Claude, Codex, Kimi and Grok converge into one, then the Claude and Codex usage pages">
  </a>
  <br>
  <sub>A 12-second preview. The full 48-second showreel, with its original chiptune soundtrack:
  <a href="https://github.com/edgarbaldemarmx/toknmon/releases/download/v1.1.0/ToknMon-showreel.mp4">1920×1080</a> ·
  <a href="https://github.com/edgarbaldemarmx/toknmon/releases/download/v1.1.0/ToknMon-showreel-vertical.mp4">1080×1920 (vertical)</a></sub>
</p>

## Contents

- [Features](#features)
- [Animation gallery](#animation-gallery)
- [Supported hardware](#supported-hardware)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Using the device](#using-the-device)
- [Providers](#providers)
- [Configuration](#configuration)
- [Customizing animations](#customizing-animations)
- [Serial QA commands](#serial-qa-commands)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Roadmap](#roadmap)
- [Credits](#credits)
- [License](#license)

## Features

| | |
| --- | --- |
| <img src="docs/media/screens/claude-usage.png" width="240" alt="Claude usage view with Current and Weekly bars"> | **Five providers, one carousel.** Claude Code (5-hour session and weekly bars, plus the model-scoped **Fable** weekly window on its own page of small Clawds when your plan has one), Codex CLI, Kimi Code, Grok Build CLI and the Z.ai GLM Coding Plan each get a slot. Tap or swipe to page; it stays on the provider you picked, even after a reboot. Paging skips slots without fresh data. |
| <img src="docs/media/screens/hw-codex.png" width="240" alt="Codex page on the real panel: weekly bar, reset-credit panel and the Bsod mascot in the header"> | **A screen per provider, one design system.** Every page shares the same module (H14): title and mascot in the header, the weekly figure in large type, a full-width usage bar, the reset time and a footer with a status dot. Codex adds a **Reset credits** panel when your account has them (held, used in the last 30 days, next expiry); Claude and Kimi add a `CURRENT · 5H` block; Grok shows its weekly credit window in silver; Fable shows Claude's model-scoped weekly window as a 5×4 grid of Clawds, one per 5 %; on accounts without a five-hour limit (verified Ultra) it moves into the Claude page as a `FABLE · WEEKLY` block in place of the 5h one. |
| <img src="docs/media/screens/hw-codex-pet-rocky.png" width="240" alt="Rocky, one of the Codex pets, full-size on the real panel"> | **Codex pets.** The eight ChatGPT pets (Bsod, Codex, Dewey, Fireball, Null Signal, Rocky, Seedy, Stacky) ride along in Codex's full-screen set: idle loop, wave, jump and a happy hop. Tap the splash to cycle them. Converted from the sprite sheets with `tools/convert_pet_spritesheet.py` (see `NOTICE.md`). |
| <img src="docs/media/screens/mascot-codex.png" width="240" alt="Mascot mode pinned to Codex"> | **Mascots and mascot mode.** Clawd for Claude (Anthropic's official set), the Bsod pet for Codex, original crescent-moon and Grokbot-style ball characters for Kimi and Grok, each with idle, acts, a mountain-bike ride and two full-screen scenes; Z.ai gets Zig, an original lime zigzag creature (idle, a spring act and the bike). Long-press the meter to watch a provider's set full-size. |
| <img src="docs/media/screens/parade.png" width="240" alt="Idle parade with the Codex mascot on stage"> | **The parade.** The device rotates every live provider's full-size mascot every 20 s, until you swipe back. It never starts on its own (serial `parade on`). |
| <img src="docs/media/screens/scene-kimi-night.png" width="240" alt="Kimi night scene"> | **Draw your own.** Animations are plain text grids compiled by a small Node tool. The Codex and Kimi scenes were authored by an AI agent from a two-sentence brief. |
| <img src="docs/media/screens/splash-claude.png" width="240" alt="Default Clawd splash"> | **Quiet by design.** No cloud, no accounts of its own: the daemon reads the tokens your CLIs already have (Claude Code, Codex, Kimi, Grok) or local logs, polls once a minute with no token spend, and pushes ~150 bytes per provider over BLE. The BOOT button doubles as a Bluetooth keyboard key for Claude Code (Space). |
| <img src="docs/media/screens/menubar-app.png" width="240" alt="Preview of the ToknMon menu-bar app menu, rendered from a live status file"> | **A menu-bar app on the Mac.** `ToknMon.app` shows each provider's last numbers, whether the board is connected, and edits the daemon's settings in place: rename the board over BLE, turn the Focus timer on or off, pick providers, sound and clock. The installer builds it with py2app and starts it at login; `--no-gui` skips it ([docs/gui.md](docs/gui.md)). |

Also: configurable Bluetooth name per board (several on one desk), optional
clock and session-reset chime, Claude Code attention alerts (the mascot waves
when a session waits for you), a desktop simulator for development, and a
serial command set for hands-free QA.

## Animation gallery

Every custom animation, exported straight from the text grids at six pixels
per cell ([`docs/media/README.md`](docs/media/README.md)).

| Provider | Idle | Act | Think / sleep | Bike | Scene 1 | Scene 2 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Claude** | <img src="docs/media/screens/splash-claude.png" width="96" alt="Clawd on the splash"><br>official Clawd set (17 animations: core poses and persona scenes, not redistributed here) | — | — | <img src="docs/media/animations/claude.bike.gif" width="150" alt="Clawd on a mountain bike"> | — | — |
| **Codex** | <img src="docs/media/animations/codex.idle.gif" width="150" alt="Codex idle"> | <img src="docs/media/animations/codex.dots.gif" width="150" alt="Codex dots bouncing"> | <img src="docs/media/animations/codex.think.gif" width="150" alt="Codex thinking"> | <img src="docs/media/animations/codex.bike.gif" width="150" alt="Codex on a mountain bike"> | <img src="docs/media/animations/codex.scene.wave.gif" width="150" alt="Codex wave scene"> | <img src="docs/media/animations/codex.scene.rain.gif" width="150" alt="Codex rain scene"> |
| **Kimi** | <img src="docs/media/animations/kimi.idle.gif" width="150" alt="Kimi idle"> | <img src="docs/media/animations/kimi.glow.gif" width="150" alt="Kimi glow"> | <img src="docs/media/animations/kimi.sleep.gif" width="150" alt="Kimi sleeping"> | <img src="docs/media/animations/kimi.bike.gif" width="150" alt="Kimi on a mountain bike"> | <img src="docs/media/animations/kimi.scene.night.gif" width="150" alt="Kimi night scene"> | <img src="docs/media/animations/kimi.scene.orbit.gif" width="150" alt="Kimi orbit scene"> |
| **Grok** | <img src="docs/media/animations/grok.idle.gif" width="150" alt="Grok idle"> | <img src="docs/media/animations/grok.look.gif" width="150" alt="Grok glancing and hopping"> | — | <img src="docs/media/animations/grok.bike.gif" width="150" alt="Grok on a mountain bike"> | <img src="docs/media/animations/grok.scene.stars.gif" width="150" alt="Grok stars scene"> | <img src="docs/media/animations/grok.scene.build.gif" width="150" alt="Grok build scene"> |
| **Z.ai** | <img src="docs/media/animations/zai.idle.gif" width="150" alt="Zig, the Z.ai mascot, idle"> | <img src="docs/media/animations/zai.zip.gif" width="150" alt="Zig springing"> | — | <img src="docs/media/animations/zai.bike.gif" width="150" alt="Zig on the mountain bike"> | — | — |

On the device the scenes fill the 480×480 panel:

| | |
| :---: | :---: |
| <img src="docs/media/screens/scene-codex-rain.png" width="220" alt="Codex rain scene on the device"> | <img src="docs/media/screens/hw-kimi-night.png" width="220" alt="Kimi night scene on the real panel"> |
| `codex.scene.rain` (simulator) | `kimi.scene.night` (hardware) |

## Supported hardware

| Board | PlatformIO env | Status |
| --- | --- | --- |
| [Waveshare ESP32-S3-Touch-AMOLED-2.16](https://www.waveshare.com/esp32-s3-touch-amoled-2.16.htm) — 480×480 CO5300 AMOLED, CST9220 touch, AXP2101 PMU, QMI8658 IMU, ES8311 codec | `waveshare_amoled_216` | ✅ **verified** — the board ToknMon is developed and tested on |
| Waveshare ESP32-S3-Touch-AMOLED-1.8, ESP32-S3-Touch-AMOLED-2.06, ESP32-C6-Touch-AMOLED-2.16 / 1.8, ESP32-S3-Touch-LCD-1.54, ESP32-S3-Touch-LCD-4 | `waveshare_amoled_18`, `waveshare_amoled_206`, `waveshare_amoled_216_c6`, `waveshare_amoled_18_c6`, `waveshare_lcd_154`, `waveshare_lcd_4` | ⚠️ **inherited from Clawdmeter, untested with ToknMon.** They compile in CI, but nobody has run the multi-provider UI, mascots or gestures on them since the fork. The C6 boards have no PSRAM: no corner mascots, no Fable grid, no `screenshot` command. Reports welcome. |

**Host**: macOS only. The Linux and Windows daemons in `daemon/` are inherited,
Claude-only and untested with ToknMon.

Porting to another board means a new folder under `firmware/src/boards/` and a
PlatformIO env; shared code never changes. See
[`docs/porting/adding-a-board.md`](docs/porting/adding-a-board.md).

## Requirements

**Host (macOS)**

- macOS 13 (Ventura) or newer with Bluetooth.
- Python 3.10 or newer (3.13 is what the project runs on). The installer
  creates its own virtual environment.
- [PlatformIO CLI](https://docs.platformio.org/en/latest/core/installation/index.html)
  to build and flash: `brew install platformio` or `pip install platformio`.
  A pip/installer-script install puts `pio` at `~/.platformio/penv/bin/pio`:
  add that to `PATH`, or let the scripts find it there.
- A USB-C **data** cable.
- Optional: `blueutil` (`brew install blueutil`) for automatic stale-bond
  repair; Node 18+ and ImageMagick (`brew install node imagemagick`) only if
  you want to draw animations or regenerate previews; SDL2 (`brew install sdl2`)
  for the desktop simulator.

**Accounts and CLIs** (enable any subset; the daemon detects what is present)

| Provider | What must exist on the Mac |
| --- | --- |
| Claude Code | logged in (`claude` → `/login`): the OAuth token lives in the Keychain (service `Claude Code-credentials`) |
| Codex CLI | signed in with ChatGPT and run once: the daemon reads the usage live with that sign-in (read-only, never refreshed); with an API-key login it needs a `rollout-*.jsonl` from the last 7 days in `~/.codex/sessions/` |
| Kimi Code CLI | logged in once so `~/.kimi-code/credentials/` has a token file; the daemon refreshes the token itself afterwards |
| Grok Build CLI | logged in (`grok login`) so `~/.grok/auth.json` holds a token; the daemon refreshes it afterwards the way Grok does, under Grok's own `auth.json.lock` |
| Z.ai GLM Coding Plan | signed in to Z.ai in opencode (the daemon reads the API key opencode stores, read-only), or `zai_api_key` set in `~/.config/toknmon/config` |

> **Clone location.** launchd runs the daemon from the Python inside
> `daemon/.venv`. If the clone lives under `~/Documents`, `~/Desktop` or
> `~/Downloads`, macOS privacy controls can hang the agent at startup until you
> grant that Python access under **System Settings → Privacy & Security →
> Files and Folders**. Cloning to `~/toknmon` avoids the question.

## Quick start

1. **Clone**

   ```bash
   git clone https://github.com/edgarbaldemarmx/toknmon.git ~/toknmon
   cd ~/toknmon
   ```

2. **Connect the board by USB and flash it**, giving it a Bluetooth name
   (1–18 printable ASCII characters, no `#`). The first build downloads the
   toolchain and takes a few minutes.

   ```bash
   ./flash-mac.sh waveshare_amoled_216 --name "<Your name>"
   # ./flash-mac.sh waveshare_amoled_216 /dev/cu.usbmodem1101 --name "<Your name>"   # explicit port
   ```

   The script builds, uploads, sets the name over serial and saves it as
   `device_name` for the daemon. Rename later without reflashing:
   `./flash-mac.sh --rename "<New name>"`. Details: [`docs/flashing.md`](docs/flashing.md).

3. **Pair** the board: **System Settings → Bluetooth → Connect** next to the
   name you chose. While unpaired the board stays on the splash animation.
   (After a rename, unpair and pair again: macOS caches the name with the
   bond.)

4. **Install the daemon**

   ```bash
   ./install-mac.sh                                                              # interactive
   # ./install-mac.sh --yes --providers auto --device-name "<Your name>" --no-prime  # non-interactive
   # add --apps meter to skip the Focus timer, --no-gui to skip the menu-bar app
   ```

   It creates `daemon/.venv`, writes `~/.config/toknmon/config`, installs the
   launchd agent `com.toknmon.daemon` and runs the daemon once so macOS asks
   for Bluetooth permission (accept it) unless you pass `--no-prime`, in
   which case run the printed command once manually. Logs go to
   `~/Library/Logs/toknmon.{out,err}.log`. Upgrading from Clawdmeter is
   automatic: the legacy agent is retired and the old config copied.
   Details: [`docs/install-macos.md`](docs/install-macos.md).

5. **Choose providers.** The installer prints which providers it detected and
   how to enable the missing ones. The default `providers = auto` re-detects
   on every poll, so logging in to a new tool is picked up within a minute;
   set an explicit list in `~/.config/toknmon/config` to pin it.

Within a minute the board leaves the splash and shows your first provider.
Swipe up or down to move between the splash and the meter.

## Using the device

The board boots on the **splash** (animations) and swipes to the **meter**
(usage). Full reference: [`docs/controls.md`](docs/controls.md).

| Input | On the splash | On the meter |
| --- | --- | --- |
| **Tap** | next animation | next provider |
| **Swipe up / down** | go to the meter | go to the splash |
| **Swipe left / right** | next / previous animation | next / previous provider |
| **Long-press** | — | **mascot mode** for the provider on screen |
| **PWR button** (middle) | next animation | cycle brightness |
| **PWR held ~3 s, then released** | pairing mode (clears the bond, advertises again) | same |
| **BOOT button** (left) | hold: **Space** over Bluetooth HID (Claude Code push-to-talk) | same |
| **Side button** (right) | opens the **app center** (Meter, Focus); press again to go back. `sidebtn hid` over serial restores the old **Shift+Tab** HID key | same |

- **Carousel**: the meter stays on the provider you picked (tap or swipe to
  page; the pick survives a reboot); a slot is live for 90 s after its last
  payload and paging skips it otherwise.
- **Mascot mode**: the provider's full-size set plays in order (Codex: idle,
  dots, think, bike, wave, rain; Kimi: idle, glow, sleep, bike, night, orbit;
  Grok: idle, look, bike, stars, build; Z.ai: idle, zip, bike; Claude: the official set) with the provider's name on top; tap, swipe
  sideways or PWR to step; swipe vertically to return.
- **Parade**: every live provider's mascot gets 20 s on stage in turn; a
  vertical swipe ends it. It never starts on its own: the meter stays up
  until you touch it (serial `parade on` starts it).
- **App center and Focus** (H12): the side button shows one tile per enabled
  app. **Focus** is a block timer for deep work: pick a block (25 min by
  default, 5 to 120 in 5-minute steps: the **−5 / +5** cards, the screen
  halves or a vertical swipe), press **Start focus** (or PWR), and the amber
  ring empties while the countdown runs; **Pause** / **Resume** on the button
  or PWR, a long press on the timer cancels. At zero the bell rings three
  times, the screen says **COMPLETE** and **Start next** returns to setup
  with the same length for another explicit start. The daily counter
  survives reboots and resets when the daemon's clock says the day changed.
  The host decides which apps the board offers (`apps = meter` hides Focus
  and the app center; the menu-bar app toggles it). Details:
  [`docs/apps.md`](docs/apps.md).

| <img src="docs/media/screens/hw-apps.png" width="220" alt="App center with the Meter and Focus tiles on the real panel"> | <img src="docs/media/screens/hw-focus-setup.png" width="220" alt="Focus setup: 25:00 inside the ring, minus and plus cards, Start focus"> | <img src="docs/media/screens/hw-focus-running.png" width="220" alt="Focus running: countdown inside the amber ring, Pause"> | <img src="docs/media/screens/hw-focus-done.png" width="220" alt="Focus complete: 00:00, empty ring, Start next"> |
| --- | --- | --- | --- |
| app center | Focus: setup | Focus: running | Focus: complete |

- **Attention alerts**: with the Claude Code hooks installed
  ([how](docs/install-macos.md#attention-alerts-from-claude-code-optional)),
  Clawd walks on and waves when a session waits for you.

## Providers

| Provider | Source | Screen |
| --- | --- | --- |
| **Claude Code** | `GET https://api.anthropic.com/api/oauth/usage` with the Claude Code OAuth token — one request per poll, no token spend | Current (5h) and Weekly bars, and a **Fable** view (a grid of small Clawds) when the subscription reports a model-scoped window |
| **Codex CLI** | `GET https://chatgpt.com/backend-api/wham/usage` with the Codex CLI's ChatGPT sign-in, every 5 minutes, so the meter stays current even when Codex has not run for days; plus, once an hour, OpenAI's reset credits. Fallback, and the only source for an API-key login: the newest `rate_limits` entry in `~/.codex/sessions/**/rollout-*.jsonl` (last 7 days). `codex_credits = off` keeps Codex to the local files | weekly usage bar, large percentage and reset time; a "Reset credits" panel when the account has reset credits (the 5h window, when a plan has one, yields to the panel) |
| **Kimi Code** | `GET https://api.kimi.com/coding/v1/usages` with the token from `~/.kimi-code/credentials`; expired tokens are refreshed through `https://auth.kimi.com/api/oauth/token` and written back like the CLI does | 5h and weekly bars |
| **Grok Build CLI** | `GET https://cli-chat-proxy.grok.com/v1/billing?format=credits` with the access token from `~/.grok/auth.json`; an expired token is refreshed through `https://auth.x.ai/oauth2/token` and written back like Grok does; when the call still fails, the newest billing line in `~/.grok/logs/unified.jsonl` if it is under 6 h old | weekly credit bar in silver with the remaining percentage (Grok has no 5h window) |
| **Z.ai GLM Coding Plan** | `GET https://api.z.ai/api/monitor/usage/quota/limit` with your Z.ai API key (`zai_api_key` in the config, or the key opencode stores when you sign in to Z.ai; opencode's store is only read), at most every 5 minutes. The endpoint is not documented by Z.ai | Weekly and 5h bars |

**Detection.** With `providers = auto` (the default) the daemon checks on every
poll which providers are usable, locally and without network: a Claude Code
OAuth token in the Keychain or `.credentials.json`, a session log (`rollout-*.jsonl`
or the compressed `rollout-*.jsonl.zst`) under `~/.codex/sessions`, a credential file under `~/.kimi-code/credentials`, a
token in `~/.grok/auth.json`, a Z.ai API key in the config or in opencode's credential store. It
sends only those and logs the set whenever it changes (`Providers (auto):
claude, codex — kimi skipped: …`). The installer prints the same report with
instructions for anything missing, and
`daemon/.venv/bin/python daemon/claude_usage_daemon.py --detect` prints it on
demand. A provider that has no data this cycle sends
`{"p": "<id>", "ok": false}` and its slot drops out of the carousel after 90 s
without affecting the others.

**Adding or removing.** Log in to (or run once) the tool and keep `auto`, or
write an explicit list such as `providers = claude, codex`. Payload keys
(`p, s, sr, w, wr, f, fr, st, ok, …`) and the per-provider details are in
[`docs/providers.md`](docs/providers.md).

## Configuration

`~/.config/toknmon/config` is a flat `key = value` file (`#` starts a comment),
re-read on every poll, so edits take effect within about a minute. All keys
are documented in [`daemon/config.example`](daemon/config.example).

| Key | Default | Meaning |
| --- | --- | --- |
| `providers` | `auto` | `auto`, or a comma-separated subset of `claude, codex, kimi, grok, zai` |
| `zai_api_key` | unset | Z.ai API key for the Z.ai page; without it the daemon uses the key opencode stores when you sign in to Z.ai |
| `device_name` | `ToknMon` | the board's Bluetooth name as set when flashing; used by the HID fallback and stale-bond repair (the legacy names `TokenMon` and `Clawdmeter` are also accepted) |
| `chime` | `off` | `on` plays a chime on the board when the Claude 5-hour session resets |
| `beep` | `off` | `on` beeps when a Claude Code attention alert arrives |
| `clock` | `off` | `auto`, `12` or `24` shows a clock in place of the "Usage" title |
| `config_dirs` | `~/.claude` | comma-separated Claude config dirs (`CLAUDE_CONFIG_DIR` setups); the plan whose usage rose most recently is shown |
| `kimi_token_url` | `https://auth.kimi.com/api/oauth/token` | OAuth endpoint for the Kimi token refresh (HTTPS only) |
| `poll_interval`, `heartbeat_interval` | `60`, `60` | polling and heartbeat periods — **read by the inherited Linux daemon only**; the macOS daemon polls every 60 s |

## Customizing animations

Every Codex and Kimi animation is a text file under `assets/animations/`: a
palette legend, a few header keys and one character per cell, with `---`
between frames. A Node script compiles them into the firmware and can export
PNG strips and GIFs:

```bash
node tools/convert_grid_animations.js                 # → firmware/src/custom_animations.h
node tools/convert_grid_animations.js --verify DIR    # PNG frame strips to check your art
node tools/convert_grid_animations.js --gif DIR       # looping GIFs like the gallery above
pio run -d firmware -e waveshare_amoled_216 -t upload # flash
```

Rules: feet on the stage's bottom row, at most 15 colors plus transparent,
corner mascots inside 28×21 cells, scenes up to 55×37. Wire a new animation
into a provider's play-list by name in `firmware/src/splash.cpp`. The
format, the rules the converter enforces and the workflow for having an AI
agent draw a scene from a short brief (how the four scenes above were made)
are in [`docs/animations.md`](docs/animations.md).

## Serial QA commands

The firmware answers commands on the USB serial console (115200 baud), so
every screen can be reached without touching the board:

```text
screen usage | screen splash [claude|codex|kimi|grok|zai]   slot 0-5   next
splash next|prev   swipe up|down|left|right   parade on|off
name [text]   screenshot   buzz
```

`./screenshot.sh out.png [port] [--screen usage|usage:<provider>|splash:<provider>]`
captures a 480×480 PNG, switching screens (and provider slot) first if asked,
and retries the transfer up to 3 times when BLE traffic stalls it. Full table in
[`docs/controls.md`](docs/controls.md#serial-qa-commands).

## Troubleshooting

The most common ones; the full list is in
[`docs/troubleshooting.md`](docs/troubleshooting.md).

| Symptom | Fix |
| --- | --- |
| Daemon never gets past startup | The clone is under `~/Documents` (or similar): grant the venv's Python access under Privacy & Security → Files and Folders, or move the clone to `~/toknmon` |
| Board stopped updating after `brew upgrade` (`Daemon: stopped` in the menu bar) | Run `./install-mac.sh` again: it rebuilds `daemon/.venv`, which an older install could tie to the Python version Homebrew just removed |
| Board missing or wrongly named in Bluetooth after a rename | Unpair and pair again; macOS caches the name with the bond |
| Two daemons fighting over the board | A Clawdmeter-era agent is still loaded: `./install-mac.sh` retires it, or `launchctl bootout gui/$(id -u)/com.user.claude-usage-daemon` |
| Kimi slot stays empty | Log in once with the Kimi Code CLI; the daemon refreshes the token from then on |
| Codex slot stays empty | Run Codex once; logs older than 7 days are ignored |
| Grok slot stays empty | Run `grok login`: the stored sign-in was rejected (`invalid_grant`), so the daemon cannot refresh the token any more |
| Z.ai slot stays empty | Sign in to Z.ai in opencode, or set `zai_api_key` in `~/.config/toknmon/config`; `daemon/.venv/bin/python daemon/claude_usage_daemon.py --detect` says where it looked |
| `No /dev/cu.usbmodem* found` when flashing | Data cable, other USB-C port, or pass the port explicitly |

## Development

```bash
pio run -d firmware -e sim && (cd firmware && .pio/build/sim/program)   # desktop simulator (SDL2)
daemon/.venv/bin/python -m pytest daemon/tests -q                       # daemon tests
node --test tools/test/ && bash tools/test/shell/test_device_name_validator.sh
bash tools/test/shell/test_sim_sticky_view.sh                           # sticky usage view (needs the sim build)
bash tools/test/shell/test_sim_codex_window.sh                          # Codex page with the 5h window + credits (needs the sim build)
pio run -d firmware -e waveshare_amoled_216                             # firmware
```

The simulator runs the full firmware loop in an SDL2 window with scenario
playback and headless captures ([`docs/simulator.md`](docs/simulator.md)).
CI builds the simulator and the 2.16 firmware and runs every test on each
push. Project layout, release flow and conventions:
[`docs/development.md`](docs/development.md); contributions:
[`CONTRIBUTING.md`](CONTRIBUTING.md).

```text
firmware/   PlatformIO project: src/ (main, ui, splash, ble, theme, hal/, boards/<name>/), sim/ scenarios
daemon/     macOS daemon (claude_usage_daemon.py, providers/, launchd template, tests/)
assets/     animation text grids, font and icon sources
tools/      converters (grid → header, official Clawd → header, PNG → LVGL), gallery script, tests
docs/       guides (install, flashing, providers, controls, animations, troubleshooting, simulator, development),
            porting/, media/ (screenshots, GIFs), odd/ (design log H0–H14)
```

## Roadmap

- Verify the inherited boards (AMOLED 1.8 / 2.06, C6 variants, LCD 1.54 / 4)
  with the multi-provider UI, or drop the ones nobody tests.
- Linux and Windows daemons with the provider model (today they are
  Clawdmeter's Claude-only versions).
- More providers (Gemini CLI, Cursor, local models) and a provider-aware
  attention alert.
- Reactive animations: mascots that react to usage pace and resets for Codex
  and Kimi the way Clawd does for Claude.

## Credits

- [Clawdmeter](https://github.com/HermannBjorgvin/Clawdmeter) by
  [Hermann Bjorgvin](https://github.com/HermannBjorgvin): the firmware
  architecture, board ports, splash engine, simulator, converters and the
  original daemons. The macOS host pieces were contributed upstream by
  [Chris Davidson](https://github.com/lorddavidson).
- **Clawd** pixel art and the Tiempos Text / Styrene B fonts are Anthropic's
  (see [License](#license)).
- Firmware libraries: [LVGL](https://lvgl.io), [NimBLE-Arduino](https://github.com/h2zero/NimBLE-Arduino),
  [ArduinoJson](https://arduinojson.org), [GFX Library for Arduino](https://github.com/moononournation/Arduino_GFX),
  [XPowersLib](https://github.com/lewisxhe/XPowersLib), [SensorLib](https://github.com/lewisxhe/SensorLib),
  [pioarduino](https://github.com/pioarduino/platform-espressif32); [Lucide](https://lucide.dev) icons.
- Host libraries: [bleak](https://github.com/hbldh/bleak), [httpx](https://www.python-httpx.org).
- [Waveshare](https://www.waveshare.com) for the ESP32-S3 Touch AMOLED boards.
- The Codex and Kimi scenes were drawn by Kimi K3 through the grid pipeline.

## License

ToknMon's code, scripts, documentation and original pixel art are released
under the **MIT License** ([`LICENSE`](LICENSE), © 2026 Edgar Ramos).

**Read [`NOTICE.md`](NOTICE.md) before redistributing.** The repository bundles
assets that are **not** covered by that license and are used without one, in
the same posture as upstream Clawdmeter (which publishes no license): the
official Clawd mascot animations, the Claude Code logo, and the generated
Tiempos Text and Styrene B font data, all Anthropic's property. The Codex,
Kimi, Grok and Z.ai mascots are original art, not official brand assets; "Codex",
"Kimi", "Grok" and "Z.ai" are trademarks of their respective owners and are used only to name the
monitored services. Fork and flash for personal use with that in mind.
