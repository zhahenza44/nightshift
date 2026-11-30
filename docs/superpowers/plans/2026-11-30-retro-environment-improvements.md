# Retro Environment Improvements Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the five retrospective findings into durable checks and pointers so a future review does not rediscover them. User chose path B: repo changes plus compression of the user-owned global steering file into a pointer.

**Architecture:** Two new Python files under `tests/`: static assertions in `test_demos.py` (picked up by the existing `unittest discover`) and a target-aware Firefox BiDi probe `demo_smoke.py` that reuses helpers from `browser_smoke.py` and never writes project files. Four small mechanical fixes in `demos/rental-mobil/` make the new static checks pass. Docs carry the judgement call and the canonical-demo pointer. The wired pre-commit hook gains the demo probe.

**Tech Stack:** Python unittest, Firefox BiDi via existing stdlib-only WebSocket helper, static HTML/CSS/JS.

**Spec:** `docs/superpowers/specs/2026-11-30-retro-environment-improvements-design.md`

## Global Constraints

- Baseline before Task 1: `Ran 40 tests ... OK` and `checks=161 failed=0`.
- No redesign, no new sections, no copy rewriting beyond the mechanical em dash replacement and the duration-list wiring.
- The six critique priorities from the earlier review (fictional testimonials, WhatsApp closure, disclosure placement, visual identity, etc.) are explicitly out of scope.
- U+2014 em dash (`—`) is banned in `demos/**/*.html`; U+2013 en dash (`–`) stays because it is used as a real range in opening hours.
- `demo_smoke.py` may mutate the page DOM for a preflight probe but must not edit any project file. Temp profile lives under `/tmp`.
- The Freelance copy of the rental demo is a mirror. Only `demos/` is edited.
- `~/.config/opencode/AGENTS.md` is user-owned but path B explicitly authorizes replacing its skill-routing block.

## Review Focus

1. Every demo gets a rendered probe, not just the root page. Pinned by `--target demos/` in Task 2 and the pre-commit hook in Task 5.
2. Static checks catch the exact patterns found in review: raw HTML interpolation, suppressed focus ring, em dash decoration, duplicated duration lists. Pinned by four RED tests in Task 1.
3. The global steering file shrinks without losing routing rules. Pinned by the verbatim moved table in Task 4.
4. No accidental demo redesign. Pinned by `git diff --stat -- demos/rental-mobil` in Task 3 and Task 5.

---

### Task 1: Pin the mechanical rules with failing tests

**Files:**
- Create: `tests/test_demos.py`

**Interfaces:**
- Consumes: the four patterns listed in the design doc.
- Produces: four failing assertions that Task 3 must satisfy. Existing `tests/test_portfolio.py` stays untouched.

- [ ] **Step 1: Create `tests/test_demos.py` with this exact skeleton**

```python
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos/rental-mobil"


def read(path):
    return path.read_text(encoding="utf-8") if path.exists() else ""


class DemoStaticTest(unittest.TestCase):
    def test_no_em_dash_in_demo_html(self):
        for path in sorted((ROOT / "demos").rglob("*.html")):
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertNotIn("\u2014", read(path))

    def test_rental_form_controls_keep_visible_focus(self):
        css = read(DEMO / "css/styles.css")
        self.assertNotIn("outline: none", css)
        self.assertIn(":focus-visible", css)
        self.assertIn("outline: 3px", css)

    def test_booking_escapes_user_input(self):
        js = read(DEMO / "js/booking.js")
        body = re.search(r"function showSuccess\(payload\) \{(.*?)\n  \}", js, re.S)
        self.assertIsNotNone(body)
        self.assertIn("escapeHtml(payload.name)", body.group(1))
        self.assertNotIn("${payload.name}", body.group(1))
        self.assertNotIn("${notes}", body.group(1))
        self.assertNotIn("${payload.message}", body.group(1))
        self.assertIn("getWhatsAppUrl", js)
        self.assertIn("encodeURIComponent(message)", read(DEMO / "js/data.js"))

    def test_duration_options_have_one_source(self):
        data = read(DEMO / "js/data.js")
        home = read(DEMO / "js/home.js")
        booking = read(DEMO / "js/booking.js")
        katalog = read(DEMO / "js/katalog.js")
        options = re.search(r"const DURATION_OPTIONS = \[([^\]]+)\]", data)
        self.assertIsNotNone(options)
        self.assertEqual(
            [int(value) for value in re.findall(r"\d+", options.group(1))],
            [1, 2, 3, 4, 5, 6, 7, 10, 14, 21, 30],
        )
        self.assertIn("diskon 10%", data)
        self.assertIn("normalizeDays", data)
        for label, source in (("home", home), ("booking", booking), ("katalog", katalog)):
            with self.subTest(source=label):
                self.assertIn("DURATION_OPTIONS" if label != "katalog" else "normalizeDays", source)
        for page in ("index.html", "booking.html"):
            html = read(DEMO / page)
            with self.subTest(page=page):
                self.assertIsNone(re.search(r'<option value="\d+">\d+ hari', html))
```

