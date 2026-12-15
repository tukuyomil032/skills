# Building a capture tool for a project

Use this when the profile has `"capture": null` and the user agreed to build one. The goal is a command that writes each UI
part the card might need to `<parts_dir>/<id>.png`, cleanly cut, from the real app, and that can be run again next
release. Hand screenshots drift (different window sizes, stray cursors, scroll bars); a script keeps every release alike.

## 1. Study the project first
- What draws the UI: SwiftUI/AppKit, UIKit, Electron or a web app, Tauri, a TUI/CLI.
- How the app gets its data, and whether there is a fixture, demo mode, seed data or test server that renders like real use.
- Existing hooks: debug menus, preview providers, Storybook, E2E or snapshot tests. Reuse them.
- Which parts this release needs (from the chosen features), and their states (open popover, held drag, filled form).
Summarise this to the user with the proposed approach before writing code.

## 2. Pick a method per part
| App type | Method |
|---|---|
| SwiftUI/AppKit, no glass or materials | Debug-only entry that builds the real view with real or fixture data and renders it with `ImageRenderer` at 3x on a transparent background. |
| SwiftUI/AppKit with Liquid Glass, materials, toolbars, scroll views | Debug-only entry that opens the view alone in a transparent, borderless window at the needed size; the script captures that window by id with `screencapture -o -l <id>` (the terminal holds the Screen Recording permission). Popovers: capture the popover's own window. Toolbar items: use a real toolbar window. |
| Web, Electron, Tauri webview | Playwright: open the page with seeded data, `deviceScaleFactor` 2–3, `locator.screenshot({omitBackground: true})` on the single element. |
| CLI/TUI | Run the command with fixed input and render the terminal output at 3x (for example `freeze` or a headless terminal). |

Interactions (a held drag, a hover) can be driven with real input events while the window is captured, if the user wants
the moment shown.

## 3. Shape of the tool (MC-Vector is the reference)
MC-Vector's `native/scripts/parts.sh` and `native/Sources/MCVector/Capture/Parts/` (`PartsCatalog.swift`,
`PartsRenderer.swift`) do this for a macOS SwiftUI app:
- A catalog of parts in debug builds only: id, group, title, method (`renderer`, `window`, `toolbarWindow`, `popover`),
  width (height optional), whether to draw the window background under it, and a builder that makes the real view from
  real objects (fixture server, real assistant session).
- The script builds the debug app, launches it with the part ids and a locale, captures window parts, and writes
  `<locale>/<id>.png` plus a `parts.json` with size, scale and method.
- `--list` prints the ids; `--locale` sets the UI language for every part; `--all` writes everything.
- Unit tests check the catalog (ids unique, methods valid) without drawing.

## 4. Checklist for every part
- Same UI language as the card labels (dates and numbers too).
- Real icons and names, no placeholders.
- No scroll bars, no cursor, no focus ring, default buttons show their accent colour.
- Pages whose text sits on the window background have that background under them.
- Transparent outside the part, then 8 px of transparent padding.
- Width chosen so the smallest text stays at least 20 px once placed (narrower captures beat downscaling).

Then fill `capture.command`, `capture.list` and `capture.notes` in `.release-bento.json` so the next run just calls it.
