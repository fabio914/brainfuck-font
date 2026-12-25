#!/usr/bin/env python3
"""Generates LifeFont: a font that plays Conway's Game of Life.

Type a pattern in RLE, the usual Life format, and end it with "!". Every character
after that is one tick of the clock:   bo$2bo$3o!....

Loading copies the pattern to the front of the text and unrolls it into a board:

    FRAME | ghost row NL | cells NL | cells NL | ... | ghost row | typed text ! ticks

Every row is the same length, so the cell above is always W+1 glyphs back. Lookups edit
left to right, and a cell must not see a neighbour's new value too early, so a cell
alternates between two alphabets and always carries its previous value along:

    A.vh   v = alive now,  h = live cells among itself and its left/right neighbours
    B.hn   h = as above,   n = alive in the next generation

One generation is three lookups: wake (cells whose clock says to start now), sum (B to A)
and rule (A to B). A pattern with T ticks sleeps until only T generations are left.
"""
import argparse, struct
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.ttLib.tables.DefaultTable import DefaultTable
from fontTools.ttLib.tables.otBase import OTTableWriter
from fontTools.fontBuilder import FontBuilder
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

ap = argparse.ArgumentParser()
ap.add_argument("--width", type=int, default=40)
ap.add_argument("--height", type=int, default=30)
ap.add_argument("--ticks", type=int, default=200, help="last generation the font can reach")
ap.add_argument("--chars", type=int, default=200, help="longest pattern, in characters")
ap.add_argument("--light", action="store_true", help="stay within HarfBuzz's work limit, for browsers")
ap.add_argument("-o", "--out", default="LifeFont.ttf")
args = ap.parse_args()
W, H, N = args.width, args.height, args.ticks
# HarfBuzz allows each text 4096 units of work per character (65536 at least), and a rule that
# matches is charged for its whole reach, even if it changes nothing. Rules that fail are free,
# so the light version skips only whole empty rows. That is slower, but goes much further.
SKIPS = [W] if args.light else [20, 5, 1]
# CoreText stops once a text has grown to 256 glyphs per character, so shorter ones get no board.
MIN = -(-((W + 1) * (H + 2) + 3) // 255)

base = TTFont("base/FragmentMono-Regular.ttf")
cmap, shapes = base.getBestCmap(), base.getGlyphSet()

# ---------------------------------------------------------------- glyph names
chars = {c: cmap[c] for c in [*range(32, 127), 0x2013, 0x2014, 0x2026]}
v = {chr(c): g for c, g in chars.items()}
vis = list(chars.values())
P = {g: g + ".p" for g in vis}                          # pattern text, before the "!"
TOK = "0123456789bo$"
U = {t: "unread." + t for t in TOK}                     # not copied to the front yet
T = {t: "tok." + t for t in TOK}
RUN = {(t, n): f"run.{t}.{n}" for t in "bo$" for n in range(1, 100)}
COL = {(a, c): f"col.{a}.{c}" for a in (0, 1) for c in range(W)}    # cell in column c
DROP = {0: "drop", 1: "lost"}                           # fell off the board: a dead cell, a live one
CELL = {0: "cell.0", 1: "cell.1"}
SLEEP = {(a, t): f"sleep.{a}.{t}" for a in (0, 1) for t in range(1, N + 1)}
A = {(a, h): f"A.{a}{h}" for a in (0, 1) for h in range(a, 3 + a)}
B = {(h, n): f"B.{h}{n}" for h in range(4) for n in (0, 1)}
A[0, 0] = B[0, 0] = "empty"                             # the same in both, so empty space needs no edits
NL = {r: f"NL.{r}" for r in range(H)}
TICK = {t: f"tick.{t}" for t in range(1, N + 1)}
BANG = {t: f"bang.{t}" for t in range(N + 1)}
PX = {(a, r): f"{'px' if a else 'no'}.{r}" for a in (0, 1) for r in range(H)}
LABEL = {t: f"gen.{t}" for t in range(1, N + 1)}

any_ = ["empty", *(x for x in [*A.values(), *B.values()] if x != "empty"), "ghost", "NL.top", *NL.values()]  # everything on a running board
solid = [*vis, *PX.values(), "return", *LABEL.values()]             # GDEF bases: take up space
gone = ["drop"]                                                     # GDEF ligature: skipped by the board
marks = [*P.values(), *U.values(), *T.values(), *RUN.values(), *COL.values(), *CELL.values(), *SLEEP.values(),
         *any_, "NL", "tick", "tick.x2", "tick.x3", *TICK.values(), *BANG.values(), "BOOT", "COPY", "lost", "FRAME", "FRAME.over"]
order = [".notdef", *solid, *gone, *marks]
assert len(order) == len(set(order)) < 65536
gid = {g: i for i, g in enumerate(order)}

# ------------------------------------------------------------------- outlines
ADV, PITCH, GAP, TOP, SMALL = 618, 400, 40, -300, .75
# In a web page, long patterns should fit the field, which also clips anything left of the text.
TEXT, LEFT = (.6, 100) if args.light else (1, 0)
def draw(items):
    pen = TTGlyphPen(None)
    for g, scale, x, y in items:
        flat = DecomposingRecordingPen(shapes)
        shapes[g].draw(flat); flat.replay(TransformPen(pen, (scale, 0, 0, scale, x, y)))
    return pen
def text(s, x, y, scale=SMALL): return [(v[ch], scale, x + i * ADV * scale, y) for i, ch in enumerate(s)]
def box(pen, x0, y0, x1, y1):
    pen.moveTo((x0, y1)); pen.lineTo((x1, y1)); pen.lineTo((x1, y0)); pen.lineTo((x0, y0)); pen.closePath()
def frame(message=""):
    x0, x1, y1, e, bottom = LEFT, LEFT + W * PITCH, TOP, 30, TOP - H * PITCH
    pen = draw(text(message, LEFT, bottom - 700))
    pad = GAP
    box(pen, x0 - pad - e, y1 + pad, x1 + pad, y1 + pad + e); box(pen, x0 - pad - e, bottom - e, x1 + pad, bottom)
    box(pen, x0 - pad - e, bottom, x0 - pad, y1 + pad); box(pen, x1, bottom, x1 + e, y1 + pad)
    return pen.glyph()
glyphs = {g: TTGlyphPen(None).glyph() for g in order}
adv = dict.fromkeys(order, 0)
for g in [".notdef", *vis]: glyphs[g], adv[g] = draw([(g, TEXT, 0, 0)]).glyph(), round(ADV * TEXT)
for (a, r), g in PX.items():
    adv[g] = PITCH
    if a:
        pen = TTGlyphPen(None)
        box(pen, LEFT, TOP - (r + 1) * PITCH + GAP, LEFT + PITCH - GAP, TOP - r * PITCH); glyphs[g] = pen.glyph()
for t, g in LABEL.items():
    s = f" gen {t}" + (" (last)" if t == N else "")
    glyphs[g], adv[g] = draw([(v["!"], TEXT, 0, 0), *text(s, ADV * TEXT, 0, SMALL * TEXT)]).glyph(), int(ADV * TEXT * (1 + SMALL * len(s)))
glyphs["FRAME"], glyphs["FRAME.over"] = frame(), frame("?pattern too big")

fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap(chars)
fb.setupGlyf(glyphs)
glyf = fb.font["glyf"]
fb.setupHorizontalMetrics({g: (adv[g], getattr(glyf[g], "xMin", 0) or 0) for g in order})
asc, desc = 950, TOP - H * PITCH - 900                  # one tall line, so nothing gets clipped
fb.setupHorizontalHeader(ascent=asc, descent=desc)
name = "LifeFontWeb" if args.light else "LifeFont"
fb.setupNameTable({
    "copyright": "Copyright 2022 The Fragment-Mono Project Authors (https://github.com/weiweihuanghuang/fragment-mono). Game of Life added.",
    "familyName": name, "styleName": "Regular", "uniqueFontIdentifier": f"{name}-Regular",
    "fullName": name, "psName": f"{name}-Regular", "version": "Version 1.000",
    "licenseDescription": "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
    "licenseInfoURL": "https://scripts.sil.org/OFL"})
fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, usWinAscent=asc, usWinDescent=-desc)
fb.setupPost()
font = fb.font
# After each row, move the pen back to the left edge.
addOpenTypeFeaturesFromString(font, f"languagesystem DFLT dflt; languagesystem latn dflt;"
                              f"feature dist {{ pos return <0 0 {-W * PITCH} 0>; }} dist;", tables=["GPOS"])