- [ ] **Step 2: Verify RED**

Run: `python3 -m unittest tests.test_demos -v 2>&1 | tail -40`
Expected: four failures (`em dash`, `outline: none`, `escapeHtml`/`${payload.name}`, missing `DURATION_OPTIONS`). No import errors.
Run: `python3 -m unittest discover -s tests 2>&1 | tail -5`
Expected: `FAILED`, 4 failures, 40 passing tests.

- [ ] **Step 3: Commit the failing tests**

```bash
git add tests/test_demos.py
git commit --no-verify -m "test: pin demo mechanical guardrails"
```

The pre-commit hook runs the full suite and would reject an intentional RED commit.

### Task 2: Add the target-aware render probe

**Files:**
- Create: `tests/demo_smoke.py`
- Modify: `.githooks/pre-commit` (one line only; full hookup happens in Task 5)

**Interfaces:**
- Consumes: `browser_smoke.free_port`, `browser_smoke.wait_for_bidi`, `browser_smoke.WebSocket`, `browser_smoke.evaluate`.
- Produces: CLI `python3 tests/demo_smoke.py --target <file|dir>` with default `demos/`, a mutation preflight, console capture, and 390/1366 overflow checks printed as JSON with a final `checks=N failed=M` line.

- [ ] **Step 1: Write `tests/demo_smoke.py`**

Requirements for the implementation:
- Insert `Path(__file__).parent` into `sys.path`, then `import browser_smoke as bs`; do not copy the WebSocket implementation.
- `argparse` with `--target` default `demos/`; resolve against `ROOT`. A file target yields one page; a directory target yields every `*.html` under it, sorted. Reject a path outside `ROOT`.
- One `http.server.ThreadingHTTPServer` rooted at `ROOT`, with a `do_GET` route `/__demo_probe_<width>__<index>.html` returning a harness whose `<iframe>` width is `<width>` and whose `src` is `"/" + str(page.relative_to(ROOT))`. Suppress server logs.
- Launch Firefox with `shutil.which("firefox")`, `--headless --no-remote --profile <tempdir> --remote-debugging-port=<port> --remote-allow-hosts=127.0.0.1`, plus `bs.wait_for_bidi`, `bs.WebSocket`, `session.new`, `session.subscribe(["log.entryAdded"])`.
- `PREFLIGHT` JS: change `doc.title`, append an inline script setting `window.__demoProbe`, resolve `{titleBefore, titleAfter, probeFlag, scriptCountBefore, scriptCountAfter}`. It runs in the iframe document exactly as in `/tmp/opencode/rental_assessment_b.py:30-46`.
- `SNAPSHOT` JS: resolve `{href, viewport, scrollWidth, escaping}` where `escaping` lists up to 8 non-fixed elements with `getBoundingClientRect().right > win.innerWidth + 1` or `left < -1`.
- For every page and both widths: navigate, run `PREFLIGHT` once, run `SNAPSHOT`, then count `log.entryAdded` events of level `error` from `client.events`. Check that preflight flags are true, `scrollWidth == viewport`, `escaping` is empty, and console errors are zero.
- `finally`: `client.close()`, `browser.terminate()` with `wait(timeout=10)` then `kill()`, `shutil.rmtree(profile, ignore_errors=True)`, `server.shutdown()`, `server.server_close()`.
- Print `json.dumps(result, indent=2, ensure_ascii=False)` and a final `checks=N failed=M` line. Exit `0` when `failed == 0`, else `1`. If Firefox is unavailable, print `{"browser":"unavailable"}` and exit `2`.
- Every path written by the script is under `/tmp`; no project file is opened for writing.

