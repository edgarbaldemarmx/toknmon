#!/bin/bash
# Headless checks of the Codex page on a plan with the five-hour window,
# against the desktop sim. Build the sim first (`pio run -d firmware -e sim`),
# then:
#   bash tools/test/shell/test_sim_codex_window.sh
# Each case plays firmware/sim/codex-5h.jsonl (or a variant of its Codex line
# with one field group removed or changed), captures the Codex view
# (SIM_SLOT=1) and compares the captures: a field the page shows changes the
# picture, a field it ignores does not.
# Two cases play the 5h + credits page and then another state in one run, to
# check that nothing of it is left on the page.
# SIM_PROGRAM overrides the binary (e.g. a build of an older commit for a RED
# run).
# Prints one PASS/FAIL line per case and exits non-zero on any failure.
set -u

REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PROGRAM="${SIM_PROGRAM:-$REPO_ROOT/firmware/.pio/build/sim/program}"
SCENARIO="$REPO_ROOT/firmware/sim/codex-5h.jsonl"
RUN_MS=5000    # the bars finish animating well before this
KILL_S=60      # a run that has not exited by then is killed and fails
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

if [ ! -x "$PROGRAM" ]; then
    echo "FAIL: no sim binary at $PROGRAM (run: pio run -d firmware -e sim)"
    exit 1
fi

# variant <case> <sed expression>: the scenario with its Codex line edited.
variant() {
    sed -E "/\"p\":\"codex\"/ $2" "$SCENARIO" > "$TMP_DIR/$1.jsonl"
    if cmp -s "$SCENARIO" "$TMP_DIR/$1.jsonl"; then
        echo "FAIL: $1: the edit did not change firmware/sim/codex-5h.jsonl"; exit 1
    fi
}
cp "$SCENARIO" "$TMP_DIR/both.jsonl"
variant weekly_only   's/"s":[0-9.]+,"sr":[0-9]+,//'               # no 5h window
variant no_credits    's/"rc":[0-9]+,"ru":[0-9]+,"rm":[0-9]+,//'    # no credit data at all
variant zero_credits  's/"rc":[0-9]+,"ru":[0-9]+,"rm":[0-9]+,/"rc":0,"ru":0,/'
variant other_window  's/"s":[0-9.]+,"sr":[0-9]+,/"s":18.0,"sr":140,/'
variant other_credits 's/"rc":[0-9]+,"ru":[0-9]+,/"rc":1,"ru":2,/'
variant other_expiry  's/"rm":[0-9]+,/"rm":1500,/'                  # 13d -> 25h
variant many_credits 's/"rc":[0-9]+,"ru":[0-9]+,/"rc":99,"ru":99,/'      # more than the row fits

# sequence <case> <variant>: the 5h + credits page first, then <variant>'s
# Codex line, in one run. The page objects are reused between renders, so the
# capture must equal <variant> played alone.
sequence() {
    sed -E '/"p":"codex"/ s/"hold_ms":[0-9]+/"hold_ms":1500/' "$SCENARIO" > "$TMP_DIR/$1.jsonl"
    grep '"p":"codex"' "$TMP_DIR/$2.jsonl" >> "$TMP_DIR/$1.jsonl"
}
sequence then_plain  no_credits
sequence then_weekly weekly_only

# run_sim <case>: the sim exits on its own after RUN_MS (autoshot); perl's
# alarm is the portable watchdog (macOS has no `timeout`).
run_sim() {
    (cd "$REPO_ROOT/firmware" && \
        SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
        SIM_SCENARIO="$TMP_DIR/$1.jsonl" SIM_SLOT=1 \
        SIM_AUTOSHOT_MS="$RUN_MS" SIM_AUTOSHOT_PATH="$TMP_DIR/$1.bmp" \
        perl -e 'alarm shift; exec @ARGV or die "exec: $!"' "$KILL_S" "$PROGRAM" \
        > "$TMP_DIR/$1.log" 2>&1)
    echo $? > "$TMP_DIR/$1.rc"
}

fails=0
pass() { echo "PASS: $1"; }
fail() { echo "FAIL: $1"; fails=$((fails + 1)); }

# A run only counts when the sim exited cleanly, showed the Codex view with
# Codex's payload and reached its screenshot; otherwise two blank or crashed
# runs would compare equal.
run_ok() {   # <case>
    local rc; rc="$(cat "$TMP_DIR/$1.rc")"
    if [ "$rc" != 0 ]; then fail "$1: sim exited with $rc"; return 1; fi
    if ! grep -q 'UI: restored picked view 1$' "$TMP_DIR/$1.log"; then
        fail "$1: no 'UI: restored picked view 1' in the boot log"; return 1
    fi
    if ! grep -q 'BLE: packet p=codex ok=1' "$TMP_DIR/$1.log"; then
        fail "$1: the codex payload never landed"; return 1
    fi
    if [ "$(wc -c < "$TMP_DIR/$1.bmp" 2>/dev/null | tr -d ' ')" != "$((54 + 480 * 480 * 3))" ]; then
        fail "$1: no 480x480 24-bit screenshot"; return 1
    fi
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

CASES="both weekly_only no_credits zero_credits other_window other_credits other_expiry many_credits then_plain then_weekly"
for c in $CASES; do run_sim "$c" & done
wait
for c in $CASES; do run_ok "$c" || { echo "$fails failure(s)"; exit 1; }; done

differs both weekly_only   "5h window + credits: the page shows the 5h window"
differs both other_window  "5h window + credits: the 5h figure follows the payload"
differs both no_credits    "5h window + credits: the page still shows the reset credits"
differs both other_credits "5h window + credits: the credit counts follow the payload"
differs both other_expiry  "5h window + credits: the page shows when the next credit expires"
same zero_credits no_credits "5h window, nothing held or used: the plain 5h block, no credit row"
differs both many_credits "5h window + credits: a count past the row still draws"
same then_plain no_credits   "after the 5h + credits page: the plain 5h block is restored"
same then_weekly weekly_only "after the 5h + credits page: the reset-credit panel is restored"

[ "$fails" -eq 0 ] || { echo "$fails failure(s)"; exit 1; }