# ------------------------------------------------------------- GSUB primitives
SINGLE, MULTI, LIGA, CHAIN, REVERSE = 1, 2, 4, 6, 8
SKIP_BASE, SKIP_GONE = 2, 4
filters, lookups, program = [], [], []
def cov(gs):
    c = ot.Coverage(); c.glyphs = sorted(set(gs), key=gid.get); return c
def lookup(kind, subs, only=None, flags=0):
    """only: see just these marks (and no typed text)."""
    f = None
    if only is not None:
        s = frozenset(only); flags |= SKIP_BASE | SKIP_GONE * (not s & set(gone)) | 0x10
        if s not in filters: filters.append(s)
        f = filters.index(s)
    lookups.append((kind, flags, f, subs)); return len(lookups) - 1
def run(i): program.append(i); return i
def single(m): s = ot.SingleSubst(); s.mapping = dict(m); return lookup(SINGLE, [s])
def multi(m): s = ot.MultipleSubst(); s.mapping = {k: list(x) for k, x in m.items()}; return lookup(MULTI, [s])
def to(g, groups): return single({x: g for x in groups})
def records(acts):
    out = []
    for i, l in acts:
        r = ot.SubstLookupRecord(); r.SequenceIndex, r.LookupListIndex = i, l; out.append(r)
    return out
