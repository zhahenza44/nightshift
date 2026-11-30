# Retro environment improvements, design

## Intent

Five findings from the 2026-11-30 review session should become durable environment changes so future runs do not rediscover them. User chose path B: implement in the repo and also compress the user-owned global steering file into a pointer.

## Goals

1. Guardrail covers `demos/`, not only the root NIGHT//SHIFT page.
2. A target-aware render probe exists in the repo, usable by subagents without editing source.
3. Canonical demo location is stated once, so duplicate copies do not cost exploration.
4. Mechanical violations have deterministic checks; judgement calls live in `CODING_STANDARDS.md`.
5. Global `AGENTS.md` spends fewer context tokens by pointing at a routing doc.

## Non-goals

- No redesign of the rental demo, no new sections, no visual changes beyond mechanical fixes needed to make checks pass.
- No changes to the six critique priorities that are judgement based (fictional testimonials, WhatsApp closure flow, disclosure placement).
- No CI provider setup. The existing pre-commit hook is the guardrail.

## Constraints

- Static repo, no build step, no `package.json`, Python unittest plus a Firefox BiDi smoke script already exist.
- `core.hooksPath=.githooks`, so `.githooks/pre-commit` is the cheapest wired check.
- Machine has Firefox, no Chrome. Browser tooling must not edit HTML source during critique.
- Global `AGENTS.md` is user-owned. Path B explicitly authorizes editing it.

## Approaches

- **A**, repo only: all changes inside `Projects/Portofolio`, global steering left untouched. Rejected because the user chose B.
- **B**, chosen: same as A, plus replace the always-loaded skill table in `~/.config/opencode/AGENTS.md` with one pointer to `~/.config/opencode/skill-routing.md`. Tradeoff: less context every turn, but the routing rules move out of immediate view.

## Decisions

- `tests/demo_smoke.py`: CLI `--target <path>` (file or directory, defaults to `demos/`). Starts a static server, opens Firefox BiDi, performs mutation preflight, captures console, checks `scrollWidth` at 390 and 1366, always shuts down server and browser. It never writes project files.
- `tests/test_demos.py`: unittest static assertions over `demos/**`. Ban `innerHTML` assignment without an escaping helper, ban `outline: none` without a replacement `:focus-visible` outline, ban em dash in HTML text, require one shared duration list source across home and booking. These checks initially fail on current code, so small mechanical fixes in the demo are part of this work: escape helper used in `booking.js`, real focus outline in `css/styles.css`, em dash replaced by comma or period, one duration list shared by `js/data.js` and both forms.
- `CODING_STANDARDS.md`: one judgement rule only, that any fabricated demo claim carries a visible "contoh" label adjacent to the claim, never only in the footer.
- Repo `AGENTS.md`: one navigation pointer stating `demos/` is canonical and the Freelance workspace copy is a maintenance mirror.
- Global `~/.config/opencode/AGENTS.md`: replace the skill table and its surrounding paragraphs with one pointer to `~/.config/opencode/skill-routing.md`, keep the Photo editing, Rendered browser checks, and Matt Pocock sections. Update the rendered-browser line to name `tests/demo_smoke.py --target` for demos.
- `~/.config/opencode/skill-routing.md`: the moved table plus the antislop mode note and the "skills supplement instructions" line.

## What is left to the builder

Implement the files above, verify by running `python3 -m unittest discover -s tests`, `python3 .githooks/pre-commit`, and one `demo_smoke.py --target demos/rental-mobil/index.html` probe. Report the results.
