"""Landing dashboard previews: header items must not overlap or overflow at any width."""
import os
from playwright.sync_api import sync_playwright

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)
CHECK = """() => {
  const badges = [...document.querySelectorAll('span')].filter(s => s.textContent.trim() === 'Sample data');
  return badges.map(b => {
    const header = b.closest('.border-b');
    const items = [...header.querySelectorAll('span, img, div.rounded-full')].filter(e => {
      const r = e.getBoundingClientRect(); return r.width > 0 && getComputedStyle(e).display !== 'none' && !e.contains(b) && !b.contains(e);
    });
    const br = b.getBoundingClientRect(), hr = header.getBoundingClientRect();
    const overlaps = items.filter(e => { const r = e.getBoundingClientRect();
      return !(r.right <= br.left + 0.5 || r.left >= br.right - 0.5 || r.bottom <= br.top || r.top >= br.bottom); })
      .map(e => (e.textContent || e.tagName).trim().slice(0, 25));
    const clipped = [...header.querySelectorAll('span')].filter(s => s.getBoundingClientRect().right > hr.right + 0.5)
      .map(s => s.textContent.trim().slice(0, 25));
    return { overlaps, clipped, oneLine: b.getBoundingClientRect().height < 24 };
  });
}"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    for w in (320, 360, 390, 430, 768, 1024, 1440):
        ctx = b.new_context(viewport={"width": w, "height": 900}, reduced_motion="reduce")
        ctx.add_init_script("localStorage.setItem('foodsavo_cookie_consent', JSON.stringify({essential:true}));")
        page = ctx.new_page()
        page.goto("http://localhost:3000/", wait_until="networkidle")
        res = page.evaluate(CHECK)
        ok = all(not r["overlaps"] and not r["clipped"] and r["oneLine"] for r in res)
        print(f"{w:5}px {'OK ' if ok else 'BAD'} {res}")
        if w == 390:
            for i, badge in enumerate(page.locator("span", has_text="Sample data").all()):
                hdr = badge.locator("xpath=ancestor::div[contains(@class,'border-b')][1]")
                hdr.scroll_into_view_if_needed()
                hdr.screenshot(path=os.path.join(OUT, f"preview_header_{i}_390.png"))
        ctx.close()
    b.close()
