#pragma once

// Native desktop simulator "board" — an SDL2 window standing in for the
// 480×480 AMOLED so shared code (main.cpp, ui.cpp, splash.cpp) can be
// developed without hardware. No pins here, just geometry and the key map.
//
//   mouse / left-drag    touch (tap toggles splash <-> usage)
//   space                play/pause scenario playback
//   left / right         step one scenario state (pauses playback)
//   1..9                 jump to scenario state N (pauses playback)
//   d                    toggle BLE connected/disconnected
//   b (hold)             PRIMARY button  (BOOT — HID Space PTT on hardware)
//   n                    SECONDARY button (side button: app center <-> last
//                        app; HID Shift+Tab when side_btn = hid, as on hardware)
//   p                    PWR button (short press; hold ~3s + release = pair)
//   c                    toggle charging       - / =   battery down / up 5%
//   u                    toggle no battery (USB power only → plug-zap icon)
//   s                    save screenshot BMP to the current directory
//   esc / window close   quit
//
// Scenario: sim/scenario.jsonl (relative to the firmware/ dir), overridable
// with SIM_SCENARIO=<path>. One JSON object per line — the daemon payload
// plus optional "name" and "hold_ms" (default 3000). Lines starting with #
// are comments. Missing file → a small built-in state list.
//
// Headless / CI: SDL_VIDEODRIVER=dummy SIM_AUTOSHOT_MS=<ms> saves a
// screenshot (SIM_AUTOSHOT_PATH, default sim-autoshot.bmp) after <ms> and
// exits. SIM_SPLASH_PROVIDER=claude|codex|kimi|grok|zai opens mascot mode for that
// provider at ~1 s; SIM_PARADE=1 starts the mascot parade as soon as a
// provider slot is fresh (pair it with a multi-provider scenario to see the
// hand-off). Both do what the serial `screen splash <p>` / `parade on`
// commands do on hardware (ble_sim.cpp). SIM_SLOT=0-5 starts with that
// usage view picked (4 = Fable, 5 = Z.ai) (as if the user had swiped to it before a reboot);
// SIM_NEXT=<n> then pages the carousel n times from ~2 s on (serial `next`).
// SIM_SCREEN=apps|focus opens the app center / Focus at ~1 s (serial `screen
// apps|focus`); SIM_FOCUS=start|done then starts a block or finishes one at
// once (serial `focus start` / `focus finish`).

#define BOARD_NAME  "Simulator 480x480"
#define LCD_WIDTH   480
#define LCD_HEIGHT  480
