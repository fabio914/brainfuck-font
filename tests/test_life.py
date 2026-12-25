#!/usr/bin/env python3
"""Compares LifeFont with a normal Game of Life, in CoreText and HarfBuzz.
usage: test_life.py font.ttf width height ticks path/to/ctshape [random pattern count] [--browser]
--browser also tests the HarfBuzz in the uharfbuzz package, which is as strict as current browsers."""
import random, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
browser = "--browser" in sys.argv
if browser: sys.argv.remove("--browser")
font, ct = sys.argv[1], sys.argv[5]
W, H, N = map(int, sys.argv[2:5])
count = int(sys.argv[6]) if len(sys.argv) > 6 else 60
MIN = -(-((W + 1) * (H + 2) + 3) // 255)       # see life.py
GUN = "24bo$22bobo$12b2o6b2o12b2o$11bo3bo4b2o12b2o$2o8bo5bo3b2o$2o8bo3bob2o4bobo$10bo5bo7bo$11bo3bo$12b2o!"

def parse_rle(text):
    """Returns the board and whether part of the pattern did not fit."""
    rows, lost = [[]], False
    for n, t in re.findall(r"(\d*)([bo$])", re.sub(r"[^0-9bo$]", "", text.split("!")[0])):
        n = int(n or 1)
        if t == "$": rows += [[] for _ in range(n)]
        else: rows[-1] += [int(t == "o")] * n
    lost = any(c for r, row in enumerate(rows) for x, c in enumerate(row) if r >= H or x >= W)
    rows = [(row + [0] * W)[:W] for row in rows][:H]
    return rows + [[0] * W for _ in range(H - len(rows))], lost
def step(b):
    get = lambda r, c: b[r][c] if 0 <= r < H and 0 <= c < W else 0
    out = []
    for r in range(H):
        out.append([])
        for c in range(W):
            n = sum(get(r + i, c + j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j)
            out[-1].append(int(n == 3 or n == 2 and b[r][c]))
    return out
def expected(text):
    if "!" not in text or len(text) < MIN: return None
    board, lost = parse_rle(text)
    after = text.split("!", 1)[1].replace("\u2026", "...").replace("\u2014", "--")
    t = min(len(after), N)
    for _ in range(t): board = step(board)
    return board, t, lost
def parse(line):
    names = line.strip().strip("[]").split("|")
    if "FRAME" not in names and "FRAME.over" not in names: return None
    cells = [(int(n[3:]), int(n[:2] == "px")) for n in names if n[:3] in ("px.", "no.")]
    if [r for r, _ in cells] != [r for r in range(H) for _ in range(W)]: return f"{len(cells)} cells, out of place"
    gen = [int(n[4:]) for n in names if n.startswith("gen.")]
    return [[c for _, c in cells[r * W:r * W + W]] for r in range(H)], gen[0] if gen else 0, "FRAME.over" in names

rnd = random.Random(1970)
def soup():
    w, h, d = rnd.randint(1, W), rnd.randint(1, min(H, 14)), rnd.choice([.2, .4, .6])
    s = ""
    for _ in range(h):
        row = "".join("o" if rnd.random() < d else "b" for _ in range(w))
        s += re.sub(r"(.)\1+", lambda m: f"{len(m[0])}{m[1]}", row) + "$"
        if len(s) > 170: break
    return s[:180].rstrip("0123456789")
glider = "bo$2bo$3o!"
texts = [glider + "." * t for t in (0, 1, 2, 3, 4, 50, N, N + 9)] + [GUN + "." * t for t in (0, 1, 30, 60, N)]
texts += ["bo$2bo$3o", "!", "...!..", "3o!\u2026\u2014x!", "$$3o!.", f"{W + 1}o!.", f"{H - 1}$3o!..", f"{H}$3o!", f"{W - 3}b3o!.",
          "3o$!...", "3o!", "3o!..", "3o!...", "3o!....", "3o!\u2026", "3o!\u2026..", "a glider: bo$2bo$3o!....", "12$20bo$21bo$19b3o!" + "." * 20, f"{W}o$" * 6 + "!" + "." * 9]
texts += [soup() + "!" + "." * rnd.choice([0, 1, 2, 7, 25, N]) for _ in range(count)]
engines = {"CoreText": [ct, font],
           "HarfBuzz": ["hb-shape", "--no-positions", "--no-clusters", "--font-file", font, "--text-file", "-"]}
NEW_HB = """import sys, uharfbuzz as hb
font = hb.Font(hb.Face(hb.Blob.from_file_path(sys.argv[1])))
for line in sys.stdin:
    b = hb.Buffer(); b.add_str(line.rstrip(chr(10))); b.guess_segment_properties()
    try: hb.shape(font, b)
    except Exception: print("gave up"); continue
    print("|".join(font.glyph_to_string(i.codepoint) for i in b.glyph_infos))"""
if browser: engines["Browser HarfBuzz"] = [sys.executable, "-c", NEW_HB, font]
K = 3
def shape(job):
    cmd, k = job
    r = subprocess.run(cmd, input="\n".join(texts[k::K]) + "\n", text=True, capture_output=True, check=True)
    lines = r.stdout.splitlines(); assert len(lines) == len(texts[k::K])
    return lines
want = [expected(t) for t in texts]
fails = 0
with ThreadPoolExecutor(2 * K) as pool:
    for name, res in [(n, pool.map(shape, [(c, k) for k in range(K)])) for n, c in engines.items()]:
        bad = []
        for k, lines in enumerate(res):
            bad += [t for t, l, w in zip(texts[k::K], lines, want[k::K]) if parse(l) != w]
        fails += len(bad)
        print(f"{name}: {len(texts) - len(bad)}/{len(texts)} match", *(f"\n  FAIL {t[:120]}" for t in bad[:8]))
sys.exit(bool(fails))
