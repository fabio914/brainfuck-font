#!/usr/bin/env python3
"""Compares the automaton font with a normal implementation, in CoreText and HarfBuzz.
usage: test_rule110.py font.ttf rule rows path/to/ctshape"""
import random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
font, rule, rows, ct = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
rnd = random.Random(rule)
texts = ["0", "1", "11", "0" * 63 + "1", "1" + "0" * 63, "1" * 80, "0" * 150 + "1"]
texts += ["".join(rnd.choices("01", [1 - p, p], k=rnd.randint(1, 90))) for p in (.1, .5, .9) for _ in range(20)]

def expected(text):
    row, live = [int(c) for c in text], [[] for _ in text]
    for n in range(1, rows + 1):
        pad = [0, *row, 0]
        row = [rule >> (pad[i] << 2 | pad[i + 1] << 1 | pad[i + 2]) & 1 for i in range(len(row))]
        for i, alive in enumerate(row):
            if alive: live[i].append(n)
    return [(c, sorted(l)) for c, l in zip(text, live)]
def parse(line):
    out = []
    for g in line.strip().strip("[]").split("|"):
        if g.startswith("typed."): out.append((g[6:], []))
        elif g.startswith("px."): out[-1][1].append(int(g[3:]))
    return [(c, sorted(l)) for c, l in out]
engines = {"CoreText": [ct, font],
           "HarfBuzz": ["hb-shape", "--no-positions", "--no-clusters", "--font-file", font, "--text-file", "-"]}
def check(cmd):
    r = subprocess.run(cmd, input="\n".join(texts) + "\n", text=True, capture_output=True, check=True)
    lines = r.stdout.splitlines()
    assert len(lines) == len(texts)
    return [t for t, l in zip(texts, lines) if parse(l) != expected(t)]
fails = 0
with ThreadPoolExecutor() as pool:
    for name, bad in zip(engines, pool.map(check, engines.values())):
        fails += len(bad)
        print(f"{name}, rule {rule}: {len(texts) - len(bad)}/{len(texts)} match", *(f"\n  FAIL {t}" for t in bad[:4]))
sys.exit(bool(fails))