- [ ] **Step 2: Verify the script on a single page**

Run: `python3 tests/demo_smoke.py --target demos/rental-mobil/index.html 2>&1 | tail -20`
Expected: JSON with `preflight.probeFlag: true`, entries for widths 390 and 1366, `console: []`, final line `checks=... failed=0`, exit `0`.

- [ ] **Step 3: Verify the directory target**

Run: `python3 tests/demo_smoke.py --target demos 2>&1 | tail -3`
Expected: final line `checks=... failed=0`; no project file modified (`git status --porcelain` shows only the new script and the RED test from Task 1).

- [ ] **Step 4: Wire the hook and commit**

Append this line to `.githooks/pre-commit`:

```sh
python3 tests/demo_smoke.py --target demos/
```

Run `git add tests/demo_smoke.py .githooks/pre-commit` and `git commit --no-verify -m "test: add target-aware demo render probe"`. Use `--no-verify` because Task 1 tests are still RED.

### Task 3: Make the static checks green with mechanical fixes

**Files:**
- Modify: `demos/rental-mobil/js/data.js`, `js/home.js`, `js/booking.js`, `js/katalog.js`, `css/styles.css`, `index.html`, `booking.html`, `faq.html`, `detail.html`, `katalog.html`, `kontak.html`

**Interfaces:**
- Consumes: the four tests from Task 1.
- Produces: passing static suite and unchanged rendered smoke count of 161.

- [ ] **Step 1: Add shared helpers in `js/data.js`**

After `const DELIVERY_FEES`, add:

```js
const DURATION_OPTIONS = [1, 2, 3, 4, 5, 6, 7, 10, 14, 21, 30];
const DEFAULT_DAYS = 3;

function normalizeDays(value) {
  const days = Number(value);
  return DURATION_OPTIONS.includes(days) ? days : DEFAULT_DAYS;
}

function durationLabel(days) {
  return days + " hari" + (days >= 7 ? " (diskon 10%)" : "");
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}
```

Change `calcBooking` to use `const safeDays = normalizeDays(days);` instead of the `Math.max/Math.min` clamp. Keep the `Math.round(base * 0.1)` discount rule unchanged.

- [ ] **Step 2: Populate the two duration selects from the shared list**

In `js/home.js`, before rendering the grid, fill `#duration` with `DURATION_OPTIONS.map((days) => '<option value="' + days + '">' + durationLabel(days) + "</option>").join("")` and set its value to `String(DEFAULT_DAYS)`. Leave the rest of the file unchanged.

In `js/booking.js`, replace the `paramDays` block with `daysSelect.value = String(normalizeDays(getParam("days")));`. In `showSuccess`, replace `${payload.name}` with `${escapeHtml(payload.name)}`. Do not escape the WhatsApp message or notes: they are plain text passed through `getWhatsAppUrl`, which already applies `encodeURIComponent`. The summary rows and total still use existing static markup.

In `js/katalog.js`, replace any display or pass-through of `getParam("days")` with `normalizeDays(getParam("days"))` so `?days=999` renders and forwards as 3.

- [ ] **Step 3: Restore the focus ring**

In `css/styles.css:359-366`, remove `outline: none;` from the `.input/:focus/.select:focus/.textarea:focus` rule. Keep `border-color`, `background`, and `box-shadow`, and add:

```css
.input:focus-visible,
.select:focus-visible,
.textarea:focus-visible {
  outline: 3px solid rgba(242, 181, 68, 0.7);
  outline-offset: 3px;
}
```

- [ ] **Step 4: Replace decorative em dashes only**

Replace every U+2014 in `demos/**/*.html`: page titles with ` | `, sentence-internal dashes with `. `, testimonial and footer attributions with `, `, and the booking summary placeholder with `-`. Keep U+2013 in `Senin–Minggu` and `07.00–21.00` untouched. No other copy changes.