def ctx(inp, acts=(), back=(), ahead=()):
    """Coverage-based rule. `back` is listed nearest glyph first."""
    s = ot.ChainContextSubst(); s.Format = 3
    c = cov
    s.BacktrackCoverage, s.InputCoverage, s.LookAheadCoverage = ([c(x) for x in y] for y in (back, inp, ahead))
    s.BacktrackGlyphCount, s.InputGlyphCount, s.LookAheadGlyphCount = len(back), len(inp), len(ahead)
    s.SubstLookupRecord = records(acts); s.SubstCount = len(acts)
    return s
def reverse(m, ahead=None):
    s = ot.ReverseChainSingleSubst(); s.Format = 1
    s.Coverage = cov(m); s.BacktrackCoverage, s.LookAheadCoverage = [], [cov(ahead)] if ahead else []
    s.BacktrackGlyphCount, s.LookAheadGlyphCount = 0, len(s.LookAheadCoverage)
    s.Substitute = [m[g] for g in s.Coverage.glyphs]; s.GlyphCount = len(m)
    return s
def classes(groups, rules):
    """One class-based subtable. rules: (previous, input, next, action), first match wins.
    previous and next are group names or None."""
    num = {n: i + 1 for i, n in enumerate(groups)}
    def cdef(names):
        d = ot.ClassDef(); d.classDefs = {}
        for n in {x for x in names if x}:
            for g in groups[n]:
                assert g not in d.classDefs, g
                d.classDefs[g] = num[n]
        return d
    s = ot.ChainContextSubst(); s.Format = 2
    s.BacktrackClassDef, s.InputClassDef, s.LookAheadClassDef = (cdef(r[i] for r in rules) for i in range(3))
    s.Coverage = cov(g for r in rules for g in groups[r[1]])
    sets = [None] * (max(num[r[1]] for r in rules) + 1)
    for back, inp, ahead, act in rules:
        r = ot.ChainSubClassRule()
        r.Backtrack, r.Input, r.LookAhead = [num[back]] if back else [], [], [num[ahead]] if ahead else []
        r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount = len(r.Backtrack), 1, len(r.LookAhead)
        r.SubstLookupRecord = records([(0, act)]); r.SubstCount = 1
        i = num[inp]
        if sets[i] is None: sets[i] = ot.ChainSubClassSet(); sets[i].ChainSubClassRule = []
        sets[i].ChainSubClassRule.append(r)
    for x in sets:
        if x: x.ChainSubClassRuleCount = len(x.ChainSubClassRule)
    s.ChainSubClassSet, s.ChainSubClassSetCount = sets, len(sets)
    return s

