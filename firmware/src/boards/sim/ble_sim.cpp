// BLE stub + scenario playback. Implements ble.h without any transport: a
// JSONL scenario file stands in for the daemon, delivered through the same
// ble_has_data()/ble_next_packet() queue main.cpp drains on hardware — so
// JSON parsing, usage-rate tracking, and the chime trigger all run for real.
// A state with "hold_ms":0 is delivered together with the state that follows
// it (same main-loop pass), mirroring the daemon's back-to-back provider
// writes, so the RX-queue draining path is exercised in the sim too.
#include "../../ble.h"
#include "../../ui.h"
#include "sim_platform.h"
#include <Arduino.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_STATES 64
#define MAX_LINE   512

struct SimState {
    char json[MAX_LINE];
    char name[32];
    uint32_t hold_ms;
};

static SimState states[MAX_STATES];
static int      n_states = 0;
static int      cur = 0;
static bool     playing = true;
static bool     connected = true;
static uint32_t delivered_ms = 0;

// Indices of states queued for main's next poll (mirrors the hardware RX queue).
static int      queue[BLE_RX_QUEUE_DEPTH];
static int      q_head  = 0;
static int      q_count = 0;

static void enqueue(int idx) {
    if (q_count >= BLE_RX_QUEUE_DEPTH) return;
    queue[(q_head + q_count) % BLE_RX_QUEUE_DEPTH] = idx;
    q_count++;
}

// Queue `cur`, then every state chained to it with hold_ms == 0 (advancing
// cur). Bounded by the queue depth so an all-zero scenario cannot spin.
static void enqueue_chain(void) {
    enqueue(cur);
    while (n_states > 1 && states[cur].hold_ms == 0 && q_count < BLE_RX_QUEUE_DEPTH) {
        cur = (cur + 1) % n_states;
        enqueue(cur);
    }
}

static const char* FALLBACK[] = {
    "{\"name\":\"fresh\",\"s\":3.0,\"sr\":295,\"w\":12.0,\"wr\":9000,\"st\":\"allowed\",\"ok\":true}",
    "{\"name\":\"mid\",\"s\":48.0,\"sr\":150,\"w\":35.0,\"wr\":7200,\"st\":\"allowed\",\"ok\":true}",
    "{\"name\":\"high\",\"s\":92.0,\"sr\":30,\"w\":71.0,\"wr\":4600,\"st\":\"allowed\",\"ok\":true}",
    "{\"name\":\"reset+chime\",\"hold_ms\":4000,\"s\":2.0,\"sr\":298,\"w\":72.0,\"wr\":4500,\"st\":\"allowed\",\"c\":true,\"ok\":true}",
};

static void add_state(const char* line) {
    if (n_states >= MAX_STATES) return;
    size_t len = strlen(line);
    while (len && (line[len - 1] == '\n' || line[len - 1] == '\r')) len--;
    if (!len || line[0] == '#') return;   // blank lines / comments
    SimState* s = &states[n_states];
    if (len >= MAX_LINE) len = MAX_LINE - 1;
    memcpy(s->json, line, len);
    s->json[len] = 0;
    s->hold_ms = 3000;
    snprintf(s->name, sizeof(s->name), "state %d", n_states + 1);
    // "name" and "hold_ms" ride along in the payload; main's parse_json
    // ignores unknown keys so the line is delivered as-is.
    JsonDocument doc;
    if (deserializeJson(doc, s->json) == DeserializationError::Ok) {
        s->hold_ms = doc["hold_ms"] | 3000;
        const char* nm = doc["name"] | (const char*)NULL;
        if (nm) snprintf(s->name, sizeof(s->name), "%s", nm);
    }
    n_states++;
}

static void load_scenario(void) {
    const char* tries[] = { getenv("SIM_SCENARIO"), "sim/scenario.jsonl",
                            "firmware/sim/scenario.jsonl", "../sim/scenario.jsonl" };
    FILE* f = NULL;
    for (const char* t : tries) {
        if (!t) continue;
        f = fopen(t, "r");
        if (f) { printf("[sim] scenario: %s\n", t); break; }
    }
    if (f) {
        char line[MAX_LINE];
        while (fgets(line, sizeof(line), f)) add_state(line);
        fclose(f);
    }
    if (!n_states) {
        printf("[sim] no scenario file found — using built-in states\n");
        for (const char* l : FALLBACK) add_state(l);
    }
}

static void refresh_title(void) {
    char t[96];
    snprintf(t, sizeof(t), "ToknMon sim — %s[%d/%d] %s %s",
             connected ? "" : "(disconnected) ",
             cur + 1, n_states, states[cur].name,
             playing ? "\xE2\x96\xB6" : "\xE2\x8F\xB8");
    sim_display_set_title(t);
}

// SIM_SLOT=0-5 (see board.h) seeds the picked usage view in the in-memory
// NVS before ui_init() restores it, the headless stand-in for a swipe.
static void seed_picked_view(void) {
    const char* slot = getenv("SIM_SLOT");
    if (!slot) return;
    Preferences prefs;
    prefs.begin(UI_SLOT_NVS_NAMESPACE, false);
    prefs.putUChar(UI_SLOT_NVS_KEY, (uint8_t)atoi(slot));
    prefs.end();
}

void ble_init(void) {
    seed_picked_view();
    load_scenario();
    enqueue_chain();
    refresh_title();
}

