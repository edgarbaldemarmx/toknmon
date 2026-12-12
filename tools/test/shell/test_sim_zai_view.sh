#!/bin/bash
# Headless checks of the Z.ai usage view against the desktop sim. Build the
# sim first (`pio run -d firmware -e sim`), then:
#   bash tools/test/shell/test_sim_zai_view.sh
# Z.ai is provider slot 4 and view 5: the view numbers that existed before it
# (0 Claude, 1 Codex, 2 Kimi, 3 Grok, 4 Fable) keep their meaning, because the
# saved pick, serial `slot N` and SIM_SLOT carry them.
# The cases play firmware/sim/zai.jsonl (the gallery data plus a Z.ai payload),
# variants of its Z.ai line, or firmware/sim/gallery.jsonl (no Z.ai payload),
# and read two things: the serial log ("UI: restored picked view N",
# "UI: showing view N" whenever the view on screen changes) and the capture
# below the header.
# SIM_PROGRAM overrides the binary (e.g. a build of an older commit for a RED
# run).
# Prints one PASS/FAIL line per case and exits non-zero on any failure.
set -u

REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PROGRAM="${SIM_PROGRAM:-$REPO_ROOT/firmware/.pio/build/sim/program}"
WITH_ZAI="$REPO_ROOT/firmware/sim/zai.jsonl"
NO_ZAI="$REPO_ROOT/firmware/sim/gallery.jsonl"
RUN_MS=6000    # bars done animating; SIM_NEXT pages from 2 s, 300 ms a step
KILL_S=60      # a run that has not exited by then is killed and fails
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

if [ ! -x "$PROGRAM" ]; then
    echo "FAIL: no sim binary at $PROGRAM (run: pio run -d firmware -e sim)"
    exit 1
fi

# variant <case> <sed expression>: zai.jsonl with its Z.ai line edited.
variant() {
    sed -E "/\"p\":\"zai\"/ $2" "$WITH_ZAI" > "$TMP_DIR/$1.jsonl"
    if cmp -s "$WITH_ZAI" "$TMP_DIR/$1.jsonl"; then
        echo "FAIL: $1: the edit did not change firmware/sim/zai.jsonl"; exit 1
    fi
}
variant other_window 's/"s":[0-9.]+,"sr":[0-9]+,/"s":18.0,"sr":40,/'
variant other_weekly 's/"w":[0-9.]+,"wr":[0-9]+,/"w":81.0,"wr":900,/'
variant weekly_only  's/"s":[0-9.]+,"sr":[0-9]+,//'
variant not_ok       's/"s":.*/"ok":false}/'            # the daemon has no Z.ai data

# run_sim <case> <scenario> <slot> [nexts]: the sim exits on its own after
# RUN_MS (autoshot); perl's alarm is the portable watchdog (macOS has no
# `timeout`).
run_sim() {
    (cd "$REPO_ROOT/firmware" && \
        SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
        SIM_SCENARIO="$2" SIM_SLOT="$3" SIM_NEXT="${4:-0}" \
        SIM_AUTOSHOT_MS="$RUN_MS" SIM_AUTOSHOT_PATH="$TMP_DIR/$1.bmp" \
        perl -e 'alarm shift; exec @ARGV or die "exec: $!"' "$KILL_S" "$PROGRAM" \
        > "$TMP_DIR/$1.log" 2>&1)
    echo $? > "$TMP_DIR/$1.rc"
}

fails=0
pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; fails=$((fails + 1)); }

# A run only counts when the sim exited cleanly, restored the seeded view and
# reached its screenshot; otherwise two blank or crashed runs would compare
# equal.
run_ok() {   # <case> <slot>
    local rc; rc="$(cat "$TMP_DIR/$1.rc")"
    if [ "$rc" != 0 ]; then fail "$1: sim exited with $rc"; return 1; fi
    if ! grep -q "UI: restored picked view $2\$" "$TMP_DIR/$1.log"; then
        fail "$1: no 'UI: restored picked view $2' in the boot log"; return 1
    fi
    if ! grep -q 'BLE: packet p=claude ok=1' "$TMP_DIR/$1.log"; then
        fail "$1: the claude payload never landed"; return 1
    fi
    if [ "$(wc -c < "$TMP_DIR/$1.bmp" 2>/dev/null | tr -d ' ')" != "$((54 + 480 * 480 * 3))" ]; then
        fail "$1: no 480x480 24-bit screenshot"; return 1
    fi
}

# Views shown in order, space separated ("" when the first view never changed).
shown() { grep -o 'UI: showing view [0-9]*' "$TMP_DIR/$1.log" | awk '{print $4}' | xargs; }
expect_shown() {   # <case> <expected sequence> <description>
    local got; got="$(shown "$1")"
    if [ "$got" = "$2" ]; then pass "$3"
    else fail "$3 (views shown: '${got}', expected '$2')"; tail -n 20 "$TMP_DIR/$1.log"; fi
}