# ---------------------------------------------------------------------- loader
bang = BANG[0]
run(single({v["!"]: bang}))
SMART = {v["\u2026"]: "tick.x3", v["\u2014"]: "tick.x2", v["\u2013"]: "tick.x2"}      # editors rewrite ... and --
ticks = single({**dict.fromkeys([*vis, bang], "tick"), **SMART})
anyTick = ["tick", "tick.x2", "tick.x3"]
run(lookup(CHAIN, [ctx([[*vis, bang]], [(0, ticks)], back=[[bang, *anyTick]])]))
pAll = list(P.values())
run(lookup(REVERSE, [reverse(P, [bang, *pAll])]))       # no "!", no board
start = pAll + [bang]
run(lookup(CHAIN, [ctx([start], back=[pAll]), ctx([start], [(0, multi({g: ["BOOT", g] for g in start}))], ahead=[start + anyTick] * (MIN - 1))]))
run(multi({"tick.x2": ["tick"] * 2, "tick.x3": ["tick"] * 3}))
run(multi({"BOOT": ["FRAME", *["ghost"] * W, "NL.top", "COPY"]}))
run(single({**{x: g for g, x in P.items()}, **{P[v[t]]: U[t] for t in TOK}}))
# Copy the pattern to the front, one character per lookup.
# Matching the pair means the next character has to wait for the next lookup.
taken = single({U[t]: v[t] for t in TOK})
copy = lookup(CHAIN, [ctx([["COPY"], [U[t]]], [(1, taken), (0, multi({"COPY": [T[t], "COPY"]}))]) for t in TOK],
              ["COPY", *U.values()])
for _ in range(args.chars): run(copy)
# 12b is a ligature of three glyphs, which then splits into twelve cells.
lig = ot.LigatureSubst(); lig.ligatures = {}
for (t, n), name in RUN.items():
    d = [T[x] for x in str(n)] + [T[t]]
    l = ot.Ligature(); l.Component, l.CompCount, l.LigGlyph = d[1:], len(d), name
    lig.ligatures.setdefault(d[0], []).append(l)
for ls in lig.ligatures.values(): ls.sort(key=lambda l: -l.CompCount)
run(lookup(LIGA, [lig]))
run(multi({name: [T[t]] * n for (t, n), name in RUN.items()}))
# Ripple a column number along each row, then pad the row when it ends.
def pad(g, n, *rest): return multi({g: [COL[0, 0]] * n + [*rest]})
g = {"b": [T["b"]], "o": [T["o"]], "$": [T["$"]], "COPY": ["COPY"], "top": ["NL", "NL.top"], "drop": list(DROP.values()),
     **{f"c{c}": [COL[0, c], COL[1, c]] for c in range(W)}}
rules = []
for a, t in ((0, "b"), (1, "o")):
    drop = to(DROP[a], [T[t]])
    rules += [("top", t, None, to(COL[a, 0], [T[t]])), ("drop", t, None, drop), (f"c{W - 1}", t, None, drop)]
    rules += [(f"c{c}", t, None, to(COL[a, c + 1], [T[t]])) for c in range(W - 1)]
rules += [("top", "$", None, pad(T["$"], W, "NL")), ("drop", "$", None, to("NL", [T["$"]]))]
rules += [(f"c{c}", "$", None, pad(T["$"], W - 1 - c, "NL")) for c in range(W)]
rules += [("drop", "COPY", None, multi({"COPY": ["NL", "COPY"]}))]
rules += [(f"c{c}", "COPY", None, pad("COPY", W - 1 - c, "NL", "COPY")) for c in range(W)]
run(lookup(CHAIN, [classes(g, rules)]))
# Number the rows, drop the extra ones, and add the missing ones.
g = {"NL": ["NL"], "top": ["NL.top"], "last": [NL[H - 1]], **{f"r{r}": [NL[r]] for r in range(H - 1)}}
run(lookup(CHAIN, [classes(g, [("top", "NL", None, to(NL[0], ["NL"])), ("last", "NL", None, to("drop", ["NL"]))] +
                              [(f"r{r}", "NL", None, to(NL[r + 1], ["NL"])) for r in range(H - 1)])],
           ["NL", "NL.top", *NL.values()]))
