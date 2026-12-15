# .release-bento.json

One file per project, at the repo root, committed. It holds what stays the same between releases so the user is not asked
again, plus the history of past cards. Paths are relative to the file's folder. `scripts/profile.py check` validates it.

```json
{
  "version": 1,
  "brand": {
    "name": "MC-Vector",
    "hero_word": "MC-Vector",
    "tagline": "Minecraft server management for your Mac",
    "colors": {
      "primary": "#0A84FF", "secondary": "#5AC8FA", "accent": "#0A84FF",
      "accent_gradient": ["#0040DD", "#0A84FF", "#5AC8FA"],
      "field": "#E9E9E9", "surface_light": "#FFFFFF", "surface_dark": "#1E1E21",
      "ink_light": "#1D1D1F", "ink_dark": "#FFFFFF"
    },
    "typography": {"display": "SF Pro", "label_weight": "medium", "hero_weight": "semibold"},
    "proper_nouns": ["MC-Vector", "AI Assistant", "MCP"]
  },
  "hero": {"backdrop": ["aurora"], "wallpaper": null, "recipe": "glass-milky", "focus_y": 0.55},
  "app_icon": {"source": "native/Resources/AppIcon.icns"},
  "labels": {"language": "en"},
  "paths": {"work_dir": "native/.build/release-art", "parts_dir": "native/.build/parts/{locale}", "bentokit": null},
  "capture": {
    "command": "native/scripts/parts.sh --locale {locale} {ids}",
    "list": "native/scripts/parts.sh --list",
    "notes": "Parts are drawn by the debug app; window parts need Screen Recording for the terminal."
  },
  "icons": {"palette": ["#0A84FF", "#5AC8FA", "#BF5AF2"], "weight": "semibold", "size": 300},
  "releases": [
    {"version": "0.0.2-beta.2", "date": "2026-12-11", "template": "mcv-beta2",
     "template_file": "native/.build/release-art/mcv-beta2/template-beta2.json",
     "outputs": ["bento", "web-1600"],
     "tiles": [{"id": "drag", "label": "Plugin switches in the toolbar", "kind": "render-float"}]}
  ]
}
```

| Field | Meaning |
|---|---|
| `brand` | Written into BentoKit's `brand.json` as is (plus version and channel per release). |
| `hero.backdrop` | Arguments for `bin/backdrop <out> 1488 672 ...`: a classic palette (`["aurora"]`) or `["brand", "style=silk", "mood=deep", "seed=3"]`. |
| `hero.wallpaper` | A file to use instead of a generated backdrop. |
| `hero.recipe` | BentoKit hero recipe; `glass-milky` is the default Liquid Glass word. |
| `app_icon.source` | `.icns` (converted with `sips`), `.png`, or `.icon` (rendered with `make_icon.py render`). |
| `labels.language` | Language of the tile labels. Capture the UI in the same language. |
| `paths.work_dir` | Where each release folder is made. Keep it git-ignored (renders are large). |
| `paths.parts_dir` | Where the capture command writes PNGs; `{locale}` is replaced. |
| `capture` | `null` when the project has no capture tool yet. `{ids}` is a space-separated list of part ids. |
| `icons` | Palette, weight and size for SF Symbol tiles. |
| `releases` | Appended by `profile.py record`; `profile.py avoid` reads the template names from here. |

## First run: building the profile

Find as much as possible before asking.

1. Brand: look for an existing BentoKit `brand.json` in the repo or build dirs (a past card), then
   `apple-bento/tools/discover_brand.py <repo> --write-brand /tmp/brand.json`. `profile.py init --from-brand` turns a
   brand.json into a profile skeleton. Show the colours as swatches and ask the user to confirm or correct them.
2. Hero: render 3–4 backdrop candidates with `bin/backdrop` (different palettes or styles from the brand colours), put them on
   a contact sheet with the hero word, and ask which one.
3. App icon: find `.icon`, `.icns`, `.appiconset` in the repo; ask only if there are several.
4. Label language: ask (default to the language of the app's main UI).
5. Work dir: propose a git-ignored build folder and confirm it is ignored.
6. Capture: look for an existing screenshot or capture script. If there is none, leave `capture` as `null`; step 3 of the
   workflow asks whether to build one.
7. Icon palette: propose the brand gradient stops.

Write the file, run the project's JSON formatter on it if it has one (MC-Vector's lint runs `oxfmt --check` on every
JSON file), run `profile.py check`, and tell the user to commit it.
