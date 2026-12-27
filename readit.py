#!/usr/bin/env python3
"""
readit: finds the text on a page that is too pale to read.

    python readit.py https://example.com
    python readit.py page.html --size 1440x900,390x844 --theme light,dark --picture pale.png
    python readit.py --skill > SKILL.md     teach Claude and other agents to use it

Other checkers compare two colours from the stylesheet. This one opens the page in a real
browser, takes the text away, and measures the pixels that were behind it. So it also sees
text on gradients, on pictures, on glass, and text that is half see-through.

It asks for 4.5 to 1 for normal text and 3 to 1 for large text (WCAG 2.2, level AA), and for
everything that fails it names a colour close to yours that would do.

Needs Python 3.9 and:  pip install playwright pillow numpy && playwright install chromium

Copyright (c) 2026 codetrademarket. MIT licence: use it, change it, build on it.
"""
from __future__ import annotations

import argparse
import colorsys
import io
import json
import re
import sys
import time
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    from playwright.sync_api import Error as PageError
    from playwright.sync_api import sync_playwright
except ImportError:
    sys.exit("readit needs:  pip install playwright pillow numpy && playwright install chromium")

# every piece of text that can be seen right now: where it is, how big, which colour
LIST = r"""() => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', { willReadFrequently: true }), seen = new Map();
  const rgba = (c) => {
    if (!seen.has(c)) {
      cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = c; cx.fillRect(0, 0, 1, 1);
      const d = cx.getImageData(0, 0, 1, 1).data; seen.set(c, [d[0], d[1], d[2], d[3] / 255]);
    }
    return seen.get(c);
  };
  const name = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const path = (e) => { const a = []; while (e && e !== document.body && a.length < 3) { a.push(name(e)); e = e.parentElement; } return a.reverse().join(' > '); };
  const W = innerWidth, H = innerHeight, out = [];
  const add = (e, r, s, colour, text) => {
    if (r.width < 4 || r.height < 4 || r.left < 0 || r.top < 0 || r.right > W + 1 || r.bottom > H + 1) return false;
    // what lies partly under something else is on its way in or out, and can't be measured
    for (const k of [0.08, 0.5, 0.92]) {
      const top = document.elementFromPoint(r.left + r.width * k, r.top + r.height / 2);
      if (!top || !(top === e || e.contains(top) || top.contains(e))) return false;
    }
    let o = 1; for (let x = e; x; x = x.parentElement) o *= +getComputedStyle(x).opacity;
    if (o < 0.05) return false;
    out.push({ r: [r.left, r.top, r.width, r.height].map(Math.round), c: rgba(colour), o, size: parseFloat(s.fontSize), bold: (+s.fontWeight || 400) >= 700, path: path(e), text: text.trim().replace(/\s+/g, ' ').slice(0, 60) });
    return true;
  };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode()); ) {
    if (!n.nodeValue.trim()) continue;
    const e = n.parentElement;
    if (!e || /^(SCRIPT|STYLE|NOSCRIPT|TITLE|OPTION|TEXTAREA)$/.test(e.tagName) || e.closest('svg, [hidden], [aria-hidden="true"], :disabled, [aria-disabled="true"]')) continue;
    const s = getComputedStyle(e);
    if (s.visibility !== 'visible' || /text/.test(s.webkitBackgroundClip || s.backgroundClip || '')) continue;
    const g = document.createRange(); g.selectNodeContents(n);
    for (const r of [...g.getClientRects()].slice(0, 3)) if (add(e, r, s, s.webkitTextFillColor || s.color, n.nodeValue)) break;
  }
  for (const e of document.querySelectorAll('input:not([type=hidden],[type=checkbox],[type=radio],[type=range],[type=file],[type=color],:disabled), textarea:not(:disabled)')) {
    const s = getComputedStyle(e), h = getComputedStyle(e, '::placeholder'), b = e.getBoundingClientRect();
    if (s.visibility !== 'visible' || !(e.value || e.placeholder)) continue;
    const l = parseFloat(s.paddingLeft) + 2, z = parseFloat(s.fontSize), y = e.tagName === 'TEXTAREA' ? b.top + parseFloat(s.paddingTop) : b.top + b.height / 2 - z * 0.6;
    add(e, new DOMRect(b.left + l, y, Math.min(b.width - l * 2, (e.value || e.placeholder).length * z * 0.5), z * 1.2), s, e.value ? s.color : h.color, e.value || e.placeholder);
  }
  return out;
}"""
HIDE = "*,*::before,*::after,*::placeholder{color:transparent!important;-webkit-text-fill-color:transparent!important;text-shadow:none!important;text-decoration-color:transparent!important;caret-color:transparent!important;transition:none!important}"


def light(c) -> np.ndarray:
    """How bright a colour is to the eye, 0 to 1."""
    c = np.asarray(c, float) / 255
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c @ np.array([0.2126, 0.7152, 0.0722])


