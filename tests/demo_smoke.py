#!/usr/bin/env python3
"""Rendered smoke probe for a demo page or directory, without editing source."""
import argparse
import http.server
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser_smoke as bs  # noqa: E402

WIDTHS = (390, 1366)
HARNESS = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Demo probe</title></head>
<body style="margin:0"><iframe id="frame" src="/{page}" style="width:{width}px;height:844px;border:0"></iframe></body></html>"""

FRAME_SETUP = r"""
  const frame = document.getElementById('frame');
  if (frame && !(frame.contentDocument && frame.contentDocument.readyState === 'complete')) {
    await new Promise((done) => frame.addEventListener('load', done, {once: true}));
  }
  const win = frame ? frame.contentWindow : window;
  const doc = frame ? frame.contentDocument : document;
"""

PREFLIGHT = r"""
new Promise(async (resolve) => {
""" + FRAME_SETUP + r"""
  const before = doc.title;
  const scriptCountBefore = doc.scripts.length;
  doc.title = 'demo-smoke-mutation-probe';
  const script = doc.createElement('script');
  script.textContent = 'window.__demoProbe = true;';
  doc.head.appendChild(script);
  resolve({
    titleBefore: before,
    titleAfter: doc.title,
    probeFlag: win.__demoProbe === true,
    scriptCountBefore,
    scriptCountAfter: doc.scripts.length
  });
})
"""

SNAPSHOT = r"""
new Promise(async (resolve) => {
""" + FRAME_SETUP + r"""
  const escaping = Array.from(doc.querySelectorAll('body *')).filter((el) => {
    const rect = el.getBoundingClientRect();
    const style = win.getComputedStyle(el);
    return rect.width > 0 && style.position !== 'fixed' &&
      (rect.right > win.innerWidth + 1 || rect.left < -1);
  }).slice(0, 8).map((el) => {
    const rect = el.getBoundingClientRect();
    let clip = null;
    for (let parent = el.parentElement; parent && parent !== doc.documentElement; parent = parent.parentElement) {
      const overflowX = win.getComputedStyle(parent).overflowX;
      if (overflowX !== 'visible') {
        clip = parent.tagName.toLowerCase() + '.' + parent.className + ':' + overflowX;
        break;
      }
    }
    return {
      element: el.tagName.toLowerCase() + '.' + el.className,
      left: Math.round(rect.left),
      right: Math.round(rect.right),
      clippedBy: clip
    };
  });
  resolve({
    href: win.location.href,
    viewport: win.innerWidth,
    scrollWidth: doc.documentElement.scrollWidth,
    escaping
  });
})
"""


def collect_pages(target):
    if target.is_file():
        if target.suffix != ".html":
            raise ValueError("--target must be an HTML file or a directory")
        pages = [target]
    elif target.is_dir():
        pages = sorted(target.rglob("*.html"))
    else:
        raise ValueError("--target does not exist: " + str(target))
    if not pages:
        raise ValueError("no HTML pages under " + str(target))
    return pages


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_GET(self):
        match = re.fullmatch(r"/__demo_probe_(\d+)__(\d+)\.html", self.path.split("?", 1)[0])
        if match:
            width, index = int(match.group(1)), int(match.group(2))
            page = self.server.pages[index].relative_to(ROOT).as_posix()
            body = HARNESS.format(page=page, width=width).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, *args):
        pass


def cleanup(client, browser, profile, server):
    try:
        if client is not None:
            client.close()
    finally:
        browser.terminate()
        try:
            browser.wait(timeout=10)
        except subprocess.TimeoutExpired:
            browser.kill()
        shutil.rmtree(profile, ignore_errors=True)
        server.shutdown()
        server.server_close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default="demos/", help="HTML file or directory under the repo root")
    args = parser.parse_args()

    target = Path(args.target)
    if not target.is_absolute():
        target = ROOT / target
    target = target.resolve()
    try:
        target.relative_to(ROOT)
    except ValueError:
        print(json.dumps({"error": "--target must be inside the repo root"}))
        return 2

    firefox = shutil.which("firefox")
    if not firefox:
        print(json.dumps({"browser": "unavailable", "reason": "firefox not in PATH"}))
        return 2

    try:
        pages = collect_pages(target)
    except ValueError as error:
        print(json.dumps({"error": str(error)}))
        return 2

    http_port = bs.free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", http_port), Handler)
    server.pages = pages
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{http_port}"
    profile = tempfile.mkdtemp(prefix="demo-smoke-firefox-")
    bidi_port = bs.free_port()
    browser = subprocess.Popen([
        firefox, "--headless", "--no-remote", "--profile", profile,
        f"--remote-debugging-port={bidi_port}", "--remote-allow-hosts=127.0.0.1",
        f"{base}/__demo_probe_{WIDTHS[0]}__0.html",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    result = {
        "target": str(target.relative_to(ROOT)),
        "pages": [str(page.relative_to(ROOT)) for page in pages],
        "viewports": list(WIDTHS),
        "checks": 0,
        "failed": 0,
        "details": [],
    }
    client = None
    try:
        if not bs.wait_for_bidi(bidi_port):
            raise RuntimeError("Firefox BiDi endpoint did not start")
        client = bs.WebSocket(f"ws://127.0.0.1:{bidi_port}/session", bidi_port)
        client.send("session.new", {"capabilities": {"alwaysMatch": {"browserName": "firefox"}}})
        client.send("session.subscribe", {"events": ["log.entryAdded"]})
        tree = client.send("browsingContext.getTree", {})
        contexts = tree.get("contexts") or []
        if not contexts:
            raise RuntimeError("no browsing context")
        context = contexts[0]["context"]

        for index, page in enumerate(pages):
            for width in WIDTHS:
                client.send("browsingContext.navigate", {
                    "context": context,
                    "url": f"{base}/__demo_probe_{width}__{index}.html",
                    "wait": "complete",
                })
                preflight = bs.evaluate(client, context, PREFLIGHT)
                snapshot = bs.evaluate(client, context, SNAPSHOT)
                console_errors = [
                    event for event in client.events
                    if event.get("method") == "log.entryAdded"
                    and event.get("params", {}).get("level") == "error"
                ]
                client.events.clear()
                checks = {
                    "titleChanged": preflight.get("titleBefore") != preflight.get("titleAfter"),
                    "probeFlag": preflight.get("probeFlag") is True,
                    "scriptAdded": preflight.get("scriptCountAfter") == preflight.get("scriptCountBefore") + 1,
                    "noOverflow": snapshot.get("scrollWidth") == snapshot.get("viewport"),
                    "noConsoleErrors": len(console_errors) == 0,
                }
                result["checks"] += len(checks)
                result["failed"] += sum(1 for passed in checks.values() if not passed)
                result["details"].append({
                    "page": str(page.relative_to(ROOT)),
                    "width": width,
                    "href": snapshot.get("href"),
                    "escaping": snapshot.get("escaping"),
                    "checks": checks,
                    "consoleErrors": [
                        event.get("params", {}).get("text") for event in console_errors
                    ],
                })
    except Exception as error:
        result["error"] = str(error)
        result["failed"] += 1
    finally:
        cleanup(client, browser, profile, server)

    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"checks={result['checks']} failed={result['failed']}")
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
