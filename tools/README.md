# Asset tools

## Splash animations (official Clawd set)

```bash
bash fetch_official_clawd.sh                 # download the sources (once; git-ignored)
node convert_official_clawd.js               # → firmware/src/splash_animations.h
node convert_official_clawd.js --verify /tmp/verify   # + per-animation PNGs
node convert_official_clawd.js --src /path/to/sources # sources elsewhere
```

The official Anthropic Clawd GIFs and Lottie exports are not committed to this
repository (they are Anthropic's assets); `fetch_official_clawd.sh` downloads
them on demand into `research/clawd-official/` (git-ignored; pass a directory
to put them elsewhere) and probes claude.ai for new seasonal names. The
generated `firmware/src/splash_animations.h` *is* committed, so you only need
this pipeline when adding or re-converting animations.

`convert_official_clawd.js` reads the sources from `--src DIR` (default
`research/clawd-official`; GIFs decoded via ImageMagick, the Laptop and
Soccer Lottie exports read directly) and writes a single
`firmware/src/splash_animations.h`:

- frames as bounding-box crops on the shared 55×37 art stage, one byte per
  cell into a per-animation ≤16-color RGB565 palette (index 0 = background)
- per-frame hold in ms, with consecutive duplicate frames collapsed
- a detected loop region per animation (gait cycles, scene middles) that the
  engine can hold or release for walk-to-target and timed scenes
- the eyes — transparent holes in the source GIFs — inked as `#141413`
- contrast recolors (trumpet notes → ivory, magnifier fedora → gray) and the
  sailing-loop cross-match that defines the sailing scene's loop window

See `CLAUDE.md` ("Splash animations") for asset provenance and the format
details; `--out FILE` overrides the output path. Rebuild firmware after
running.

## Custom animations (grid pipeline)

```bash
node convert_grid_animations.js              # assets/animations/*.txt → firmware/src/custom_animations.h
node convert_grid_animations.js --verify DIR # + one PNG frame strip per animation
node convert_grid_animations.js --gif DIR    # + one looping GIF per animation (×6 scale, per-frame holds; ImageMagick)
node --test test/                            # converter unit tests
bash test/shell/test_device_name_validator.sh   # install-mac.sh / flash-mac.sh name validator
bash test/shell/test_sim_sticky_view.sh         # sticky usage view, headless sim (build -e sim first)
bash test/shell/test_sim_codex_window.sh        # Codex page with the 5h window + credits, headless sim
```

Hand-authored provider mascots (Codex, Kimi, Grok, Z.ai) live as text grids under
`assets/animations/`; the format and rules are documented in
`docs/animations.md` and `CLAUDE.md` ("Custom animations"). `--gif` writes
`<name>.gif` per animation, byte-deterministic between runs; the committed
previews are under `docs/media/animations/`.

## Codex pets (ChatGPT pet sprite sheets)

```bash
bash fetch_codex_pets.sh                                  # eight WebP sheets + metadata → research/codex-pets/ (git-ignored)
daemon/.venv/bin/python -I convert_pet_spritesheet.py \
    --src research/codex-pets --out assets/animations     # → assets/animations/codex.pet-<slug>.txt
daemon/.venv/bin/python -I convert_pet_spritesheet.py \
    --src research/codex-pets --out assets/animations --pets bsod,rocky --verify /tmp/pets   # subset + PNG strips
daemon/.venv/bin/python -I convert_pet_spritesheet.py \
    --src research/codex-pets --out assets/animations --icon bsod   # Codex corner icon only → codex.icon.txt
daemon/.venv/bin/python -m pytest test -q                 # converter tests (synthetic sheets)
```

`fetch_codex_pets.sh [DEST_DIR]` downloads the sheets Petmeter archives
(OpenAI artwork, not redistributed; see `NOTICE.md`), checking the
`RIFF….WEBP` magic bytes and keeping valid local copies (idempotent).
`convert_pet_spritesheet.py` (Pillow from `daemon/.venv`, run with `-I`
because the sheets are downloaded data) slices each 1536×1872 sheet into its
8×9 grid of 192×208 cells and writes one grid file per pet in the format
below: the idle row looped at 330 ms, then waving, jumping and happy at
90 ms, downsampled to about 26–32 cells wide on the 55×37 stage with the
feet on row 36, one ≤15-colour palette per pet. `--icon PET` also (or,
without `--pets`, only) writes `codex.icon.txt`, the usage view's Codex
corner mascot: PET's six idle frames at 330 ms scaled to at most 24×21
cells so the grid fits the 28×21 corner envelope. Then run
`convert_grid_animations.js` as for any grid. Details in
`docs/animations.md` ("Codex pets" and the corner icon paragraph).

## Gallery (docs/media)

```bash
bash make_gallery.sh                         # build the sim, capture docs/media/screens/*.png, export docs/media/animations/*.gif
SKIP_BUILD=1 bash make_gallery.sh            # reuse the existing sim binary
```

`make_gallery.sh` plays `firmware/sim/gallery.jsonl` headless
(`SDL_VIDEODRIVER=dummy`, one `SIM_AUTOSHOT_MS` capture per screen, PNGs
stripped of date chunks) and then runs the GIF export. Needs PlatformIO,
SDL2, ImageMagick and Node 18+. Hardware shots (`docs/media/screens/hw-*.png`)
are taken manually with `./screenshot.sh`. See `docs/media/README.md`.

`fetch_official_clawd.sh [DEST_DIR]` (above) takes an optional destination
directory; the default `research/clawd-official/` is git-ignored.

## Icons

```bash
node png_to_lvgl.js input.png symbol_name [W_MACRO] [H_MACRO] [--tint=RRGGBB | --no-tint]
```

Converts an alpha PNG to an LVGL RGB565A8 C array. Default tint is white —
Lucide PNGs ship black-on-transparent and would render invisible without it.
Paste the output into `firmware/src/icons.h`.