# Captures are compared below the header only: the corner mascot up there
# blinks on wall-clock time, so two runs of the same data can differ in it.
# The sim saves a 480x480 24-bit bottom-up BMP (54-byte header), so the rows
# under the header rule (y >= 90) are the first 390 rows of the file.
BODY_BYTES=$((54 + 480 * 390 * 3))
body_equal() {   # <case a> <case b>
    head -c "$BODY_BYTES" "$TMP_DIR/$1.bmp" > "$TMP_DIR/$1.body"
    head -c "$BODY_BYTES" "$TMP_DIR/$2.bmp" > "$TMP_DIR/$2.body"
    cmp -s "$TMP_DIR/$1.body" "$TMP_DIR/$2.body"
}
differs() {  # <case a> <case b> <description>
    if body_equal "$1" "$2"; then fail "$3 (captures are identical)"
    else pass "$3"; fi
}
same() {     # <case a> <case b> <description>
    if body_equal "$1" "$2"; then pass "$3"
    else fail "$3 (captures differ)"; fi
}

run_sim zai          "$WITH_ZAI" 5 &
run_sim other_window "$TMP_DIR/other_window.jsonl" 5 &
run_sim other_weekly "$TMP_DIR/other_weekly.jsonl" 5 &
run_sim weekly_only  "$TMP_DIR/weekly_only.jsonl" 5 &
run_sim not_ok       "$TMP_DIR/not_ok.jsonl" 5 &
run_sim absent       "$NO_ZAI" 5 &
for v in 0 1 2 3 4; do
    run_sim "with_$v"    "$WITH_ZAI" "$v" &
    run_sim "without_$v" "$NO_ZAI"   "$v" &
done
run_sim stray_6      "$WITH_ZAI" 6 &
run_sim stray_255    "$WITH_ZAI" 255 &
run_sim page_with    "$WITH_ZAI" 0 6 &
run_sim page_without "$NO_ZAI"   0 5 &
wait

# --- the Z.ai view ---
if run_ok zai 5; then
    if grep -q 'BLE: packet p=zai ok=1' "$TMP_DIR/zai.log"; then pass "the zai payload is accepted"
    else fail "the zai payload never landed"; fi
    expect_shown zai "0 5" "Z.ai picked (view 5): Claude stands in until Z.ai's data lands, then Z.ai stays"
fi
for c in other_window other_weekly weekly_only; do run_ok "$c" 5; done
differs zai other_window "Z.ai view: the 5h figure follows the payload"
differs zai other_weekly "Z.ai view: the weekly figure follows the payload"
differs zai weekly_only  "Z.ai view: the page shows the 5h window"
differs zai with_2       "Z.ai view: not Kimi's page"

# --- nothing else moves ---
for v in 0 1 2 3 4; do
    run_ok "with_$v" "$v" && run_ok "without_$v" "$v" || continue
    same "with_$v" "without_$v" "view $v draws the same page with and without a Z.ai payload"
    if [ "$(shown "with_$v")" = "$(shown "without_$v")" ]; then
        pass "view $v: the same views come on screen with and without a Z.ai payload ('$(shown "with_$v")')"
    else
        fail "view $v: views shown '$(shown "with_$v")' with Z.ai, '$(shown "without_$v")' without"
    fi
done
run_ok with_4 4 &&
    expect_shown with_4 "" "saved pick 4 is still the Fable view (no fallback, no Z.ai)"

# A stored pick outside 0-5 (another firmware, a worn flash cell) is Claude.
for n in 6 255; do
    run_ok "stray_$n" "$n" && {
        expect_shown "stray_$n" "" "saved pick $n (no such view): the Claude view, never Z.ai"
        same "stray_$n" with_0 "saved pick $n draws the Claude page"
    }
done

# --- no Z.ai data: the pick waits, another view stands in ---
run_ok absent 5 &&
    expect_shown absent "0" "Z.ai picked, no Z.ai payload: Claude stands in"
run_ok not_ok 5 &&
    expect_shown not_ok "0" "Z.ai picked, the daemon reports no Z.ai data: Claude stands in"
same absent without_0 "Z.ai picked, no Z.ai payload: the stand-in is the Claude page"

# --- paging order ---
run_ok page_with 0 &&
    expect_shown page_with "4 1 2 3 5 0" "paging: Claude, Fable, Codex, Kimi, Grok, Z.ai, back to Claude"
run_ok page_without 0 &&
    expect_shown page_without "4 1 2 3 0" "paging without Z.ai data: the order is unchanged, Z.ai is skipped"

[ "$fails" -eq 0 ] || { echo "$fails failure(s)"; exit 1; }
