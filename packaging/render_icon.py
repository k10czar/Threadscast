"""Rebuild app.ico from the website waveform using Playwright and Edge."""
from pathlib import Path
import struct

from playwright.sync_api import sync_playwright


HERE = Path(__file__).resolve().parent
SIZES = (16, 24, 32, 48, 64, 128, 256)


def render():
    wave = (HERE.parent / "docs/wave.svg").read_text(encoding="utf-8")
    # A 12-unit radius and a 60-degree gap centred at six o'clock.
    icon = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
      <rect width="32" height="32" rx="7.5" fill="#101a34"/>
      <path d="M10 26.392305 A12 12 0 1 1 22 26.392305" fill="none"
            stroke="#697bb3" stroke-width="1.2" stroke-linecap="round"/>
      {bars}
    </svg>"""
    bars = f'<g transform="translate(16 16) scale(.666667) translate(-16 -16)">{wave}</g>'
    # Snap side strokes onto pixel centres, leaving a one-pixel gap.
    small = """
      <path stroke="#b8b7ff" stroke-width="2" d="M7 14v4 M11 12v8 M21 12v8 M25 14v4"/>
      <path stroke="#f2edff" stroke-width="4" d="M16 10v12"/>"""
    directory = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    images = bytearray()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        for size in SIZES:
            page.set_viewport_size({"width": size, "height": size})
            artwork = icon.format(bars=small if size == 16 else bars)
            page.set_content('<style>body{margin:0}svg{display:block}</style>' + artwork)
            png = page.screenshot(omit_background=True)
            offset = 6 + 16 * len(SIZES) + len(images)
            directory.extend(struct.pack("<BBBBHHII", size % 256, size % 256,
                                         0, 0, 1, 32, len(png), offset))
            images.extend(png)
        browser.close()
    (HERE / "app.ico").write_bytes(directory + images)


if __name__ == "__main__":
    render()
