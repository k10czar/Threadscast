"""Run uv run --with playwright python packaging/render_share.py with Edge installed."""
from pathlib import Path

from playwright.sync_api import sync_playwright


def render():
    here = Path(__file__).resolve().parent
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1200, "height": 630})
        page.goto((here / "share.html").as_uri())
        page.evaluate("document.fonts.ready")
        if not page.evaluate("document.fonts.check('700 96px DM') && document.images[0].naturalWidth"):
            raise RuntimeError("Could not load the brand font or icon")
        page.screenshot(path=here.parent / "docs" / "threadscast-orbit.jpg", quality=93)
        browser.close()


if __name__ == "__main__":
    render()