// Headless QA hooks (see board.h): SIM_SPLASH_PROVIDER=claude|codex|kimi|grok|zai
// opens mascot mode for that provider, SIM_PARADE=1 starts the parade,
// SIM_SCREEN=apps|focus opens the app center / Focus,
// SIM_FOCUS=start|paused|done drives a Focus block. They
// make the same calls as the serial `screen splash <p>` / `parade on`
// commands, once the first scenario payloads have landed (the parade needs a
// fresh slot, so it keeps trying until one is).
// SIM_NEXT=<n> pages the usage carousel n times, one step every 300 ms from
// 2 s on (serial `next`, the headless stand-in for taps).
static void apply_paging_hook(void) {
    static int left = -1;
    static uint32_t next_ms = 2000;
    if (left < 0) {
        const char* n = getenv("SIM_NEXT");
        left = n ? atoi(n) : 0;
    }
    if (left <= 0 || millis() < next_ms) return;
    next_ms = millis() + 300;
    left--;
    if (!ui_carousel_next()) printf("[sim] SIM_NEXT: nothing to page to\n");
}

static void apply_env_hooks(void) {
    apply_paging_hook();
    static bool done = false;
    if (done || millis() < 1000) return;
    const char* parade = getenv("SIM_PARADE");
    if (parade && atoi(parade) > 0) {
        done = ui_parade_start();
        return;
    }
    done = true;
    // SIM_SCREEN=apps|focus opens that screen (serial `screen apps|focus`);
    // SIM_FOCUS=start|paused|done then starts a block / starts and pauses
    // it / ends it right away (serial `focus start` / `focus pause` /
    // `focus finish`) so the running, paused and done states can be
    // captured headless.
    const char* screen = getenv("SIM_SCREEN");
    if (screen) {
        if (strcmp(screen, "apps") == 0)       ui_show_screen(SCREEN_APPS);
        else if (strcmp(screen, "focus") == 0) ui_show_screen(SCREEN_FOCUS);
        else printf("[sim] SIM_SCREEN=%s: unknown screen (apps|focus)\n", screen);
    }
    const char* fx = getenv("SIM_FOCUS");
    if (fx) {
        ui_focus_command("start");
        if (strcmp(fx, "done") == 0)        ui_focus_command("finish");
        else if (strcmp(fx, "paused") == 0) ui_focus_command("pause");
        else if (strcmp(fx, "start") != 0)  printf("[sim] SIM_FOCUS=%s: unknown (start|paused|done)\n", fx);
    }
    const char* prov = getenv("SIM_SPLASH_PROVIDER");
    if (!prov) return;
    for (int i = 0; i < PROVIDER_COUNT; i++)
        if (strcmp(prov, provider_short(i)) == 0) { ui_show_mascot(i); return; }
    printf("[sim] SIM_SPLASH_PROVIDER=%s: unknown provider (claude|codex|kimi|grok|zai)\n", prov);
}

void ble_tick(void) {
    apply_env_hooks();
    if (!connected || q_count > 0 || !playing || n_states == 0) return;
    if (millis() - delivered_ms >= states[cur].hold_ms) {
        cur = (cur + 1) % n_states;
        enqueue_chain();
        refresh_title();
    }
}

ble_state_t ble_get_state(void) {
    return connected ? BLE_STATE_CONNECTED : BLE_STATE_DISCONNECTED;
}
const char* ble_get_device_name(void) { return "ToknMon (sim)"; }
const char* ble_get_mac_address(void) { return "00:51:4D:00:00:01"; }

void ble_clear_bonds(void) { printf("[sim] pair gesture completed — bonds cleared\n"); }
bool ble_has_bonds(void)   { return true; }

bool ble_has_data(void) { return connected && q_count > 0; }
bool ble_next_packet(char* out, size_t cap) {
    if (!connected || q_count == 0 || !out || cap == 0) return false;
    snprintf(out, cap, "%s", states[queue[q_head]].json);
    q_head = (q_head + 1) % BLE_RX_QUEUE_DEPTH;
    q_count--;
    delivered_ms = millis();
    return true;
}
void ble_send_ack(void)  {}
void ble_send_nack(void) { printf("[sim] payload NACKed — check the scenario JSON\n"); }
void ble_request_refresh(void) {}
void ble_set_battery_level(int pct) { (void)pct; }

void ble_keyboard_press(uint8_t key, uint8_t modifier) {
    printf("[sim] HID press key=0x%02X mod=0x%02X\n", key, modifier);
}
void ble_keyboard_release(void) { printf("[sim] HID release\n"); }

// ---- Playback controls (called from the sim_platform event pump) ----
void sim_playback_toggle(void) {
    playing = !playing;
    delivered_ms = millis();   // restart the hold timer on resume
    refresh_title();
}
void sim_playback_step(int dir) {
    if (!n_states) return;
    playing = false;
    cur = (cur + dir + n_states) % n_states;
    q_head = 0; q_count = 0;
    enqueue(cur);
    refresh_title();
}
void sim_playback_jump(int idx) {
    if (idx < 0 || idx >= n_states) return;
    playing = false;
    cur = idx;
    q_head = 0; q_count = 0;
    enqueue(cur);
    refresh_title();
}
void sim_playback_toggle_link(void) {
    connected = !connected;
    refresh_title();
}