crop = single({x: DROP[a] for (a, c), x in COL.items()})
run(lookup(CHAIN, [ctx([list(COL.values())], [(0, crop)], back=[[NL[H - 1], *DROP.values()]])]))
rows = lambda r: [x for k in range(r, H) for x in [CELL[0]] * W + [NL[k]]]
g = {"COPY": ["COPY"], "top": ["NL.top"], **{f"r{r}": [NL[r]] for r in range(H)}}
run(lookup(CHAIN, [classes(g, [("top", "COPY", None, multi({"COPY": rows(0) + ["ghost"] * W}))] +
                              [(f"r{r}", "COPY", None, multi({"COPY": rows(r + 1) + ["ghost"] * W})) for r in range(H)])],
           ["COPY", "NL.top", *NL.values()]))
run(single({x: CELL[a] for (a, c), x in COL.items()}))
lost = ["lost", *U.values(), *T.values()]
run(lookup(CHAIN, [ctx([["FRAME"]], [(0, to("FRAME.over", ["FRAME"]))], ahead=[lost])], ["FRAME", *lost]))
run(single({"lost": "drop"}))
# Count the ticks from the right, then tell every cell when to wake up.
run(lookup(REVERSE, [reverse({"tick": TICK[min(t + 1, N)], bang: BANG[t]}, [TICK[t]]) for t in range(N, 0, -1)] +
                    [reverse({"tick": TICK[1]})]))
run(lookup(REVERSE, [reverse({CELL[a]: SLEEP[a, t] for a in (0, 1)}, [BANG[t], SLEEP[0, t], SLEEP[1, t]])
                     for t in range(N, 0, -1)], [*CELL.values(), *SLEEP.values(), *BANG.values()]))

# ----------------------------------------------------------------- generations
g = {"empty": ["empty"], "B0": [B[h, 0] for h in range(1, 4)], "B1": [B[h, 1] for h in range(4)], "left": [x for (a, h), x in A.items() if a]}
sum_ = lookup(CHAIN, [classes(g, [
    ("left" if l else None, me, "B1" if r else None, to(A[a, l + a + r], g[me]))
    for me, a in (("empty", 0), ("B0", 0), ("B1", 1)) for l, r in ((1, 1), (1, 0), (0, 1), (0, 0))
    if (me, l, r) != ("empty", 0, 0)])], flags=SKIP_GONE)

up = {h: [B[h, 0], B[h, 1]] + ["ghost"] * (h == 0) for h in range(4)}
down = {h: [A[a, h] for a in (0, 1) if (a, h) in A] + ["ghost"] * (h == 0) for h in range(4)}
born, dies = single({x: B[h, 1] for (a, h), x in A.items()}), single({x: B[h, 0] for (a, h), x in A.items()})
far = lambda x: [any_] * W + [x]                        # the glyph W+1 places away
live = lambda n: [x for (a, h), x in A.items() if h + n == 3 or a and h + n == 4]
# Most of the board is empty. Skipping that in long runs keeps this fast.
def skip(n):                                            # n empty cells with nothing above or below
    return ctx([["empty"]] * n, back=[any_] * (W + 1 - n) + [up[0]] * n, ahead=[any_] * (W + 1 - n) + [down[0]] * n)
rules = [skip(n) for n in SKIPS if n <= W]
if not args.light:
    rules.append(ctx([[x for x in A.values() if x not in live(0) and x != "empty"]], [(0, dies)],
                     back=far(up[0]), ahead=far(down[0])))
rules += [ctx([live(i + j)], [(0, born)], back=far(up[i]), ahead=far(down[j]))
          for n in range(4) for i in range(n + 1) for j in [n - i]]
