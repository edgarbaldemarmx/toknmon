# Project context

**ToknMon** is a desk-side usage monitor for AI coding assistants: an ESP32-S3
board with a small AMOLED shows the rate-limit windows of Claude Code, OpenAI
Codex CLI, Kimi Code, Grok Build CLI and the Z.ai GLM Coding Plan side by side (carousel, per-provider mascots and
scenes), fed over BLE by a host daemon running on a Mac. It derives from
[Clawdmeter](https://github.com/HermannBjorgvin/Clawdmeter) by Hermann
Bjorgvin (single-provider Claude monitor); the firmware architecture, board
ports and the hardware notes below are inherited from it and credited to that
project. ToknMon adds multi-provider polling, a configurable BLE device name,
hand-drawn Codex/Kimi/Grok/Z.ai mascots, mascot mode, the parade and gesture navigation
(design log per milestone in `docs/odd/`). Only the Waveshare ESP32-S3
Touch AMOLED 2.16 is verified with ToknMon; the other ports build but are
untested since the fork.

ESP32-S3 / ESP32-C6 firmware. Each supported board lives in its own
`firmware/src/boards/<name>/` folder and is selected via PlatformIO's
`build_src_filter`. Adding a board means dropping in a new folder + a new
`[env:...]` block — `main.cpp`, `ui.cpp`, and `splash.cpp` never see
board-specific code. See [`docs/porting/adding-a-board.md`](docs/porting/adding-a-board.md).

Seven ports today (two SoC families, five panel sizes; hardware notes inherited from Clawdmeter):

- `boards/waveshare_amoled_216/` — original Waveshare ESP32-S3-Touch-AMOLED-2.16 (CO5300, 480×480 square, CST9220 touch, IMU rotation). Build env: `waveshare_amoled_216`.
- `boards/waveshare_amoled_18/` — Waveshare ESP32-S3-Touch-AMOLED-1.8 (368×448 portrait, XCA9554 IO expander). Build env: `waveshare_amoled_18`. **Two panel revisions are auto-detected at boot** (`board_rev()` in `board_init.cpp`, enum in `board_rev.h`): original = SH8601 display + FT3168 touch (0x38); later = CO5300 display + CST816 touch (0x15). One binary drives both.
- `boards/waveshare_amoled_216_c6/` — Waveshare ESP32-C6-Touch-AMOLED-2.16 (SH8601, 480×480, CST9217 touch). Build env: `waveshare_amoled_216_c6`. ESP32-C6 SoC: single-core RISC-V, **no PSRAM**, BLE 5 only.
- `boards/waveshare_amoled_18_c6/` — Waveshare ESP32-C6-Touch-AMOLED-1.8 (368×448 portrait, SH8601, FT3168 touch, TCA9554 expander). Build env: `waveshare_amoled_18_c6`. Same panel as the S3 1.8 but on the C6 SoC. All subsystems (display, touch, BOOT + PWR buttons, battery, BLE) verified on hardware.
- `boards/waveshare_amoled_206/` — Waveshare ESP32-S3-Touch-AMOLED-2.06 (CO5300, 410×502 watch form factor, FT3168 touch, no IO expander, 32 MB flash, PCF85063 RTC, ES8311 codec). Build env: `waveshare_amoled_206`. Display, touch, battery, IMU init, and BLE verified on hardware; the ES8311 chime path is not wired up (`sound.cpp` no-ops).
- `boards/waveshare_lcd_154/` — Waveshare ESP32-S3-Touch-LCD-1.54 (ST7789, 240×240 square, CST816T touch @ 0x15). Build env: `waveshare_lcd_154`. **The first non-AMOLED port**: a plain 4-wire SPI TFT, not QSPI, and the panel has no brightness command — backlight is LEDC PWM on `LCD_BL`. **No PMU**: battery is an ADC divider on GPIO1 and `BAT_EN` (GPIO2) is a power-hold line that must be driven HIGH early in `board_init()` or the board browns out on battery. Three buttons (BOOT + GPIO5 + a PWR-role GPIO4); ES8311 chime wired up; QMI8658 populated but unused (fixed orientation, no rotation).
- `boards/waveshare_lcd_4/` — Waveshare ESP32-S3-Touch-LCD-4 (ST7701 RGB parallel, 480×480 square, GT911 touch). Build env: `waveshare_lcd_4`. **RGB-panel port**: Arduino_ESP32RGBPanel + bounce buffers (tearing fix). IO expander @ 0x24 (TCA9554 / CH32V003) must init before `gfx->begin()` or the panel stays dark; backlight is expander pin 2 (on/off only). No AXP2101 / IMU; KEY/PWR is hardware RST. Single BOOT button (GPIO 0 → Space/PTT).

Plus one non-hardware target: `boards/sim/` — **native desktop simulator** (SDL2 window, 480×480, `platform = native`). Build env: `sim`. See "Desktop simulator" below and `docs/simulator.md`.

**C6 ports have no PSRAM** — shared code gates on `BOARD_HAS_PSRAM` (absent on C6) to use `MALLOC_CAP_INTERNAL` for LVGL/splash buffers, and the `screenshot` serial command is disabled (`LV_USE_SNAPSHOT=0`), so UI changes on a C6 board must be eyeballed on hardware, not auto-captured.

The shared code calls a small HAL (`firmware/src/hal/`) that each board implements: display, touch, input, power, IMU. Optional features are guarded by `BoardCaps` (runtime) and `BOARD_HAS_*` (compile-time) rather than `#ifdef BOARD_*`.

Connects to a host daemon over BLE; the daemon polls each enabled provider (Claude usage endpoint, Codex usage endpoint with a session-log fallback, Kimi usage API, Grok billing endpoint with a log fallback, Z.ai quota endpoint) and pushes one JSON payload per provider. This file is for future Claude Code sessions to bootstrap quickly. Read this first.

## Hardware (critical pins)

### AMOLED-2.16 (original)
- Display: **CO5300** AMOLED via QSPI (CS=12, SCLK=38, SDIO0..3=4..7, RST=2)
- Touch: **CST9220** via I2C (SDA=15, SCL=14, INT=11, addr=0x5A)
- PMU: **AXP2101** on same I2C bus (addr=0x34) — battery, USB VBUS, PWR button IRQ
- IMU: **QMI8658** on same I2C bus (addr=0x6B) — accelerometer for auto-rotation
- Buttons: GPIO 0 (left → Space/voice-mode), GPIO 18 (right → app center toggle since H12; `sidebtn hid` restores Shift+Tab/mode-toggle), AXP PKEY (middle → cycle screens / brightness; on splash → cycle animations; on Focus → start / start next)

### AMOLED-1.8 (newer port)
**Two hardware revisions ship under this name; the firmware probes I2C at boot and picks drivers automatically (`board_rev()`):**
- Display: **SH8601** (original) or **CO5300** (later rev) AMOLED via QSPI (CS=12, **SCLK=11** ← different!, SDIO0..3=4..7, RST routed via XCA9554 EXIO1). Both are `Arduino_OLED` subclasses held behind one base pointer in `display.cpp`. The CO5300's 368-wide active area starts at GRAM column 16, so it gets `CO5300_COL_OFFSET 16` to center; SH8601 needs none.
- Touch: **FT3168** @ 0x38 (original) or **CST816** @ 0x15 (later rev), via I2C (SDA=15, SCL=14, INT=21). Both expose the same FocalTech-style data layout at regs 0x02..0x06, so one inline reader in `touch.cpp` serves both — only the address differs. Avoids vendoring the GPLv3 `Arduino_DriveBus` library. Revision is detected by which touch address ACKs (CST816 present ⇒ CO5300 panel).
- PMU: AXP2101 @ 0x34 (same chip as 2.16 — `XPowersLib` reused; battery is an optional kit add-on but PMU + charging circuitry are populated)
- IMU: QMI8658 @ 0x6B (same chip — initialized for I2C bus health, rotation logic disabled)
- IO expander: **XCA9554 / PCA9554** @ I2C 0x20. Gates LCD_RST, TP_RST, audio amp enable, and reads the PWR button. **`io_expander_init()` MUST run before `gfx->begin()` or `ft3168_init()`** — otherwise display/touch stay in reset and silently fail. PWR button is on EXIO4, active HIGH (verified empirically with the deleted `iox` serial debug command).
- Orientation: **fixed at 0°**. IMU auto-rotation is disabled; `rotate_strip()` / `handle_rotation_change()` are excluded via `#ifndef BOARD_AMOLED_18`.
- Buttons: GPIO 0 (BOOT → Space/voice-mode), XCA9554 EXIO4 (PWR → cycle screens; on splash → cycle animations). **No third button** (GPIO 18 button doesn't exist on this board).

### AMOLED-1.8 (C6) — `waveshare_amoled_18_c6`
ESP32-C6 sibling of the S3 1.8: same 368×448 SH8601 panel + FocalTech touch, different SoC and GPIO map. **All pins/edges below verified on hardware via temporary GPIO/IRQ scans, since Waveshare's wiki publishes no pin table and the third-party BSP's numbers were partly wrong.**
- Display: **SH8601** AMOLED via QSPI (CS=5, SCLK=0, SDIO0..3=1..4, no MCU reset pin — internal POR; effective reset is the TCA9554 power-cycle). Stock `Arduino_SH8601` init (no vendor-register patch — that's only needed on the C6 2.16).
- Touch: **FT3168** (some units FT6146) @ I2C 0x38, INT=15. Same inline FocalTech reader as the S3 1.8 (regs 0x02..0x06); no reset pin (gated by TCA9554 touch power).
- I2C bus: SDA=8, SCL=7 (shared by TCA9554, AXP2101, FT3168, QMI8658, PCF85063 RTC, ES8311 codec).
- IO expander: **TCA9554 / PCA9554** @ 0x20 — here it gates **power**, not reset: **P4 = display power, P5 = touch power, P7 = audio amp**. `io_expander_init()` runs the documented power-on sequence (P4/P5 LOW → 200 ms → HIGH) and **MUST run before `display_hal_init()`** or the panel stays unpowered. Amp (P7) left off (no audio path).
- PMU: AXP2101 @ 0x34 (owned by `power.cpp`, not `board_init` — LCD isn't on an ALDO rail here).
- IMU: QMI8658 @ 0x6B (init'd for bus health, rotation disabled).
- Orientation: **fixed at 0°**, no rotation (no PSRAM headroom).
- Buttons: **GPIO 9** (BOOT → Space/voice-mode, active LOW — *not* the docs' GPIO 0/9 guess; confirmed by scan), **AXP2101 PKEY** (PWR → cycle screens; on splash → cycle animations). The PKEY **SHORT-press IRQ fires on release** — that's the edge `power.cpp` acts on. No secondary button.

### AMOLED-2.06 (watch form factor) — `waveshare_amoled_206`
- Display: **CO5300** AMOLED via QSPI (CS=12, **SCLK=11** ← same as 1.8, SDIO0..3=4..7, RST=8 direct GPIO). 410×502 portrait. Requires **`col_offset1 = 23`** in the `Arduino_CO5300` constructor — the panel's visible viewport sits at a 22–23 column offset inside the controller's internal RAM. Without it, a vertical strip of stale/garbage content shows through on the right edge (23 was picked empirically for centering; Waveshare's reference library uses 22). The 2.16 dodges this because its 480×480 viewport fills the controller's RAM.
- Touch: **FT3168** via I2C (SDA=15, SCL=14, **INT=38, RST=9** direct GPIO, addr=0x38). Same inline FocalTech reader as the 1.8 port (no GPLv3 `Arduino_DriveBus` dependency). Coordinates verified end-to-end with the BLE reset zone.
- PMU: AXP2101 @ 0x34 (same chip as 2.16/1.8 — `XPowersLib` reused). PWR button routes through AXP PKEY IRQs (short / long / positive), same path as the 2.16 — no IO expander.
- IMU: QMI8658 @ 0x6B (initialized for I2C bus health; rotation logic disabled — fixed watch enclosure orientation).
- RTC: **PCF85063** on the same I2C bus, powered through AXP2101 for retention. Not used by the firmware but present for future features.
- Audio codec: **ES8311** + ES7210 ADC on the same I2C bus. The amp path is unverified on this board, so `sound.cpp` no-ops (same posture as the C6 1.8) — the shared `chime.cpp` engine is ready to wire up once it's tested on hardware.
- **No IO expander** despite the Waveshare wiki FAQ implying one. The schematic shows Key3/PWR wired directly to AXP2101 PWRON; touch reset and display reset are direct GPIOs. `board_init()` pulses LCD_RESET (GPIO 8) and TP_RESET (GPIO 9) before display/touch HAL init.
- Buttons: GPIO 0 (BOOT → Space/voice-mode), AXP PKEY (PWR → cycle screens; hold-to-pair). **No third button**.
- Flash: 32 MB. Uses `default_32MB.csv` partition table.

### LCD-4 — `waveshare_lcd_4`
- Display: **ST7701** 480×480 RGB parallel (DE=40, VSYNC=39, HSYNC=38, PCLK=41, R0-4=46/3/8/18/17, G0-5=14/13/12/11/10/9, B0-4=5/45/48/47/21); ST7701 init via SW SPI (CS=42, SCK=2, MOSI=1).
- Touch: **GT911** via I2C (SDA=15, SCL=7), polled (wiki INT=GPIO 16 unused). Probe 0x5D then 0x14.
- IO expander: **addr 0x24** (fallback 0x20) on the same I2C bus — must init before `gfx->begin()` (output 0xFF, config 0x3A). Backlight is expander pin 2.
- No PMU / IMU. Buttons: GPIO 0 only (BOOT → Space/PTT). KEY/PWR is EN/RST (hardware reset). GPIO 18 is display R3.
- RGB tearing fix: pass `bounce_buffer_size_px = LCD_WIDTH * 10` to `Arduino_ESP32RGBPanel`. Do not call `rgbpanel->getFrameBuffer()` after `gfx->begin()`.

## Architecture

```text
firmware/src/
  hal/                      — board-agnostic interfaces shared code calls into
    board_caps.h            — runtime BoardCaps struct (W, H, button_count, has_* flags)
    display_hal.h           — init / begin / set_brightness / draw_bitmap / tick / round_area
    touch_hal.h             — init / read(&x, &y, &pressed)
    input_hal.h             — init / is_held(PRIMARY|SECONDARY)
    power_hal.h             — init / tick / battery_pct / is_charging / pwr_pressed (edge)
    imu_hal.h               — init / tick / rotation_quadrant
  boards/
    waveshare_amoled_216/   — CO5300 + CST9220 + AXP PKEY + QMI8658 rotation
    waveshare_amoled_18/    — SH8601 + FT3168 + AXP + XCA9554 (PWR via EXIO4), no rotation
    waveshare_amoled_216_c6/— C6: SH8601 + CST9217 + AXP PKEY, no PSRAM
    waveshare_amoled_18_c6/ — C6: SH8601 + FT3168 + AXP PKEY + TCA9554 (gates power), no PSRAM
    waveshare_amoled_206/   — CO5300 + FT3168 + AXP PKEY, no IO expander, 32 MB, no rotation
    waveshare_lcd_154/      — ST7789 SPI TFT + CST816T + ADC battery (no PMU), PWM backlight
    waveshare_lcd_4/         — ST7701 RGB parallel + GT911 + expander backlight, no PMU/IMU
    sim/                    — native desktop simulator: SDL2 + Arduino shims + scenario playback
    template/               — copy this to bootstrap a new port
  main.cpp                  — setup() + loop(): HAL calls only, zero #ifdef BOARD_*
  ui.{h,cpp}                — 3-screen UI (splash, usage, bluetooth). compute_layout() picks fonts/positions from board_caps() (responsive — current breakpoint: H >= 460 → large, else compact)
  splash.{h,cpp}            — 20×20 pixel-art engine. CELL = min(W,H)/20, centered.
  ble.{h,cpp}               — NimBLE peripheral: custom data service + HID keyboard
  data.h                    — UsageData struct
  apps.{h,cpp}              — enabled-apps list (NVS `apps`, payload `ap`) and side-button mode (`side_btn`)
  focus_logic.{h,cpp}       — Focus block-timer state machine (pure C++, tested natively by tools/test/shell/test_focus_logic.sh)
  icons.h                   — icon arrays. Battery (5×) are RGB565A8 with alpha; rest are raw RGB565.
  logo.h                    — 80×80 RGB565 logo
  font_*.c                  — pre-compiled LVGL 9 bitmap fonts: Inter 80/60/29/26/22/20/17/16/15/13 (H14 design system, usage/Focus/app pages), Tiempos 56/34 and Styrene 48/28/24/20/16/14/12 (splash, pairing, legacy breakpoints), Mono 32/18 (spinner glyphs)
  splash_animations.h       — generated, do not hand-edit (official Clawd set)
  custom_animations.h       — generated, do not hand-edit (Codex/Kimi grids)
daemon/                     — macOS host daemon (claude_usage_daemon.py + providers/), launchd template, tests
tools/                      — asset converters, fetch_official_clawd.sh, tests (see tools/README.md)
docs/porting/               — adding-a-board.md, hal-contract.md, capability-flags.md
docs/simulator.md           — desktop simulator usage (controls, scenarios, env hooks)
docs/odd/                   — design log: one feature document per milestone (H0–H14)
```

Each board folder contains: `board.h` (pins, I2C addresses, `BOARD_HAS_*` flags),
`board_init.cpp` (Wire.begin + any IO expander), `display.cpp`, `touch.cpp`,
`input.cpp`, `power.cpp`, `imu.cpp`, `caps.cpp` (the `BoardCaps` instance), plus
any board-private hardware drivers (e.g. `io_expander.{h,cpp}` on AMOLED-1.8).
PlatformIO's `build_src_filter` includes shared code + one board's folder per env.

## Build / flash

```bash
pio run -d firmware -e waveshare_amoled_216                                     # build 2.16 (S3, default original)
pio run -d firmware -e waveshare_amoled_18                                      # build 1.8 (S3)
pio run -d firmware -e waveshare_amoled_216_c6                                  # build 2.16 (C6)
pio run -d firmware -e waveshare_amoled_18_c6                                   # build 1.8 (C6)
pio run -d firmware -e waveshare_amoled_206                                     # build 2.06 (S3, watch)
pio run -d firmware -e waveshare_lcd_154                                        # build 1.54 (S3, SPI TFT)
pio run -d firmware -e waveshare_lcd_4                                           # build LCD-4 (S3, RGB TFT)
pio run -d firmware -e waveshare_amoled_18 -t upload --upload-port /dev/cu.usbmodem101   # flash 1.8 on macOS
pio run -d firmware -e waveshare_amoled_216 -t upload --upload-port /dev/ttyACM0         # flash 2.16 on Linux
# C6 boards: same native USB-JTAG flashing; flag a chip mismatch ("This chip is ESP32-C6,
# not ESP32-S3") means you picked an S3 env — use a *_c6 env for C6 hardware.
```

If `pio` isn't on PATH: try `~/.platformio/penv/bin/pio` (Linux/macOS pio install) or `brew install platformio` on macOS.

On macOS prefer `./flash-mac.sh <board> [port] [--name "<bluetooth name>"]`: it builds, uploads, then sets the board's BLE name over serial (default `ToknMon`, max 18 ASCII chars, stored in NVS) and records it as `device_name` in `~/.config/toknmon/config`. `./flash-mac.sh --rename "<name>" [port]` renames without reflashing.

Device path differs by OS: `/dev/cu.usbmodem*` on macOS, `/dev/ttyACM0` on Linux. Both expose the ESP32-S3 native USB-JTAG (no boot-mode dance needed).

## Desktop simulator (`-e sim`) — develop UI without hardware

```bash
sudo apt install libsdl2-dev   # once (macOS: brew install sdl2)
pio run -d firmware -e sim && (cd firmware && .pio/build/sim/program)
```

An SDL2 window stands in for the 480×480 panel; the **full firmware loop runs
unmodified** — `main.cpp`, `ui.cpp`, `splash.cpp`, idle fade, pair gesture,
JSON parsing, usage-rate/chime logic. Only `ble.cpp`/`chime.cpp` are swapped
for stubs. How it works: `boards/sim/` implements the HAL against SDL2, thin
Arduino shims live in `boards/sim/shim/` (`millis`/`Serial`→stdio,
`heap_caps`→malloc, in-memory `Preferences`), and `ble_sim.cpp` plays back
daemon payloads from `firmware/sim/scenario.jsonl` (one JSON line per state +
optional `name`/`hold_ms`; override with `SIM_SCENARIO=<path>`).

Controls (full map in `boards/sim/board.h`): mouse = touch · space =
play/pause scenario · ←/→ = step · 1-9 = jump · d = BLE link toggle ·
b/n = BOOT/secondary buttons · p = PWR · c/-/= = charging/battery ·
s = screenshot BMP · esc = quit.

Headless screenshots (works in CI, no display):
`SDL_VIDEODRIVER=dummy SIM_AUTOSHOT_MS=6000 .pio/build/sim/program` saves
`sim-autoshot.bmp` (or `SIM_AUTOSHOT_PATH`) after 6 s and exits. Combine with
the boot-screen swap trick below to capture any screen. **The sim renders with
desktop LVGL and fake data — always do a final check on real hardware before
merging panel-related changes** (col offsets, rotation, rounding live in the
hardware boards, not shared code).

## QA your own UI changes — don't ask the user

The firmware ships a `screenshot` serial command that dumps the LVGL framebuffer. `./screenshot.sh out.png [port]` captures a PNG sized to the active display (480×480 or 368×448). **Use this on every UI iteration** — Read the PNG with the Read tool, verify the change visually, iterate. Script auto-picks the macOS/Linux default port and falls back to pio's bundled Python if pyserial isn't on the system Python.

The boot screen is `SCREEN_SPLASH` and only advances on a physical button press, so a fresh flash will sit on the splash. To screenshot the screen you're actually editing without asking the user to press a button, **temporarily change the default boot screen** in `main.cpp` (search for `ui_show_screen(SCREEN_SPLASH);`) to `SCREEN_USAGE` / `SCREEN_CONTROLLER` / `SCREEN_BLUETOOTH`, do your iteration, then revert before committing.

## Critical gotchas

1. **CO5300 cannot rotate.** Its MADCTL only supports axis flips, not column/row exchange. Rotation is done by **CPU pixel remapping inside `display_hal_draw_bitmap`** in `boards/waveshare_amoled_216/display.cpp`. We use **PARTIAL render mode with strip rotation** (small 480×40 strips, fast). On rotation change → AMOLED brightness flash → force redraw (handled inside `display_hal_tick`).
2. **OPI PSRAM** required: `board_build.arduino.memory_type = qio_opi` in platformio.ini. Without this, `MALLOC_CAP_SPIRAM` returns NULL and the screen is black.
3. **pioarduino platform required.** GFX Library for Arduino needs Arduino Core 3.x (`esp32-hal-periman.h`), not the 2.x that standard `espressif32` ships. We pin `pioarduino/platform-espressif32` 55.03.38-1.
4. **LVGL 9 font patching.** `lv_font_conv` outputs LVGL 8 format. Must remove `#if LVGL_VERSION_MAJOR >= 8` guards, drop `.cache` field, add `.release_glyph`, `.kerning`, `.static_bitmap`, `.fallback`, `.user_data`. Without patching, fonts render invisible. Full regeneration recipe: `docs/fonts.md`.
5. **Touch reading is centralized inside each board's `touch.cpp`.** The HAL `touch_hal_read()` is called once per loop from `my_touch_cb`; the board's implementation owns its latched `touch_pressed/x/y` state. Don't call the underlying controller from anywhere else — CST9220's `getPoint()` etc. do a full I2C transaction and concurrent callers consume each other's data.
6. **Even-aligned flush regions.** `display_hal_round_area` (called from `rounder_cb`) is what each board uses to enforce this. Required on CO5300, harmless on SH8601.
7. **Touch axis swap/mirror is per-board.** The 2.16's CST9220 needs `setSwapXY(true)` + `setMirrorXY(true, false)` — applied inside `boards/waveshare_amoled_216/touch.cpp::touch_hal_init()`. New ports apply their own.
8. **LVGL RGB565A8 is planar.** `w*h` RGB565 pixels followed by `w*h` alpha bytes; `data_size = w*h*3`, `stride = w*2`. Use `init_icon_dsc_rgb565a8()` for icons that overlap non-uniform backgrounds (e.g. battery over splash). Lucide source PNGs are black-on-transparent — converter must tint to white or icons render invisible. See `tools/png_to_lvgl.js`.
9. **Per-board pre-init is `board_init()`.** Each board's `board_init.cpp` brings up `Wire` and any reset-gating IO expander BEFORE `display_hal_init()`. Skipping the IO expander release on AMOLED-1.8 leaves SH8601 + FT3168 in reset and they silently fail to probe. Same for LCD-4: expander @ 0x24 must run before `gfx->begin()` or the ST7701 stays dark.
10. **No `#ifdef BOARD_*` in shared code.** The whole point of the refactor — if you're about to add one, you probably want a `BoardCaps` field or a per-board file instead. See `docs/porting/capability-flags.md`.
11. **LCD-4 RGB bounce buffers.** `Arduino_RGB_Display` DMA-scans PSRAM. Pass `bounce_buffer_size_px = LCD_WIDTH * 10` so ESP-IDF allocates SRAM bounce buffers. Do not call `rgbpanel->getFrameBuffer()` after `gfx->begin()` — it constructs a second RGB panel and crashes.
12. **LCD-4 has only one user button (GPIO 0 / BOOT).** GPIO 18 is display R3. KEY/PWR is EN/RST (hardware reset). Hold-to-pair and PWR-short animation/brightness cycling are unavailable; tap the panel to toggle splash ↔ usage.

## Icons

`tools/png_to_lvgl.js <input.png> <symbol> [W_MACRO] [H_MACRO] [--tint=RRGGBB | --no-tint]` converts an alpha PNG to RGB565A8. Default tint is white (`0xFFFFFF`) — necessary for Lucide PNGs. Splice output into `firmware/src/icons.h` and use `init_icon_dsc_rgb565a8()` in ui.cpp. Currently only the 5 battery icons use this format; the rest are still raw RGB565 baked over the panel background, fine because they live inside opaque zones.

## Splash animations

17 official Anthropic Clawd animations (core poses + persona scenes). The
source GIFs/Lottie files are **not committed** (they are Anthropic's assets);
`tools/fetch_official_clawd.sh` downloads them on demand into the git-ignored
`research/clawd-official/`, and the generated header is what ships. Pipeline:

```bash
bash tools/fetch_official_clawd.sh              # once → research/clawd-official/ (git-ignored)
node tools/convert_official_clawd.js            # → firmware/src/splash_animations.h
node tools/convert_official_clawd.js --verify DIR   # + per-animation PNGs for eyeballing
node tools/convert_official_clawd.js --src DIR  # sources fetched elsewhere
```

Requires ImageMagick; Laptop and Soccer convert from their Lottie exports
(crisp) rather than GIFs. Frames are bounding-box crops on the official 55×37
art stage (ox/oy = stage offset — every animation shares one idle-Clawd
position, so transitions are seamless), one byte per cell into a per-animation
≤16-color RGB565 palette (index 0 = background, true black), per-frame hold ms
with duplicates collapsed (~400 KB total). The converter also: detects each
animation's **loop region** (gait cycles, scene middles; sailing scene's is
located by cross-matching the standalone sailing-loop asset, which is not
emitted), synthesizes the **eyes** (transparent holes in the source GIFs) as
`#141413` ink via border flood-fill, and applies two contrast recolors
(trumpet notes → ivory, magnifier fedora → gray) via component analysis.

The splash engine (`splash.cpp`) plays intro → loop → outro on a **60×60
stage** (`SPLASH_GRID`, cell = min(W,H)/60 → 8 px on 480, 6 px on 368, 4 px on
240): loops hold until released (walk arrival, scene timer, rotation), so
switches always pass through the shared idle pose. Walkers translate with
foot-locked per-frame schedules and mirror when heading left. Usage-rate
groups pick animations by name; the same rate drives the **corner mascot** on
the usage screen (`splash_mascot_*`, PSRAM boards; C6 falls back to the static
`clawd_still.h` icon) — idle stills, rate-scaled acts, and walk-off/lurk/
walk-back trips. Default boot screen.

**Where the animations come from / finding new ones:** all assets are plain
files under `https://claude.ai/images/clawd/{core,persona}/…` — static assets
are not Cloudflare-gated, only HTML routes are. The asset server returns a
real GIF for a valid filename and an HTML catch-all (both HTTP 200) otherwise,
so **name probing works**: fetch `Clawd-<Name>.gif` and check the magic bytes.
Seven current animations are referenced by no shipped bundle and were found
exactly this way (Anthropic stages seasonal drops — Soccer appeared for the
World Cup). To hunt for new ones: run `tools/fetch_official_clawd.sh`
(extend its `PROBE` list; a hit must then be added to its `KNOWN` list and to
the `ANIMS` catalog in `tools/convert_official_clawd.js`), and grep a fresh
Claude desktop .deb's `ion-dist/` bundles for `/images/` paths. The Lottie
exports (Laptop, Soccer) come from the same bundles via the assets proxy;
the converter prefers them over the antialiased GIF rescales.

### Custom animations (grid pipeline)

Hand-authored art (the Codex, Kimi, Grok and Z.ai corner mascots) lives as text grids in
`assets/animations/<provider>.<role>.txt` and compiles into
`firmware/src/custom_animations.h` (generated, do not hand-edit):

```bash
node tools/convert_grid_animations.js                 # → firmware/src/custom_animations.h
node tools/convert_grid_animations.js --verify DIR    # + one PNG frame strip per animation
node --test tools/test/                               # converter unit tests
```

File format: `name:`, `origin: <x> <y>` (stage cell of grid column 0 / row 0),
`palette:` followed by legend lines `<char> = transparent|#RRGGBB` (exactly one
transparent entry, up to 15 colors), optional `hold: <ms>` and `loop: <a>-<b>`
(inclusive), then grid rows; `---` separates frames and may carry `hold=<ms>`
for the frame that follows plus a trailing `# comment`. Lines starting with `#`
are comments. The converter crops to the union bounding box and emits the
same `splash_anim_def_t` layout as the official set, so the engine treats
both tables as one catalog (`anim_count()` / `anim_at()` in `splash.cpp`).

Rules it enforces: feet on stage row 36 (`oy + h == 37`), uniform frame size,
≤ 15 colors + transparent, loop inside the frame range; it warns on edge snap
(`ox == 0` / `ox + w == 55`) and on art larger than the 28×21-cell mascot
envelope. **Index 0 is opaque black on the full splash but transparent on the
corner mascot**, so visible black ink must be a real color (`#141413`). Keep
idle and act files at the same left edge (`ox`): the corner mascot is
bottom-left anchored and ignores `ox`/`oy`, so differing crops would shift
the character between idle and act.

The three `<provider>.bike` grids (H4) are the mascots on a mountain bike:
frames 0/5 coast, 1-4 are one pedal revolution with the 4-spoke wheels
stepping 45° per frame; they are wired into the busy `GROUP_NAMES` slots
(Claude's bike is also a corner act), and the bike metal is ivory because a `#141413` frame
would vanish into the splash's opaque-black index 0.

Corner mascots are per provider (`MASCOT_SPECS` in `splash.cpp`: idle, walk
gait, acts per usage-rate group, lurk). Since H10, Codex, Kimi and Grok hold
a Clawd-sized corner icon (`<provider>.icon`, ~24×18 cells, frame 0 still,
then a blink) whose only corner act is that blink; their small splash acts
stay on the splash, and `splash_step()` skips `*.icon` entries when it walks
the catalog. `ui.cpp` calls `splash_mascot_set_provider()` when the
carousel changes view, and `splash_mascot_set_trips(false)` unless the
two-bar layout is up, because the full-size lurk peeks in over the lower
module (credit panel, 5h block or Fable grid); Codex, Kimi and Grok have no walk gait, so they only
ever act in place. The corner buffer is sized
from the largest frame across all specs at create time and `mas_render()`
refuses (and logs once) any frame that would not fit.

### Usage carousel and the Fable view (H10)

The usage view pages *views*, not providers (`VIEW_ORDER` in `ui.cpp`:
Claude, Fable, Codex, Kimi, Grok, Z.ai). View ids are fixed in `ui.h`
because the NVS pick, serial `slot N` and `SIM_SLOT` carry them: 0-3 are the
first four provider slots, `UI_VIEW_FABLE = 4`, `UI_VIEW_ZAI = 5` (provider
slot 4); `view_provider()` / `provider_view()` in `ui.cpp` convert, so never
index `slots[]` with a view id. A provider added later takes the next free
view id and never renumbers an existing one
(`tools/test/shell/test_sim_zai_view.sh`). It never moves on its own: tap, horizontal swipe and serial
`next` / `slot 0-5` pick a view, which `pick_view()` stores in NVS
(`clawdmeter` / `slot`) and `ui_init()` restores; a picked view that goes
stale or reports `ok:false` stays on screen with its last values. At boot,
until the picked view has data, the first view with data stands in. The
Fable view is Claude's model-scoped weekly limit (`f`/`fr`, label `fl`)
drawn by `draw_clawds()` as a 5×4 grid of 12×8-cell Clawd glyphs at scale 4
(one glyph per 5 %, H14) written straight into the canvas buffer; it exists
only while Claude's payload carries the limit and the board has the canvas,
otherwise Claude keeps the dense three-bar layout (C6). A Claude payload with
the weekly window and the limit but no `s` (verified Ultra accounts have no
five-hour limit) is `fable_merged()`: the Claude view draws the limit as a
`FABLE · WEEKLY` block in the 5h block's place (module layout on every board),
the Fable view is not offered, and a picked Fable view shows Claude while the
pick stays in NVS for when the window returns. `SIM_SLOT=0-5` seeds the pick
in the simulator; `firmware/sim/no-session.jsonl` is the gallery data without
the five-hour window.

### Design system (H14)

Usage pages, the app center and Focus follow the user's design package
(`docs/odd/toknmon-h14-ui-redesign.md`, L9–L17): tokens in `theme.h`
(`UI_BG 0x0B0F14`, `UI_SURFACE`, `UI_DIVIDER`, `UI_TRACK`, `UI_TEXT`,
`UI_MUTED`; accents Claude terracotta, Codex monochrome, Kimi pastel blue,
Grok silver, Z.ai lime, Focus amber), Inter faces (`docs/fonts.md`), and one usage
module in `ui.cpp` (`MOD_*` constants in 480-px design coordinates scaled by
`L.sx/L.sy`, text placed by baseline through `text_top()`): header (title,
corner mascot, clock, provider label, battery, rule), figure row (80 px value,
`%`, inline `WEEKLY USAGE`, `used`), 22 px bar, reset line, then the credit
panel (Codex), the `CURRENT · 5H` block (Claude, Kimi, Z.ai), the remaining line
(Grok) or the Clawd grid (Fable), and a footer dot + status verb. Codex on a
plan with the five-hour window and reset credits held or used gets both
(`LOW_WINDOW_CREDITS`): a compact 5h block with the reset in its label over a
credit row and its expiry line (`MOD_CWIN_*` / `MOD_MINI_*`; scenario
`firmware/sim/codex-5h.jsonl`, test `test_sim_codex_window.sh`). The dot
grids of H5/H10 are gone; the splash keeps pure black.

### Mascot mode and parade (H6)

The default splash is Claude's (rate groups, PWR walks the whole catalog).
`splash_set_provider(slot)` pins it to one provider's play-list instead
(`PROVIDER_SETS` in `splash.cpp`: Codex = idle, dots, think, bike; Kimi =
idle, glow, sleep, bike; Grok = idle, look, bike; Z.ai = idle, zip, bike): entries play in order (intro → loop for
`SCENE_LOOP_MS` → outro → next), PWR advances within the list, the rate pick
is a no-op, and a `styrene_20` label in the provider accent names the
provider top-center. Claude or `-1` restores the default — the boot path
never calls it. The UI opens mascot mode on a long-press of the usage view
(`ui_show_mascot(view_provider(visible_view))`); a vertical swipe goes back to usage, and
`ui_show_screen()` resets the provider and stops the parade on every
non-splash screen. Gestures (H7): one `LV_EVENT_GESTURE` handler on the
screen object (gestures bubble up from the splash root and the usage
container) feeds `ui_handle_swipe(dir)` — vertical toggles splash ↔ usage,
horizontal is next/prev animation (`splash_next`/`splash_prev`, within the
provider set in mascot mode) or next/prev provider — and a tap on the splash
now steps the animation instead of leaving. LVGL 9 still emits
SHORT_CLICKED/CLICKED after a GESTURE on the same press, so `gesture_seen`
(set in the gesture handler, cleared on the indev `LV_EVENT_PRESSED`) makes
the tap and long-press handlers ignore a swipe; serial `splash next|prev`
and `swipe up|down|left|right` drive the same handlers. The provider sets
end with the full-screen scenes (`codex.scene.wave/rain`,
`kimi.scene.night/orbit`, `grok.scene.stars/build`); a name missing from the catalog is skipped and
logged once. The parade (`splash_parade_start(fresh[])`) rotates the
fresh slots every `PARADE_PROVIDER_MS` (20 s), Claude included with its
rate-group pick; `ui_parade_start()` builds the mask; it never runs on its own (the idle
timer was removed in H9 so the meter stays up until the user touches it),
only through serial `parade on` / `SIM_PARADE`; the parade ends on a
vertical swipe, taps only step its current animation. QA without hands: serial `screen splash
codex|kimi|claude` and `parade on|off` (`./screenshot.sh out.png [port]
--screen splash:codex`); in the sim, `SIM_SPLASH_PROVIDER=codex` and
`SIM_PARADE=1` (the parade needs fresh slots, so pair it with a
multi-provider scenario via `SIM_SCENARIO`).


## Maintainer notes

- ToknMon is a personal project by Edgar (github.com/edgarbaldemarmx). Issues and PRs are welcome but there is no support commitment.
- The Waveshare ESP32-S3 Touch AMOLED 2.16 is the only hardware verified with ToknMon; every other board folder is inherited from Clawdmeter and compiles but is untested since the fork. Say so in docs rather than implying support.
- Documentation, code comments, commit messages and task documents are written in English.
- Commits follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:` …), one reviewable work unit per commit, tests and docs alongside the behavior.
- Feature work is tracked in `docs/odd/<feature>.md` (objective, scope, checklist, verification evidence). Read the latest one before resuming a milestone.
- Keep "Clawdmeter" only in attribution and in legacy-compatibility constants (NVS namespaces `clawd`/`clawdmeter`, `LEGACY_DEVICE_NAMES`, the legacy config dir); the Linux/Windows daemons and installers are inherited, Claude-only and untested — do not rebrand them, just keep their header note.

## Recent session highlights

- **AMOLED-1.8 chime verified on hardware + EXIO2 touch-kill fix (2026-07-13).** The 1.8's `amp_enable` hook drove both GPIO 46 and XCA9554 EXIO2 ("the unused one is harmless") — but pulling EXIO2 low takes the FT3168 off the I2C bus (chip stops ACKing; IDF reports it as `ESP_ERR_INVALID_STATE`, which reads like a driver wedge and cost a long I2S red-herring chase). Amp enable is GPIO 46 only; EXIO2 must stay HIGH. Chime, touch, buttons, and BLE bond persistence all verified on a real 1.8.
- **Device-abstraction refactor (2026-05-18).** All board-conditional code moved out of shared files into `boards/<name>/` and behind a HAL in `hal/`. ~30 `#ifdef BOARD_*` blocks went to zero. UI is responsive via `compute_layout()` driven by `board_caps()`. New ports add a folder + a PlatformIO env — no shared file edits.
- Added second board port: Waveshare AMOLED-1.8 (368×448 portrait, SH8601, FT3168, XCA9554 IO expander).
- Migrated from Panlee SC01 Plus (480×320 IPS) to Waveshare 2.16" AMOLED (480×480 square). Full hardware/library swap.
- Added IMU auto-rotation, battery indicator, USB-state-aware screen switching.
- Added splash screen with scraped pixel-art animations and 3-button physical input layout.
- Fonts and icons re-scaled ~1.9× for the higher-DPI panel.
- All UI margins widened to 20px to clear the rounded display corners.
- Battery icons converted to RGB565A8 alpha so they blend cleanly over the splash animations.

## Daemon / host side

**macOS (the ToknMon daemon):** `daemon/claude_usage_daemon.py` (Python, bleak/CoreBluetooth) with one module per provider under `daemon/providers/` (`claude.py` OAuth usage endpoint, `codex.py` ChatGPT `wham/usage` with Codex's own sign-in every 5 min, local session logs as the fallback, `kimi.py` usage API with token refresh, `grok.py` billing endpoint with Grok's token, refreshed under Grok's own `auth.json.lock` when expired, and a `~/.grok/logs/unified.jsonl` fallback under 6 h old, `zai.py` Z.ai's quota endpoint every 5 min with the API key from `zai_api_key` or from opencode's credential database, which it only reads). `install-mac.sh` creates `daemon/.venv` from `daemon/requirements-macos.txt`, renders `daemon/com.toknmon.daemon.plist` into `~/Library/LaunchAgents/com.toknmon.daemon.plist` (logs: `~/Library/Logs/toknmon.{out,err}.log`) and walks the config prompts; `--yes --no-prime [--providers a,b] [--device-name N]` runs it non-interactively. Config: `~/.config/toknmon/config` (keys in `daemon/config.example`, re-read every poll). On first start the daemon copies a Clawdmeter-era `~/.config/claude-usage-monitor/{config,ble-address}` into the new dir (`migrate_legacy_config()`, never deletes) and the installer boots out the legacy `com.user.claude-usage-daemon` agent, parking its plist under `~/.config/toknmon/legacy/`. Tests: `daemon/.venv/bin/python -m pytest daemon/tests -q`. The daemon finds the board by service UUID; `device_name` (default `ToknMon`, legacy `TokenMon`/`Clawdmeter` always accepted) only matters for the HID fallback and the stale-bond repair via `blueutil`. The attention-card hook (`daemon/attention-hook.sh`) still drops its flags in `~/.config/claude-usage-monitor` and the daemon reads them there.

**Linux (inherited from Clawdmeter, Claude-only, untested with ToknMon):** Bash daemon (`daemon/claude-usage-daemon.sh`) reads OAuth token, polls Anthropic API, sends JSON over BLE GATT. Run with `systemctl --user start claude-usage-daemon`. The unit file's `ExecStart` is the absolute path to the script — repoint it when switching between the worktree and the main checkout. Windows (`daemon/*_windows.py`, `install-windows.ps1`) is in the same inherited state.

**Discovery & resilience (Linux daemon):**

- Connects by name (`"Clawdmeter"`, the upstream default) on first run, caches resolved MAC at `~/.config/claude-usage-monitor/ble-address`. ESP32 BLE addresses are factory-burned per-chip, so swapping any board invalidates the cache.
- On connect failure: cache is dropped AND device is removed from bluez (`bluetoothctl remove`) so the next scan won't re-pick a dead MAC. Multi-candidate scans pick `head -1` and let the failure cycle converge.
- `POLL_INTERVAL=60` (override with `poll_interval = N` in the config, re-read every tick; or the `POLL_INTERVAL` env var), `heartbeat_interval` (default 60; replays the last payload with aged `sr`/`wr`/`t` so the firmware's 90s `DATA_FRESH_MS` never lapses when polling slower than that; the device has no timer and no tap-to-refresh, its only refresh request is once per connection at cold start), `TICK=5`. Inner loop wakes every 5s to detect disconnects fast; polls Anthropic when the poll interval elapsed OR when ESP fires a refresh request; otherwise heartbeats when the heartbeat interval elapsed since the last write.
- **Heartbeat side effects (known, not bugs):** (1) `usage_rate.cpp` samples every payload, so with a 300s poll and 60s heartbeat its 6-slot ring mostly holds identical values and `usage_rate_group()` skews toward Idle. This only affects which splash animation is picked, never the bars, percentages, countdowns, or chime. (2) The chime cannot re-fire on a replay: `usage_rate_sample` only reports a reset on a >5-point drop in session %, and a heartbeat sends the identical value. (3) Aged `sr`/`wr` clamp at 0 in the daemon, so the label reads "Resets in 0m" (not "---") for up to one poll interval around a reset boundary.

**GATT characteristics on service `4c41555a-...0001`:**

- `...0002` RX — daemon writes JSON usage payload here.
- `...0003` TX — firmware notifies ack/nack (daemon doesn't subscribe).
- `...0004` REQ — firmware fires `0x01` notify in `onSubscribe` if `has_received_data` is false. Daemon subscribes via `setsid bash -c "stdbuf -oL dbus-monitor … | awk …"`; awk drops a flag file the inner loop picks up. See the `feedback_dbus_monitor_pipe` memory for the three subtle gotchas (pipe buffering, busctl-exits race, `wait` blocking on pipeline jobs).