- [ ] **Step 5: Verify GREEN**

Run: `python3 -m unittest discover -s tests 2>&1 | tail -5`
Expected: `Ran 44 tests ... OK`.
Run: `python3 tests/browser_smoke.py 2>&1 | tail -1`
Expected: `checks=161 failed=0`.
Run: `git diff --stat -- demos/rental-mobil`
Expected: only the five JS/CSS files and five HTML files listed in this task.
Commit: `git add demos/rental-mobil && git commit -m "fix: apply demo mechanical guardrails"`. The pre-commit hook now runs the demo probe too.

### Task 4: Add the judgement doc and compress global steering

**Files:**
- Create: `CODING_STANDARDS.md`
- Modify: `AGENTS.md` (repo root)
- Create: `/home/asnodt/.config/opencode/skill-routing.md`
- Modify: `/home/asnodt/.config/opencode/AGENTS.md`

**Interfaces:**
- Consumes: the approved design doc, path B decision, and the existing global routing table verbatim.
- Produces: one repo pointer for canonical demos, one repo pointer for the judgement rule, one global pointer that loads the routing doc.

- [ ] **Step 1: Write `CODING_STANDARDS.md`**

One rule only:

```markdown
# Coding Standards

## Demo claims

Any fabricated number, rating, testimonial, price, or contact detail in `demos/` must carry a visible "contoh" or "demo" label adjacent to the claim itself, not only in the footer.
```

- [ ] **Step 2: Extend repo `AGENTS.md`**

Append:

```markdown
### Canonical demos

`demos/` is the canonical copy of every demo. The Freelance workspace copy of the rental demo is a maintenance mirror; review and edit `demos/` first.

When writing or reviewing copy inside `demos/`, read `CODING_STANDARDS.md`.
```

Both lines are context pointers: one names the duplicate-mirror branch, one names the fabricated-claim branch.

- [ ] **Step 3: Create the global routing doc**

Write `/home/asnodt/.config/opencode/skill-routing.md` containing the current global lines 3-26 verbatim: the "Anti-slop skills" heading, the paragraph, the situation/load table, the `antislop` `during` mode note, and the supplement line. Do not change any table row.

- [ ] **Step 4: Replace the global block with a pointer**

In `/home/asnodt/.config/opencode/AGENTS.md`, replace lines 3-26 with:

```markdown
## Skill routing

At the start of any task, before exploring files, asking questions, or replying, read `~/.config/opencode/skill-routing.md` and follow it. It decides which global skills to load for code, UI, layout, comments, copy, accessibility, landing-page, and review work.
```

In the "Rendered browser checks" line, append after the existing root command:

```markdown
For a demo under `/home/asnodt/Projects/Portofolio/demos`, run `python3 tests/demo_smoke.py --target <path>` from the repo root instead.
```

Leave the Photo editing and Matt Pocock sections unchanged.

- [ ] **Step 5: Verify and commit**

Run: `diff <(sed -n '3,26p' /home/asnodt/.config/opencode/AGENTS.md.bak) /home/asnodt/.config/opencode/skill-routing.md` after making a temporary backup of the original file, expecting no differences in the moved block; remove the backup afterwards. Run `grep -F 'demo_smoke.py' /home/asnodt/.config/opencode/AGENTS.md` expecting one hit. Commit repo changes: `git add AGENTS.md CODING_STANDARDS.md && git commit -m "docs: point agents to canonical demos and skill routing"`. The global file is outside the repo and is not committed.

### Task 5: Final verification

**Files:** none.

- [ ] **Step 1: Run the wired hook end to end**

Run: `python3 .githooks/pre-commit 2>&1 | tail -6`
Expected: all 44 unittest tests OK, root smoke `checks=161 failed=0`, demo probe `failed=0`.

- [ ] **Step 2: Confirm the worktree**

Run: `git status --porcelain` expecting clean output, and `git log --oneline -5` expecting four new commits plus the earlier setup commit if it was committed separately.

- [ ] **Step 3: Report**

Report the four commit subjects, the two test counts, the demo probe target count, and the exact global file line that was replaced. Do not claim completion without the outputs from Step 1 and Step 2.
