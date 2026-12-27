import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

import readit

HERE = Path(__file__).parent
CHROME = os.environ.get("CHROME")

def run(html, *args):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t, "p.html")
        f.write_text("<!doctype html><meta charset=utf-8><body style='margin:20px;background:#fff'>" + html, "utf-8")
        r = subprocess.run([sys.executable, str(HERE / "readit.py"), str(f), "--json", *(["--browser", CHROME] if CHROME else []), *args], capture_output=True, text=True)
        assert r.stdout, r.stderr
        return json.loads(r.stdout), r.returncode

def test_known_numbers():
    r = lambda a, b: round(float(readit.ratio(a, b)), 2)
    assert r((0, 0, 0), (255, 255, 255)) == 21.0
    assert r((119, 119, 119), (255, 255, 255)) == 4.48  # the famous #777
    assert r((118, 118, 118), (255, 255, 255)) == 4.54
    assert r((255, 0, 0), (255, 255, 255)) == 4.0

def test_the_worst_tenth_decides():
    im = Image.new("RGB", (100, 10), "black")
    im.paste("white", (80, 0, 100, 10))
    i = readit.measure([{"r": [0, 0, 100, 10], "c": [255, 255, 255, 1], "o": 1, "size": 16, "bold": False}], im)[0]
    assert i["ratio"] == 1.0

def test_a_better_colour_is_enough_and_close():
    for fg, bg in [((169, 165, 156), (251, 250, 247)), ((60, 60, 90), (18, 19, 21)), ((255, 255, 255), (255, 197, 61))]:
        c = readit.better(fg, bg, 4.5)
        v = [int(c[i : i + 2], 16) for i in (1, 3, 5)]
        assert 4.5 <= float(readit.ratio(v, bg)) < 5.2, (c, float(readit.ratio(v, bg)))

def test_browser_agrees_with_the_book():
    d, code = run("<p style='color:#777'>pale</p><p style='color:#757575'>fine</p><p style='color:#777;font-size:26px'>large is fine</p>", "--fail")
    assert [i["text"] for i in d[0]["too_pale"]] == ["pale"] and code == 1
    assert abs(d[0]["too_pale"][0]["ratio"] - 4.48) < 0.03

def test_see_through_and_pictures():
    d, _ = run("""<p style="opacity:.4">half gone</p>
      <div style="background:linear-gradient(90deg,#000,#fff);width:900px"><p style="color:#fff">left is fine</p><p style="color:#fff;text-align:right">right is not</p></div>""")
    assert {i["text"] for i in d[0]["too_pale"]} == {"half gone", "right is not"}

def test_what_nobody_sees_is_left_out():
    d, code = run("""<p style="color:#eee;display:none">no</p><p style="color:#eee;visibility:hidden">no</p><p aria-hidden="true" style="color:#eee">no</p>
      <button disabled style="color:#eee">no</button><div style="position:relative"><p style="color:#eee">under</p><div style="position:absolute;inset:-9px;background:#fff"></div></div><p>yes</p>""", "--fail")
    assert d[0]["too_pale"] == [] and code == 0

def test_half_covered_text_is_left_out():
    d, _ = run("<div style='position:relative;width:300px'><p style='background:#123;color:#fff'>Half of this line is covered</p><div style='position:absolute;inset:0 70% 0 0;background:#fff'></div></div>")
    assert d[0]["too_pale"] == []

def test_dark_phone_and_long_pages():
    d, _ = run("<style>@media(prefers-color-scheme:dark){body{background:#111!important;color:#333}}</style><p>top</p><div style='height:2600px'></div><p style='color:#ccc'>bottom</p>", "--theme", "light,dark", "--size", "800x600,390x844")
    assert len(d) == 4
    assert [sorted(i["text"] for i in x["too_pale"]) for x in d] == [["bottom"], ["top"], ["bottom"], ["top"]]

def test_field():
    d, _ = run("<style>input::placeholder{color:#ccc;opacity:1}</style><input placeholder='Your name' style='width:300px;font-size:16px'>")
    assert [i["text"] for i in d[0]["too_pale"]] == ["Your name"]

def test_page_that_is_not_there():
    r = subprocess.run([sys.executable, str(HERE / "readit.py"), "http://127.0.0.1:9/", "--fail", *(["--browser", CHROME] if CHROME else [])], capture_output=True, text=True)
    assert "can't be opened" in r.stdout and r.returncode == 1

if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            n += 1
            print("ok  ", k)
    print(n, "tests passed")
