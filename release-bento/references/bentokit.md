# BentoKit cheat sheet

BentoKit: https://gitlab.com/droppyformac1/bentokit (MIT). Everything below is under `apple-bento/` in the clone. Its own
rules are in `apple-bento/spec.md` and `CATALOG.md`; read them when you need a kind or effect not listed here.

## Grid
- 20x12 module at 3840x2160: margins 36 px (sides) / 40 px (top, bottom), gutter 32, column pitch 190, row pitch 176.
- A tile of n columns by m rows is `(190n - 32) x (176m - 32)` px. Widths: 3→538, 4→728, 6→1108, 8→1488.
  Heights: 2→320, 3→496, 4→672, 5→848.
- Column groups 6 | 8 | 6. Hero at columns 6–14, rows 4–8 (1488x672).
- `render_bento.py --template` accepts a path to a custom template JSON (that is how fit_template.py output is used).

## Commands
| Task | Command |
|---|---|
| Render, lint, review | `python tools/render_bento.py --tiles tiles.json --brand brand.json --template "$PWD/template.json" --out bento.png --work-dir work --review-dir review [--export-1600] [--also-16x10] [--carousel carousel-b --carousel-dir carousel]` |
| SF Symbol PNG | `bin/symbol out.png <name> <pt> <regular|medium|semibold|bold> "#hex,#hex" [pad]` |
| Backdrop | `bin/backdrop out.png <w> <h> <palette>` or `... brand style=<style> primary=#.. secondary=#.. mood=<mood> seed=<n>` |
| Hero word only | `tools/hero.sh work/hero.png 1488 672 "<word>" glass-milky <wallpaper.png>` |
| Compile binaries | `tools/compile.sh [name ...]` (render_bento.py also compiles missing ones) |
| Brand discovery | `tools/discover_brand.py <repo> --write-brand brand.json` |
| Icon Composer icon | `tools/make_icon.py render App.icon out.png --width 512` |
| Device frame | `tools/bezel.py composite shot.png out.png --bezel <id> --screenshot-cutout <type> --width 1800` |

Palettes: aurora, cobalt, ocean, teal, dusk, sky, indigo, ember, forest, obsidian, graphite.
Backdrop styles: aurora, sheets, silk, prism, studio-horizon, mesh-flow, glass-folds, dusk-bloom; moods: vivid, light, deep, obsidian.

## tiles.json
One entry per slot. Every photo source declares `render_scale` (capture scale, for example 2 for Retina window captures,
3 for offscreen renders), `native: true` (do not resample above native), and `min_text_pt` (smallest UI text in points;
`0` for icons). The linter uses these to check the 20 px text floor.

```json
[
  {"id": "hero", "slot": "hero", "kind": "hero", "sources": ["work-{profile}/hero.png"]},
  {"id": "approval", "slot": "approval", "label": "Pick the plugin version", "kind": "render-float", "shadow": false,
   "sources": [{"image": "assets/ai-approval-plugin.png", "render_scale": 2, "native": true, "min_text_pt": 10}]},
  {"id": "updates", "slot": "updates", "label": "Automatic update checks", "kind": "render-beside",
   "visual_side": "right", "visual_frac": 0.64, "shadow": false,
   "sources": [{"image": "assets/settings-updates-narrow.png", "render_scale": 2, "native": true, "min_text_pt": 13}]},
  {"id": "version", "slot": "version", "label": "MC-Vector", "sublabel": "0.0.2 Beta 2", "kind": "version-lockup",
   "sources": [{"image": "assets/app-icon.png", "min_text_pt": 0}]},
  {"id": "hammer", "slot": "hammer", "label": "34 MCP server tools", "kind": "icon-beside",
   "sources": [{"image": "assets/icon-hammer.png", "min_text_pt": 0}]}
]
```

## Kinds worth knowing
| Kind | Use |
|---|---|
| `render-float` | One UI part floating whole in the tile, label below. The default for photos. |
| `render-beside` | Photo on one side (`visual_side`, `visual_frac`), label centred on the other. Wide, short parts. |
| `render-peek` | Part bleeding off an edge (8 directions). Large panels where the top part tells the story. |
| `spotlight-crop` | Native-resolution crop around `focus: [fx, fy]`. |
| `render-pair` / `render-stack` | Two or three related parts. |
| `icon-beside` | Glyph beside a label. Small icon tiles. |
| `icon` / `icon-row` / `icon-grid` | Icon tiles; keep bare icon tiles to about 1 in 5. |
| `version-lockup` | App icon with name and version (`sublabel`). |
| `hero` | The Liquid Glass word over the hero wallpaper. |

## Lint gates (must be 0 errors, 0 warnings)
- UI text at least 20 px at 3840 (25 px on carousels); declare `min_text_pt` and `render_scale` on every UI layer.
- At least 55 % of non-hero tiles white; at most 2 dark tiles, not adjacent.
- 12–20 tiles, at least 6 different recipes, bare icon tiles under 34 %.
- Labels: sentence case, 1–6 words, "and" not "&", no em dash, curly quotes.
- Layers fade to transparent on their outer 2 px (no clipped shadows, no borders).
- Inspect `review/tiles/*-100.png`, `review/downsample-1600.png` and `work/hero-proof.png` before showing the result.