rules.append(ctx([[x for x in A.values() if x != "empty"]], [(0, dies)]))
rule = lookup(CHAIN, rules, flags=SKIP_GONE)
for t in range(N, 0, -1):
    run(single({SLEEP[a, t]: B[0, a] for a in (0, 1)})); run(sum_); run(rule)

# -------------------------------------------------------------------- epilogue
alive, dead = [CELL[1], *(B[h, 1] for h in range(4))], [CELL[0], *(B[h, 0] for h in range(4))]
g = {"1": alive, "0": dead, **{f"r{r}": [NL[r - 1] if r else "NL.top", PX[0, r], PX[1, r]] for r in range(H)}}
run(lookup(CHAIN, [classes(g, [(f"r{r}", str(a), None, to(PX[a, r], g[str(a)])) for a in (0, 1) for r in range(H)])],
           flags=SKIP_GONE))
run(single({**{x: "return" for x in NL.values()}, bang: v["!"], **{BANG[t]: LABEL[t] for t in LABEL},
            **{U[t]: v[t] for t in TOK}}))

# ------------------------------------------------------------------------ GDEF
gdef = newTable("GDEF"); t = gdef.table = ot.GDEF()
t.Version = 0x00010002
t.GlyphClassDef = ot.GlyphClassDef()
t.GlyphClassDef.classDefs = {**dict.fromkeys(solid, 1), **dict.fromkeys(gone, 2), **dict.fromkeys(marks, 3)}
t.AttachList = t.LigCaretList = t.MarkAttachClassDef = None
t.MarkGlyphSetsDef = ot.MarkGlyphSetsDef()
t.MarkGlyphSetsDef.MarkSetTableFormat = 1
t.MarkGlyphSetsDef.Coverage = [cov(s) for s in filters]
t.MarkGlyphSetsDef.MarkSetCount = len(filters)
font["GDEF"] = gdef

# ------------------------- GSUB, assembled by hand so repeats share data (see build.py)
class Ignore:
    def setValue(self, value): pass
def blob(st):
    w = OTTableWriter(tableTag="GSUB"); w["LookupType"] = Ignore()
    st.compile(w, font); return w.getAllData()
u16 = lambda *x: struct.pack(f">{len(x)}H", *x)
listing = [*range(len(lookups)), *program]
pos, where = 2 + 2 * len(listing), []
for kind, flags, f, subs in lookups:
    where.append(pos)
    pos += 6 + 10 * len(subs) + 2 * (f is not None)
assert max(where) < 65536, "too many ticks for 16-bit lookup offsets"
tables, data, seen = b"", b"", {}
for (kind, flags, f, subs), at in zip(lookups, where):
    hdr = 6 + 2 * len(subs) + 2 * (f is not None)
    rec = u16(7, flags, len(subs), *(hdr + 8 * i for i in range(len(subs)))) + (b"" if f is None else u16(f))
    for i, st in enumerate(subs):
        b = blob(st)
        if b not in seen: seen[b] = pos + len(data); data += b + b"\0" * (len(b) % 2)
        rec += struct.pack(">HHL", 1, kind, seen[b] - (at + hdr + 8 * i))
    tables += rec
langsys = u16(4, 0) + u16(0, 0xFFFF, 1, 0)
scripts = u16(2) + b"DFLT" + u16(14) + b"latn" + u16(14 + len(langsys)) + langsys * 2
features = u16(1) + b"calt" + u16(8) + u16(0, len(program), *range(len(lookups), len(listing)))
o1 = 10; o2 = o1 + len(scripts); o3 = o2 + len(features)
body = u16(1, 0, o1, o2, o3) + scripts + features + u16(len(listing), *(where[i] for i in listing)) + tables + data
gsub = DefaultTable("GSUB"); gsub.data = body; font["GSUB"] = gsub
font.save(args.out)
print(f"{args.out}: {W}x{H} board, {N} ticks, {len(order)} glyphs, {len(program)} lookups executed, GSUB {len(body) // 1024} KB")
