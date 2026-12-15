# Craft rules

What separated a good card from a bad one in past releases. The examples are from MC-Vector 0.0.2 Beta 1 (judged badly
cropped) and Beta 2 (accepted), compared against the Droppy changelog cards the user holds up as the standard.

## Contents
- Photos
- Tile size and layout
- Icons
- Labels
- Layout spec for fit_template.py

## Photos

- **The frame is only a little bigger than the photo.** The cards that look calm have every photo filling its tile with a
  6–8 % margin, so tiles sit edge to edge like a set. A small photo floating in a big white tile is the most visible flaw.
  Size tiles from photos (fit_template.py), not photos to fixed template slots.
- **One component per tile.** A settings section, a popover, a toolbar, a card. Never a whole window or a collage.
- **Cut at natural boundaries.** Cut settings pages between a heading and its card or between cards. Never slice a row,
  a control or a line of text. Beta 1 was rejected for "half-trimmed, creepy" crops.
- **Never enlarge.** If the text is too small at the size the tile allows, cut a narrower region, recapture the view at a
  narrower window width, or put the label beside the photo (`render-beside`), instead of scaling up. Beta 2 recaptured the
  update settings narrower and used a beside label.
- **Real app, real data.** Real icons, names and states. Fixture data is fine only when it renders exactly like the real
  thing; a placeholder icon from a fixture had to be fixed before shooting.
- **Same language as the labels.** Set the UI language per capture; an English card once showed a Japanese date.
- **Finished-looking states.** Default buttons show their accent colour, no scroll bars, no focus rings that should not
  be there, interactive moments (for example a toolbar switch held mid-drag) when the feature is about the interaction.
  The user asked for both toolbar switches moving in one picture.
- **Backgrounds.** Parts whose text sits on the window background need that background drawn under them; on transparent
  PNGs white text disappears.
- **Liquid Glass and materials** only render in a real window. Offscreen renderers drop them; capture those parts from a
  transparent window instead.
- **Clean edges.** Add 8 px of fully transparent padding around every cut photo (crop_sections.py does it); BentoKit
  rejects layers whose outer 2 px are not transparent.
- **The user chooses.** Capture every candidate part, but let the user pick which ones go on the card; capturing everything
  and placing everything made too many tiles.

## Tile size and layout

- 12–20 tiles in total. With few features, give icon features their own small tiles rather than enlarging photos.
- Smallest UI text must be at least 20 px at 3840 wide (BentoKit lint). Primary text should be about 28 px.
- Keep most tiles white; the hero carries the colour. A card with all-white tiles plus the hero passed the lint.
- Do not repeat the previous release's arrangement (profile `releases[].template`).
- Read the fit_template report: fill under 70 % means empty space around the photo; scale under 0.75 means text may get too
  small. Fix the spec (move the tile to a wider or narrower column, split a column) and run again.

## Icons

- Prefer marks the app ships. MC-Vector's AI tile used the app's own assistant mark (the first, gradient style), exported
  as an image, because it is closer to the real product than an SF Symbol.
- For SF Symbols, show a numbered sheet and let the user pick. Beta 2 used `puzzlepiece.extension.fill` ("Plugins by
  asking") and `hammer.fill` ("34 MCP server tools") in the brand gradient.
- Use the brand palette from the profile for every symbol on one card.

## Labels

- 1–5 words, sentence case, says what the photo shows ("Pick the plugin version", "Per-tool permissions").
- Numbers are fine when true and checkable ("34 MCP server tools").
- No "&", no em dash, curly apostrophes.

## Layout spec for fit_template.py

The 20x12 grid has three column groups: 0–6 (left), 6–14 (centre, with the hero at rows 4–8), 14–20 (right). A spec lists
what goes in each column from top to bottom; the script picks the number of rows for each tile.

```json
{
  "name": "app-1-2-0-a",
  "hero": {"col": [6, 14], "row": [4, 8]},
  "margin": 0.07,
  "columns": [
    {"col": [0, 6], "stack": [
      {"id": "general", "image": "assets/settings-general.png", "kind": "render-float", "label": "bottom"},
      {"id": "permissions", "image": "assets/settings-permissions.png", "kind": "render-float", "label": "bottom"},
      {"split": [
        {"cols": 3, "stack": [{"id": "version", "kind": "version-lockup", "rows": 2}]},
        {"cols": 3, "stack": [{"id": "mark", "kind": "icon-beside", "rows": 2}]}
      ]}
    ]},
    {"col": [6, 14], "stack": [
      {"id": "toolbar", "image": "assets/toolbar.png", "kind": "render-float", "label": "bottom"},
      {"id": "updates", "image": "assets/updates.png", "kind": "render-beside", "label": "beside"},
      {"hero": true},
      {"split": [
        {"cols": 4, "stack": [{"id": "effort", "image": "assets/effort.png", "kind": "render-float", "label": "bottom"}]},
        {"cols": 4, "stack": [{"id": "puzzle", "kind": "icon-beside", "rows": 2}, {"id": "hammer", "kind": "icon-beside", "rows": 2}]}
      ]}
    ]},
    {"col": [14, 20], "stack": [
      {"id": "approval", "image": "assets/approval.png", "kind": "render-float", "label": "bottom"},
      {"id": "hub", "image": "assets/hub.png", "kind": "render-float", "label": "bottom"}
    ]}
  ]
}
```

Ideas for the 2–3 variants: move the tallest photo to the other side column; put a wide, short photo above the hero and a
square one below it; swap which side column holds the version tile; split a side column in halves for two small photos.
The tile `id` must match the `slot` in tiles.json.
