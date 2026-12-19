"""Render both Inno Setup panels from the app's own assets on Windows.

Run with uv run --no-project --with playwright python packaging/render_installer.py
Commit the PNGs alongside setup.iss so releases need no browser or extra tooling.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


HERE = Path(__file__).resolve().parent

PANELS = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<base href="BASE_URL/">
<style>
@font-face { font-family: DM; src: url('../assets/DMSans-Latin.woff2'); font-weight: 400 700; }
body { margin: 0; }
aside {
  width: 328px; height: 628px; display: flex; flex-direction: column;
  align-items: center; color: #f2f3ff; font: 700 41px/1.15 DM, sans-serif;
  letter-spacing: -.05em;
  background: url('../assets/orbit-earth-alpha.webp') 67% bottom / auto 66% no-repeat,
              radial-gradient(ellipse 135% 92% at 84% 76%, #214d87, #17396599 48%, #0b193300 100%),
              linear-gradient(155deg, #0c142a, #13284b 64%, #0a162e);
}
aside img { margin: 74px 0 14px; width: 132px; height: 132px; }
aside small { color: #78e6d0; font: 600 19px/1.4 DM, sans-serif; letter-spacing: -.025em; margin-top: 6px; }
section { width: 128px; height: 128px; display: grid; place-items: center; }
section img { width: 112px; height: 112px; }
</style>
<aside><img src="app.ico" alt="">Threadscast<small>Listen. Monitor. Stay ahead.</small></aside>
<section><img src="app.ico" alt="Threadscast"></section>
</html>
"""


def render():
    with sync_playwright() as pw, TemporaryDirectory() as temp:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(device_scale_factor=2)
        layout = Path(temp) / "wizard.html"
        layout.write_text(PANELS.replace("BASE_URL", HERE.as_uri()), encoding="utf-8")
        page.goto(layout.as_uri())
        page.evaluate("document.fonts.ready")
        if not page.evaluate("document.fonts.check('700 41px DM') && Array.from(document.images).every(i => i.naturalWidth)"):
            raise RuntimeError("Installer branding did not load")
        page.locator("aside").screenshot(path=HERE / "wizard.png")
        page.locator("section").screenshot(path=HERE / "wizard-small.png", omit_background=True)
        browser.close()


if __name__ == "__main__":
    render()