def ratio(a, b):
    x, y = light(a), light(b)
    return (np.maximum(x, y) + 0.05) / (np.minimum(x, y) + 0.05)


def better(fg, bg, need: float) -> str | None:
    """The closest colour of the same hue that can be read on that background."""
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in fg))
    for step in range(1, 101):
        for way in ((1, -1) if light(bg) < 0.18 else (-1, 1)):
            n = l + way * step / 100
            if 0 <= n <= 1:
                c = [round(v * 255) for v in colorsys.hls_to_rgb(h, n, s)]
                if ratio(c, bg) >= need + 0.03:
                    return "#%02x%02x%02x" % tuple(c)
    return None


def measure(items: list[dict], shot: Image.Image) -> list[dict]:
    """Adds to every piece of text how well it can be read on the pixels behind it."""
    im = np.asarray(shot.convert("RGB"))
    out = []
    for i in items:
        x, y, w, h = i["r"]
        behind = im[max(0, y) : y + h, max(0, x) : x + w].reshape(-1, 3).astype(float)
        if not len(behind):
            continue
        alpha = i["c"][3] * i["o"]
        seen = np.array(i["c"][:3]) * alpha + behind * (1 - alpha)
        each = ratio(seen, behind)
        # on a picture one corner can be fine and the other not: the worst tenth decides
        k = int(np.argsort(each)[int(len(each) * 0.1)])
        large = i["size"] >= 24 or (i["size"] >= 18.66 and i["bold"])
        out.append({**i, "ratio": round(float(each[k]), 2), "need": 3.0 if large else 4.5, "fg": seen[k].round().astype(int).tolist(), "bg": behind[k].round().astype(int).tolist()})
    return out


def quiet(page) -> None:
    """Waits until what moves in has arrived. What turns forever doesn't count."""
    try:
        page.wait_for_function("() => document.getAnimations().every(a => a.playState !== 'running' || a.effect?.getTiming().iterations === Infinity)", timeout=1500)
    except PageError:
        pass


def look(page, url: str, pages: int = 8):
    page.goto(url, wait_until="load")
    try:
        page.wait_for_load_state("networkidle", timeout=2500)
    except PageError:
        pass
    page.evaluate("() => document.fonts.ready.then(() => 1)")
    quiet(page)
    size = page.viewport_size
    y, seen = 0, set()
    for _ in range(pages):
        y = page.evaluate("y => { scrollTo({ top: y, behavior: 'instant' }); return scrollY }", y)
        time.sleep(0.15)
        quiet(page)
        items = page.evaluate(LIST)
        plain = Image.open(io.BytesIO(page.screenshot(scale="css")))
        page.evaluate("css => { const s = document.createElement('style'); s.id = 'readit'; s.textContent = css; document.head.append(s) }", HIDE)
        empty = Image.open(io.BytesIO(page.screenshot(scale="css")))
        page.evaluate("() => document.getElementById('readit').remove()")
        found = []
        for i in measure(items, empty):
            key = (i["path"], i["text"])
            if key not in seen:
                seen.add(key)
                found.append(i)
        yield y, plain, found
        if y + size["height"] >= page.evaluate("() => document.documentElement.scrollHeight") - 2:
            break
        y += int(size["height"] * 0.85)


def draw(shot: Image.Image, bad: list[dict]) -> Image.Image:
    im = shot.convert("RGB")
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.load_default(13)
    except TypeError:  # an old Pillow
        font = ImageFont.load_default()
    for i in bad:
        x, y, w, h = i["r"]
        d.rectangle([x - 4, y - 3, x + w + 4, y + h + 3], outline="#ff2e63", width=2)
        t = f"{i['ratio']:.1f}"
        tw = d.textlength(t, font=font)
        left = x + w + 6 if x + w + tw + 16 < im.width else x - tw - 14
        d.rectangle([left, y - 3, left + tw + 8, y + 15], fill="#ff2e63")
        d.text((left + 4, y - 1), t, fill="white", font=font)
    return im


