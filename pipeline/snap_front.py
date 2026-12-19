"""Takes a picture of the taoindex.app front page (the index gauge) for the daily X post.

Usage: python pipeline/snap_front.py [url] [output.png]
"""
import sys

from playwright.sync_api import sync_playwright

URL = "https://taoindex.app/"
OUT = "front.jpg"


def snap(url=URL, out=OUT):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 1100}, device_scale_factor=2,
                                color_scheme="dark")
        page.goto(url, wait_until="networkidle", timeout=60000)
        # Wait until the live index has loaded, then let the fonts settle.
        try:
            page.wait_for_function("document.querySelector('#hero-sub') && document.querySelector('#hero-sub').textContent.trim() !== ''", timeout=20000)
        except Exception:
            pass
        page.wait_for_timeout(1500)
        # The header and the index section, as visitors first see them.
        box = page.locator("#hero-upd").bounding_box()
        bottom = box["y"] + box["height"] + 48 if box else 1100
        page.screenshot(path=out, type="jpeg", quality=90,
                        clip={"x": 0, "y": 0, "width": 1200, "height": min(1100, bottom)})
        browser.close()
    return out


if __name__ == "__main__":
    snap(*(sys.argv[1:3]))
    print("Saved", sys.argv[2] if len(sys.argv) > 2 else OUT)
