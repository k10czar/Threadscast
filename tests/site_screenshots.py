"""Capture the real UI with synthetic sessions and isolated Edge storage.

Run on Windows with uv run --no-project --with playwright python -m tests.site_screenshots
"""
import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

import narrate as app


def capture():
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    rows = []
    for index, (source, project, title, prompt, reply) in enumerate([
        ("codex", "Atlas", "Search across workspaces", "Can we search by project and file name?",
         "Project filters are ready. I’m indexing **file names** and checking how fast the first results appear."),
        ("claude", "Boreal", "Choose a map style", "Make the trail easier to follow at night.",
         "I tried two options. Do you prefer **brighter trails** or a darker background?"),
        ("codex", "Atlas", "Speed up the dashboard", "What changed after caching?",
         "The dashboard now loads in **320 ms**, down from **1.8 seconds**. All 24 tests passed."),
        ("claude", "Boreal", "Update the quick start", "Add a short example to the guide.",
         "I added a **three-step walkthrough** and checked the links in the guide."),
    ]):
        rows.append(dict(sid=f"example{index}", app=source, n=0, count=1, title=title, project=project,
                         when=(now - timedelta(minutes=index * 4)).isoformat(), prev=False, next=False,
                         prompts=[(0, prompt)], md=reply))

    def sample(percent, minutes, left):
        return dict(remaining=percent, minutes=minutes, resetsAt=now.timestamp() + left * 60)

    settings = dict(widget_on_minimize=True, widget_opacity=.85)
    payloads = {
        "/settings": settings, "/stamp": dict(stamps=app.reply_stamps(rows)),
        "/activity": dict(example0="working", example1="waiting", example2="finished", example3="finished"),
        "/usage": {"claude": dict(windows=dict(short=sample(78, 300, 118), weekly=sample(56, 10080, 3850))),
                   "codex": dict(windows=dict(short=sample(42, 300, 76), weekly=sample(84, 10080, 5100)))},
        "/new-replies": dict(claude=1, codex=2), "/voice-state": dict(state="ready"),
        "/audio-cache": dict(keys=[], pending=[]),
    }

    def handle(route):
        path = urlsplit(route.request.url).path
        if path in app.STATIC_FILES:
            file, mime = app.STATIC_FILES[path]
            return route.fulfill(path=file, content_type=mime)
        if path in ("/", "/usage-widget"):
            body = app.render(rows) if path == "/" else app.render_usage_widget()
            return route.fulfill(body=body, content_type="text/html; charset=utf-8")
        if path == "/settings" and route.request.method == "POST":
            settings.update(route.request.post_data_json)
        route.fulfill(json=payloads.get(path, {}))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(locale="en-US", reduced_motion="reduce")
        context.route("**/*", handle)
        context.add_init_script("localStorage.setItem('theme','orbit'); localStorage.setItem('voice','kokoro:af_heart')")
        main, widget = context.new_page(), context.new_page()
        main.set_viewport_size(dict(width=1800, height=1060))
        widget.set_viewport_size(dict(width=350, height=380))
        main.goto("http://127.0.0.1:8765/")
        widget.goto("http://127.0.0.1:8765/usage-widget")
        widget.evaluate("""() => {
          window.pywebview = {api: {fit_widget() {}}};
          dispatchEvent(new Event('pywebviewready'));
        }""")
        for page in (main, widget):
            page.locator('#widget-pin[aria-pressed="true"]').wait_for()
            page.evaluate("document.fonts.ready")
        widget.click("#widget-pin")
        main.wait_for_selector('#widget-pin[aria-pressed="false"]')
        assert not main.locator('[data-setting="widget_on_minimize"]').is_checked()
        main.click("#widget-pin")
        widget.wait_for_selector('#widget-pin[aria-pressed="true"]')
        main.click("#settings-btn")
        checkbox = main.locator('[data-setting="widget_on_minimize"]')
        checkbox.uncheck()
        widget.wait_for_selector('#widget-pin[aria-pressed="false"]')
        checkbox.check()
        widget.wait_for_selector('#widget-pin[aria-pressed="true"]')
        main.click("#settings-btn")
        main.mouse.move(0, 0)
        widget.mouse.move(0, 0)
        main.evaluate("""() => {
          const last = document.querySelector('#example3-0');
          speechBlocks(last).forEach(block => replyHistory.finish(last, block));
          showActivity();
          document.querySelector('.prompt details').open = true;
        }""")
        assert main.locator('article > .live').count() == 3
        height = widget.locator('.widget-card').evaluate('el => el.offsetHeight')
        widget.set_viewport_size(dict(width=350, height=height))
        for page, name in [(main, "threadscast"), (widget, "usage-widget")]:
            session = context.new_cdp_session(page)
            shot = session.send("Page.captureScreenshot", dict(format="webp", quality=96))
            Path("docs", name + ".webp").write_bytes(base64.b64decode(shot["data"]))
        browser.close()


if __name__ == "__main__":
    capture()