def main() -> int:
    a = argparse.ArgumentParser(prog="readit", description="Finds the text on a page that is too pale to read, by measuring the pixels behind it.")
    a.add_argument("pages", nargs="*", help="addresses, or .html files")
    a.add_argument("--size", default="1440x900", help="like 1440x900,390x844")
    a.add_argument("--theme", default="light", help="light, dark, or light,dark")
    a.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="a line in localStorage before the page opens, for sites that keep their theme there")
    a.add_argument("--picture", type=Path, help="save a picture with every pale text marked")
    a.add_argument("--json", action="store_true", help="for programs")
    a.add_argument("--skill", action="store_true", help="print the SKILL.md for Claude and other agents")
    a.add_argument("--fail", action="store_true", help="end with an error when something is too pale, for a build")
    a.add_argument("--browser", help="the path of a Chrome or Chromium you already have")
    o = a.parse_args()
    if o.skill:
        print(SKILL, end="")
        return 0
    if not o.pages:
        a.error("give me an address or an .html file")
    say = (lambda *_: None) if o.json else print
    result, looked, marked = [], 0, []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=o.browser)
        for size in o.size.split(","):
            w, h = map(int, size.lower().split("x"))
            for theme in o.theme.split(","):
                context = browser.new_context(viewport={"width": w, "height": h}, color_scheme=theme.strip(), reduced_motion="reduce")
                for line in o.set:
                    context.add_init_script("try { localStorage.setItem(%s, %s) } catch {}" % tuple(json.dumps(v.replace("{theme}", theme)) for v in line.split("=", 1)))
                page = context.new_page()
                for url in o.pages:
                    f = Path(url)
                    where = f.resolve().as_uri() if f.is_file() else url if re.match(r"https?://", url) else "https://" + url
                    kinds: dict[tuple, dict] = {}
                    n = 0
                    try:
                        for _, shot, found in look(page, where):
                            n += len(found)
                            bad = [i for i in found if i["ratio"] < i["need"] - 0.005]
                            for i in bad:
                                k = kinds.setdefault((i["path"], tuple(i["c"])), {**i, "times": 0})
                                k["times"] += 1
                                if i["ratio"] < k["ratio"]:
                                    k.update({x: i[x] for x in ("ratio", "text", "fg", "bg", "need")})
                            if bad and o.picture:
                                marked.append(draw(shot, bad))
                    except PageError as e:
                        say(f"\n{url}  can't be opened: {str(e).splitlines()[0]}")
                        result.append({"page": url, "error": str(e).splitlines()[0]})
                        continue
                    looked += n
                    rows = sorted(kinds.values(), key=lambda i: i["ratio"] / i["need"])
                    for i in rows:
                        i["use"] = better(i["fg"], i["bg"], i["need"])
                    result.append({"page": url, "size": size, "theme": theme, "looked_at": n, "too_pale": [{k: i[k] for k in ("text", "path", "ratio", "need", "fg", "bg", "use", "times")} for i in rows]})
                    say(f"\n{url}  {size} {theme}: {n} pieces of text, " + (f"{len(rows)} kind{'s' * (len(rows) != 1)} too pale" if rows else "all can be read"))
                    for i in rows:
                        c = lambda v: "#%02x%02x%02x" % tuple(v)
                        say(f"  {i['ratio']:>5.2f} of {i['need']:.1f}  “{i['text'][:44]}”" + (f" and {i['times'] - 1} more" if i["times"] > 1 else ""))
                        say(f"{'':16}{i['path']}")
                        say(f"{'':16}{c(i['fg'])} on {c(i['bg'])}" + (f", {i['use']} would do" if i["use"] else ", no text colour can do it here: change the background"))
                context.close()
        browser.close()
    if o.picture and marked:
        width = max(m.width for m in marked)
        sheet = Image.new("RGB", (width, sum(m.height + 12 for m in marked) - 12), "#ff2e63")
        y = 0
        for m in marked:
            sheet.paste(m, (0, y))
            y += m.height + 12
        sheet.save(o.picture)
        say(f"\nThe picture is {o.picture}")
    pale = sum(len(r.get("too_pale", [])) for r in result)
    if o.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print(f"\n{looked} pieces of text looked at, {pale} kind{'s' * (pale != 1)} too pale.")
    return 1 if o.fail and (pale or any("error" in r for r in result)) else 0


SKILL = """---
name: can-you-read-it
description: Use after changing colours, themes, pictures or backgrounds on a web page, and before calling a page finished. Opens it in a browser, measures the pixels behind every text and lists what is too pale, with a colour that would do.
---

# Can you read it?

Looking at a screenshot is not enough to see pale text. Measure it:

```bash
python readit.py http://localhost:3000/ http://localhost:3000/pricing \\
  --size 1440x900,390x844 --theme light,dark --picture /tmp/pale.png
```

- The site keeps its theme in localStorage: add `--set theme={theme}`.
- Look at the picture as well. It shows where the text is.

For each line it prints:

1. Find the rule that sets the colour. Most pale texts share one variable, so change that one
   and not twenty places.
2. Take the colour it proposes, or a stronger one that fits the design. The proposal has the
   same hue and only just passes.
3. "Change the background" means no text colour can do it: put a darker layer between picture and
   text, or move the text off the picture.
4. Run it again, in both themes and both sizes. On a phone lines break elsewhere, and a text that
   was on the dark side of a picture lands on the bright one.

Don't switch the check off for "decoration". If it is words, somebody tries to read it.
"""

if __name__ == "__main__":
    sys.exit(main())
