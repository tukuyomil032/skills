---
name: release-bento
description: Make the one-image release card ("Bento") for a new app version with BentoKit — a 3840x2160 grid of real UI photos, icons and a Liquid Glass hero that shows everything that changed at a glance. Use this whenever the user wants a release image, changelog card, "what's new" graphic, update summary picture, Bento, BentoKit card or social carousel for a version or branch, even if they only say "make the card for 0.3.0" or "do the Bento again". It remembers the project's brand, hero and capture setup in .release-bento.json so only the release-specific choices are asked.
---

# release-bento

Turn a release into one Apple-style Bento image with BentoKit. The project's fixed choices (colours, hero, app icon, label
language, how to capture UI) live in `.release-bento.json` at the repo root, so every run only decides what is new in this
release: which changes, which photos, which icons, which labels, which layout.

Scripts live in `scripts/` next to this file. Run them with
`uv run --project <skill-dir> python <skill-dir>/scripts/<name>.py ...` (`<skill-dir>` is the folder of this SKILL.md).

## How to work with the user

- Ask one decision at a time, in this order: changes → photos → icons → labels → layout → outputs. Each answer changes the
  next set of candidates, so batching them makes the user redo work.
- Show choices as pictures the user can point at by number: a numbered contact sheet for photos and symbols, small
  wireframe previews for layouts. Show them with the image viewer before asking. People pick visuals faster than they read
  file names, and numbers stop "top row, right end" guessing.
- Use the AskUserQuestion tool for every choice, with your recommendation first. When the user already said what they
  want in their message (for example which photos or which symbols), use that and do not ask again. Reread their last
  message before each question.
- Never invent UI. Every photo is the real app (real data, real icons). If something looks like a placeholder, fix the
  capture rather than shipping it.

## Workflow

### 0. BentoKit
Run `scripts/bentokit_env.py locate --profile .release-bento.json`. If it is not found, run `setup` (clones to
`~/.cache/release-bento/bentokit`, makes a venv, compiles `symbol` and `backdrop`). Read
[references/bentokit.md](references/bentokit.md) once per session for the commands, tile kinds and lint rules.

### 1. Profile
Run `scripts/profile.py check .release-bento.json`.
- Missing: this is the first run. Follow [references/profile.md](references/profile.md) to build it (look for an existing
  brand.json, the app icon and colours in the repo first, then ask only what you could not find). Commit-worthy: tell the
  user it belongs in the repo.
- Present: do not ask about brand, hero, icon or capture again unless the user brings it up.

### 2. What changed
Read the commits since the previous release tag (`git describe --tags --abbrev=0`, then `git log <tag>..HEAD`), merged PR
titles (`gh pr list --state merged --base <default branch>`), and the changelog if the project keeps one. Group them into
user-visible features; drop refactors, CI and dependency bumps unless the user cares. Ask which features go on the card
(multi-select, 6–12 features is the useful range: the grid holds 12–20 tiles including icon tiles and the version tile).

### 3. Photos
For each chosen feature, get one photo of the single UI part that proves it (a toggle row, a popover, one settings
section — not a whole window).
- `capture.command` in the profile: use it to shoot the parts (see the profile's `capture.notes`).
- No capture tool: ask whether to build one for this project. If yes, follow [references/capture.md](references/capture.md)
  to study the app and write a project-specific capture script, then use it. If no, ask the user to paste or point at
  screenshots.
- Settings pages and long panels: run `scripts/crop_sections.py find` and cut only at the numbered gaps
  (`cut --from A --to B`), so no row is sliced in half.
- Put the candidates on a sheet with `scripts/contact_sheet.py images ... --out <work>/sheets/photos.png`, show it, and ask
  which number to use for each feature.

### 4. Icons
Features without a good photo (a new integration, "34 tools") get an icon tile. Prefer a mark the app itself ships (an
exported in-app symbol style, the app's own glyph) when it exists; otherwise SF Symbols. Render 6–10 candidates with
`scripts/contact_sheet.py symbols <names...> --palette <profile icons.palette>`, show the sheet, ask by number. Keep bare
icon tiles to about one in five tiles.

### 5. Labels
Propose one label per tile in `labels.language`: 1–5 words, sentence case, describes what the photo shows, "and" not "&",
no em dash. Proper nouns come from `brand.proper_nouns`. Show them as a table (tile, photo, label) and ask for edits.

### 6. Layout
Write 2–3 layout specs that differ in which column holds what, then for each run
`scripts/fit_template.py spec.json --out template.json --report --preview preview.png`. The script sizes every tile from
its photo so the frame is only a little larger than the photo (6–8 % margin) and never enlarges a photo. Drop or rework a
variant whose report warns about low fill or heavy shrinking. Show the previews side by side and ask which one. Pass the
names from `scripts/profile.py avoid` so you do not repeat the last release's arrangement. Add `--no-labels` to draw the preview
without slot ids or the hero word (for example when the preview itself becomes a photo in the Bento). Details and spec format:
[references/craft-rules.md](references/craft-rules.md).

### 7. Outputs
Ask what to produce this time: the 3840x2160 Bento, a 1600 px web copy (`--export-1600`), a 16:10 copy (`--also-16x10`),
a 4-panel social carousel (`--carousel carousel-b`). Default to the last release's `outputs`.

### 8. Render and check
In `<work_dir>/<version>/`:
1. `scripts/profile.py brand ... --out brand.json` and `scripts/profile.py assets ... --release-dir .`
2. Write `tiles.json` (one entry per slot, `render_scale`/`native`/`min_text_pt` on every photo; see bentokit.md).
3. `python <bentokit>/apple-bento/tools/render_bento.py --tiles tiles.json --brand brand.json --template "$PWD/template.json" --out bento.png --work-dir work --review-dir review` plus the chosen output flags.
4. The lint must end with 0 errors and 0 warnings. Fix the cause (crop, tile size, label) rather than silencing it.
5. Look at `review/tiles/*-100.png` and the hero proof yourself, then show the full Bento to the user.

### 9. Record
After the user accepts the image, run `scripts/profile.py record ...` with the template, tiles, image and outputs, so the
next release starts from this history. The script writes plain `json.dumps` layout; if the project formats JSON
(oxfmt, prettier, biome), run that formatter on `.release-bento.json` afterwards so its lint stays green.

## References
- [references/profile.md](references/profile.md): `.release-bento.json` fields and the first-run questions.
- [references/craft-rules.md](references/craft-rules.md): what made past cards look good or bad, and the layout spec.
- [references/bentokit.md](references/bentokit.md): BentoKit commands, tile kinds, lint gates.
- [references/capture.md](references/capture.md): building a capture script for a project that has none.
