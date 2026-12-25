#!/usr/bin/env python3
"""Generates CPUFont: a font whose OpenType GSUB rules are an 8-bit CPU.

Each character from U+E000 to U+EFFF is a 12-bit machine word (see asm.py). The text is

    program ! data input

where data is words below 0x800, and input is any other characters, or words from 0x800 up. The
glyph buffer, once loaded, is the whole machine:

    SCR screen | output OUT | r0..r7 | LH LL F VH VL | program: slot W slot W ... | ! | RAM | input

    OUT     where output is inserted; it also says whether the CPU is still running
    LH LL   the latch: two hex digits, where operands arrive and results are made.
            A digit from 16 to 31 means "minus 16, and carry"
    F       the zero and carry flags
    VH VL   the value on its way to memory
    slot.n  the address of the next word. The word being executed is A instead of W

Registers and RAM are pairs of hex digits too. Every glyph carries its own address, and rules
can ignore any set of glyphs, so a rule that ignores all RAM but byte 37 finds byte 37 right
next to the latch. That gives random access without searching.

Addresses from 128 up are the screen, 32 by 32 pixels. Its glyphs are memory and picture at once: each one
draws the four pixels it holds. They come first, so that the length of the program can't move them. Rules
can only change what is to the right of where they start, so a write to the screen waits in OUT (poke.n)
until the next cycle, which begins at SCR.

A cycle is three lookups: read (operand to latch), execute, and step (go to the next word). They
start other lookups, one for each register, address or operation.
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
from asm import BASE, MEMORY, RAM, WORDS, decode, disassemble

ap = argparse.ArgumentParser()
ap.add_argument("--cycles", type=int, default=2000, help="instructions to run before giving up")
ap.add_argument("-o", "--out", default="CPUFont.ttf")
args = ap.parse_args()

base = TTFont("base/FragmentMono-Regular.ttf")
cmap, shapes = base.getBestCmap(), base.getGlyphSet()

# ---------------------------------------------------------------- glyph names
chars = {c: cmap[c] for c in [*range(32, 127), 0x2013, 0x2014, 0x2026]}     # and smart punctuation
v = {chr(c): g for c, g in chars.items()}
vis = list(chars.values())
code = {g: c for c, g in chars.items()}
X, X2, REG = range(16), range(32), range(8)
W = [f"W.{w:03X}" for w in range(4096)]                 # a word, drawn as what it means
A = [f"A.{w:03X}" for w in range(4096)]                 # the word being executed
TILE = [f"data.{b}" for b in range(256)]                # a data word, drawn as its value
P = {g: g + ".p" for g in vis}                          # comments between the words
KEY = [f"key.{b}" for b in range(256)]                  # an input byte that was given as a word
code.update({g: b for b, g in enumerate(KEY)})
IN = {g: g + ".in" for g in vis + KEY}                  # unread input ...
INH = {g: g + ".inh" for g in vis + KEY}                # ... the next character of it ...
USED = {g: g + ".used" for g in vis + KEY}              # ... and what was read
H = [[f"r{r}h.{x:X}" for x in X] for r in REG]
L = [[f"r{r}l.{x:X}" for x in X] for r in REG]
LH, LL = [f"LH.{x}" for x in X2], [f"LL.{x}" for x in X2]
VH, VL = [f"VH.{x}" for x in X], [f"VL.{x}" for x in X]
F = {(z, c): f"F.{z}{c}" for z in (0, 1) for c in (0, 1)}
SLOT, SLOTJ = [f"slot.{n}" for n in range(WORDS)], [f"jump.{n}" for n in range(WORDS)]
MH = [[f"m{k}h.{x:X}" for x in X] for k in range(MEMORY)]     # from address RAM up, these are the screen
ML = [[f"m{k}l.{x:X}" for x in X] for k in range(MEMORY)]
POKE = {k: f"poke.{k}" for k in range(RAM, MEMORY)}
NH, NL = [f"newh.{x:X}" for x in X], [f"newl.{x:X}" for x in X]     # RAM without an address yet
O = {c: f"o.{c}" for c in [*range(32, 127), 10]}
O_OTHER = "o.other"
MSG = {"time": "?out of time", "left": "?no instruction", "ins": "?bad instruction", "long": "?program too long"}
msg = {k: "msg." + k for k in MSG}
STOP = {k: "OUT." + k for k in ("ok", "ins")}
outs = [*O.values(), O_OTHER, *msg.values()]
flat = lambda t: [g for row in t for g in row]

tiles = [*W, *TILE]
marks = [*A, *P.values(), *IN.values(), *INH.values(), *USED.values(), *flat(H), *flat(L), *LH, *LL, *VH, *VL,
         "LH.off", *F.values(), *SLOT, *SLOTJ, "slot", "wait", "bang", *flat(MH), *flat(ML), *NH, *NL,
         "BOOT", "SCR", "OUT", *POKE.values(), *STOP.values(), "fill", "fill2", *outs]
parts = [f"op.{i}" for i in sorted({disassemble(w)[0] for w in range(4096)})] + \
        [f"arg.{i}" for i in sorted({disassemble(w)[1] for w in range(4096)} - {""})] + [f"px.{x:X}" for x in X[1:]]
order = [".notdef", *vis, *KEY, *tiles, *marks, *parts]
assert len(order) == len(set(order)) < 65536
gid = {g: i for i, g in enumerate(order)}

# ------------------------------------------------------------------- outlines
ADV, OUT_Y, PANEL_Y, SCREEN_Y, PIXEL = 618, -1150, -2050, -2300, 100
def draw(items):
    pen = TTGlyphPen(None)
    for g, scale, x, y in items:
        rec = DecomposingRecordingPen(shapes)
        shapes[g].draw(rec); rec.replay(TransformPen(pen, (scale, 0, 0, scale, x, y)))
    return pen
def text(s, x, y, scale): return [(v[ch], scale, x + i * ADV * scale, y) for i, ch in enumerate(s)]
def box(pen, x0, y0, x1, y1):
    pen.moveTo((x0, y1)); pen.lineTo((x1, y1)); pen.lineTo((x1, y0)); pen.lineTo((x0, y0)); pen.closePath()
glyphs = {g: TTGlyphPen(None).glyph() for g in order}
adv = dict.fromkeys(order, 0)
for g in [".notdef", *vis]: glyphs[g], adv[g] = draw([(g, 1, 0, 0)]).glyph(), ADV
# A word is a small tile with two lines of text and a rule on its left. Words share their halves.
SMALL, TOP_Y, ARG_Y, PAD = .42, 440, 40, 90
def half(s, y): return draw(text(s, PAD, y, SMALL))
for p in parts:
    kind, s = p.split(".", 1)
    if kind == "px":                    # four pixels, a little too big so that no gaps show between them
        pen, bits = TTGlyphPen(None), f"{int(s, 16):04b}0"
        for i in range(4):
            if bits[i] == "1" and (i == 0 or bits[i - 1] == "0"): box(pen, i * PIXEL, -PIXEL - 4, bits.index("0", i) * PIXEL + 4, 0)
        glyphs[p] = pen.glyph(); continue
    pen = half(s, TOP_Y if kind == "op" else ARG_Y)
    if kind == "op": box(pen, 30, -60, 50, 780)
    glyphs[p] = pen.glyph()
def width(*s): return round(PAD + max(map(len, s)) * ADV * SMALL + 80)
for w, g in enumerate(W):
    op, arg = disassemble(w)
    pen = TTGlyphPen(dict.fromkeys(parts))
    pen.addComponent(f"op.{op}", (1, 0, 0, 1, 0, 0))
    if arg: pen.addComponent(f"arg.{arg}", (1, 0, 0, 1, 0, 0))
    glyphs[g], adv[g] = pen.glyph(), width(op, arg)
for b, g in enumerate(TILE):
    s = chr(b) if 33 <= b < 127 else ""
    pen = draw(text(str(b), PAD, TOP_Y, SMALL) + text(s, PAD, ARG_Y, SMALL)); box(pen, 30, -60, 50, 780)
    glyphs[g], adv[g] = pen.glyph(), width(str(b), s)
    if b:                               # byte 0 stays invisible: reading it is the same as reading nothing
        s = chr(b) if 32 <= b < 127 else "?"
        glyphs[KEY[b]], adv[KEY[b]] = draw([(v[s], .7, 0, 0)]).glyph(), round(ADV * .7)
for c, g in O.items():
    if c != 10: glyphs[g] = draw([(chars[c], 1, 0, OUT_Y)]).glyph()
if 0x21B5 in cmap: glyphs[O[10]] = draw([(cmap[0x21B5], 1, 0, OUT_Y)]).glyph()
glyphs[O_OTHER] = draw([(".notdef", 1, 0, OUT_Y)]).glyph()
for k, s in MSG.items(): glyphs[msg[k]] = draw(text(s, 0, OUT_Y, 1)).glyph()
# The registers and flags are drawn by the very glyphs that hold them.
STEP = .5 * ADV
for r in REG:
    for x in X:
        glyphs[H[r][x]] = draw(text(f"r{r} {x:X}", r * 6.2 * STEP, PANEL_Y, .5)).glyph()
        glyphs[L[r][x]] = draw(text(f"{x:X}", (r * 6.2 + 4) * STEP, PANEL_Y, .5)).glyph()
for (z, c), g in F.items(): glyphs[g] = draw(text(("Z" if z else "-") + ("C" if c else "-"), 8 * 6.2 * STEP, PANEL_Y, .5)).glyph()

# A digit of the screen is the picture of its four pixels, moved to where they belong.
for k in range(RAM, MEMORY):
    row, column = divmod(k - RAM, 4)
    for M, half_ in ((MH, 0), (ML, 4)):
        for x in X[1:]:
            pen = TTGlyphPen(dict.fromkeys(parts))
            pen.addComponent(f"px.{x:X}", (1, 0, 0, 1, (column * 8 + half_) * PIXEL, SCREEN_Y - row * PIXEL))
            glyphs[M[k][x]] = pen.glyph()

fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap({**chars, 0xA0: v[" "], **{BASE + w: g for w, g in enumerate(W)}})
fb.setupGlyf(glyphs)
glyf = fb.font["glyf"]
fb.setupHorizontalMetrics({g: (adv[g], getattr(glyf[g], "xMin", 0) or 0) for g in order})
asc, desc = 950, SCREEN_Y - 32 * PIXEL - 100
fb.setupHorizontalHeader(ascent=asc, descent=desc)
fb.setupNameTable({
    "copyright": "Copyright 2022 The Fragment-Mono Project Authors (https://github.com/weiweihuanghuang/fragment-mono). CPU added.",
    "familyName": "CPUFont", "styleName": "Regular", "uniqueFontIdentifier": "CPUFont-Regular",
    "fullName": "CPUFont", "psName": "CPUFont-Regular", "version": "Version 1.000",
    "licenseDescription": "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
    "licenseInfoURL": "https://scripts.sil.org/OFL"})
fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, usWinAscent=asc, usWinDescent=-desc)
fb.setupPost(keepGlyphNames=True)
font = fb.font
addOpenTypeFeaturesFromString(font, f"""
languagesystem DFLT dflt; languagesystem latn dflt;
markClass [{' '.join(outs)}] <anchor 0 0> @O;
feature mkmk {{ position mark [{' '.join(outs)}] <anchor {ADV} 0> mark @O; }} mkmk;
""", tables=["GPOS"])

# ------------------------------------------------------------- GSUB primitives
SINGLE, MULTI, CHAIN, REVERSE = 1, 2, 6, 8
SKIP_TILES = 4                          # tiles are "ligatures" in GDEF, so rules can ignore them
filters, lookups, program = {}, [], []  # mark filter sets; (type, flags, filter, subtables); what runs
cache = {}

def cov(gs):
    c = ot.Coverage(); c.glyphs = sorted(set(gs), key=gid.get); return c
def lookup(kind, subs, see=None, flags=SKIP_TILES):
    """`see` is the set of marks the rules can see. The others are ignored."""
    f = None if see is None else filters.setdefault(frozenset(see), len(filters))
    lookups.append((kind, flags | (0 if f is None else 0x10), f, subs)); return len(lookups) - 1
def single(m):
    key = tuple(m.items())
    if key not in cache:
        s = ot.SingleSubst(); s.mapping = dict(m); cache[key] = lookup(SINGLE, [s], flags=0)
    return cache[key]
def to(target, *sources): return single(dict.fromkeys([g for s in sources for g in s], target))
def multi(m):
    s = ot.MultipleSubst(); s.mapping = {k: list(x) for k, x in m.items()}; return lookup(MULTI, [s], flags=0)
def records(acts):
    out = []
    for i, l in acts:
        r = ot.SubstLookupRecord(); r.SequenceIndex, r.LookupListIndex = i, l; out.append(r)
    return out
def ctx(inp, acts=(), back=(), ahead=()):
    """One rule. inp, back and ahead are lists of glyph sets; `back` lists the nearest first."""
    s = ot.ChainContextSubst(); s.Format = 3
    s.BacktrackCoverage, s.InputCoverage, s.LookAheadCoverage = ([cov(x) for x in y] for y in (back, inp, ahead))
    s.BacktrackGlyphCount, s.InputGlyphCount, s.LookAheadGlyphCount = len(back), len(inp), len(ahead)
    s.SubstLookupRecord = records(acts); s.SubstCount = len(acts)
    return s
def reverse(m, ahead):
    s = ot.ReverseChainSingleSubst(); s.Format = 1
    s.Coverage = cov(m); s.BacktrackCoverage, s.LookAheadCoverage = [], [cov(ahead)]
    s.BacktrackGlyphCount, s.LookAheadGlyphCount = 0, 1
    s.Substitute = [m[g] for g in s.Coverage.glyphs]; s.GlyphCount = len(m)
    return s
def classes(groups, rules):
    """Many rules in one subtable. groups: name -> glyphs. rules: (back, input, ahead, actions), made
    of group names. Groups used in the same part (back, input or ahead) must not overlap."""
    num = {n: i + 1 for i, n in enumerate(groups)}
    s = ot.ChainContextSubst(); s.Format = 2
    def cdef(part):
        d = ot.ClassDef(); d.classDefs = {}
        for n in dict.fromkeys(n for r in rules for n in r[part]):
            for g in groups[n]:
                assert d.classDefs.setdefault(g, num[n]) == num[n], (g, n)
        return d
    s.BacktrackClassDef, s.InputClassDef, s.LookAheadClassDef = cdef(0), cdef(1), cdef(2)
    s.Coverage = cov(g for r in rules for g in groups[r[1][0]])
    sets = [None] * (max(num[n] for r in rules for n in r[1]) + 1)
    for back, inp, ahead, acts in rules:
        r = ot.ChainSubClassRule()
        r.Backtrack, r.Input, r.LookAhead = [num[n] for n in back], [num[n] for n in inp[1:]], [num[n] for n in ahead]
        r.BacktrackGlyphCount, r.InputGlyphCount, r.LookAheadGlyphCount = len(back), len(inp), len(ahead)
        r.SubstLookupRecord = records(acts); r.SubstCount = len(acts)
        i = num[inp[0]]
        if sets[i] is None: sets[i] = ot.ChainSubClassSet(); sets[i].ChainSubClassRule = []
        sets[i].ChainSubClassRule.append(r)
    for x in sets:
        if x: x.ChainSubClassRuleCount = len(x.ChainSubClassRule)
    s.ChainSubClassSet, s.ChainSubClassSetCount = sets, len(sets)
    return s
def digits(name, glyphs_, n=16): return {f"{name}{x}": [glyphs_[x]] for x in range(n)}
def run(i): program.append(i); return i

# ---------------------------------------------------------------------- loader
pAll, inAll, bang = list(P.values()), list(IN.values()), ["bang"]
run(single({v["!"]: "bang"}))
# After the first "!": words below 0x800 are data, until anything else starts the input.
key = single({**IN, "bang": IN[v["!"]], **{W[w]: IN[KEY[w & 255]] for w in range(4096)}})
run(lookup(CHAIN, [ctx([W[:0x800]], [(0, single({W[w]: TILE[w & 255] for w in range(0x800)}))], back=[bang + TILE]),
                   ctx([vis + bang + W], [(0, key)], back=[bang + TILE + inAll])], flags=0))
# Before it: give each word a slot, then let the "!" wake everything from right to left. No "!", no run.
run(multi({g: ["wait", g] for g in W}))
run(lookup(REVERSE, [reverse({**P, "wait": "slot"}, [*bang, *pAll, "slot"])]))
front = [*pAll, "slot", "bang"]
start = multi({g: ["BOOT", g] for g in front})
run(lookup(CHAIN, [ctx([front], back=[front]), ctx([front], [(0, start)])]))
run(multi({"BOOT": ["SCR", *(g for k in POKE for g in (MH[k][0], ML[k][0])), "OUT", *(g for r in REG for g in (H[r][0], L[r][0])), LH[0], LL[0], F[0, 0], VH[0], VL[0]]}))
# Memory: the data, then zeros. Each byte learns its address from the one before.
run(multi({TILE[b]: [TILE[b], NH[b >> 4], NL[b & 15]] for b in range(256)}))
last = bang + NL
run(lookup(CHAIN, [ctx([last], ahead=[NH]), ctx([last], [(0, multi({g: [g, "fill"] for g in last}))])], last + NH))
run(multi({"fill": ["fill2"] * 16})); run(multi({"fill2": [NH[0], NL[0]] * (RAM // 16)}))
byte = {"nh": NH, "nl": NL, "bang": bang, **{f"m{k}": ML[k] for k in range(RAM)}}
name = [single({**dict(zip(NH, MH[k])), **dict(zip(NL, ML[k]))}) for k in range(RAM)]
run(lookup(CHAIN, [classes(byte, [((f"m{k - 1}" if k else "bang",), ("nh", "nl"), (), [(0, name[k]), (1, name[k])])
                                  for k in range(RAM)])], bang + NH + NL + flat(ML[:RAM])))
# Input: undo the editor's smart punctuation, and mark the first character.
em, en, dots = v["\u2014"], v["\u2013"], v["\u2026"]
run(multi({IN[em]: [IN[v["-"]]] * 2, IN[en]: [IN[v["-"]]] * 2, IN[dots]: [IN[v["."]]] * 3}))
head = single({IN[g]: INH[g] for g in IN})
run(lookup(CHAIN, [ctx([inAll], back=[inAll + list(INH.values())]), ctx([inAll], [(0, head)])], inAll + list(INH.values())))
# Program: number the slots, and jump to the first one. A slot that gets no number means there are too many.
number = [((f"s{n - 1}",), ("slot",), (), [(0, to(SLOT[n], ["slot"]))]) for n in range(1, WORDS)]
number.append(((), ("slot",), (), [(0, to(SLOT[0], ["slot"]))]))
run(lookup(CHAIN, [ctx([["slot"]], back=[["slot", SLOT[-1]]]), classes({"slot": ["slot"], **digits("s", SLOT, WORDS)}, number)],
           [*SLOT, "slot"]))
run(lookup(CHAIN, [ctx([["OUT"]], [(0, to(msg["long"], ["OUT"]))], ahead=[["slot"]])], ["OUT", "slot"]))
run(single({SLOT[0]: SLOTJ[0]}))

# ------------------------------------------------------------ cycle 1/3: read
# The operand goes to the latch: a constant, a register, or the address of a jump.
setH, setL = [to(LH[x], LH) for x in X], [to(LL[x], LL) for x in X]
latch = LH + LL
def copy(source, target, sets):
    """Copies a digit to the right, from the glyphs `source` to the one matching `target`."""
    return lookup(CHAIN, [classes({"t": target, **digits("s", source)},
                                  [((f"s{x}",), ("t",), (), [(0, sets[x])]) for x in X])], source + target)
g, rules = {"lh": LH, "ll": LL}, []
for w in range(4096):
    op, d, kind, k = decode(w)
    if kind: g.setdefault((kind, k), []).append(A[w])
for key in g:
    if key[0] == "imm": acts = [(0, setH[key[1] >> 4]), (1, setL[key[1] & 15])]
    elif key[0] == "reg": acts = [(0, copy(H[key[1]], LH, setH)), (1, copy(L[key[1]], LL, setL))]
    else: continue
    rules.append(((), ("lh", "ll"), (key,), acts))
read = lookup(CHAIN, [classes(g, rules)], latch + A)

# --------------------------------------------------------- cycle 2/3: execute
both = lambda f: single({**{LH[b]: LH[f(b)] for b in X}, **{LL[b]: LL[f(b)] for b in X}})
fits = lambda n: n if 0 <= n < 16 else n % 16 + 16
ALU = {"ADD": lambda a, b: a + b, "SUB": lambda a, b: a - b, "AND": lambda a, b: a & b,
       "OR": lambda a, b: a | b, "XOR": lambda a, b: a ^ b}
CARRY = {"ADD": 1, "SUB": -1}
def low(op, r):
    return lookup(CHAIN, [classes({"ll": LL, **digits("a", L[r])},
        [((f"a{a}",), ("ll",), (), [(0, both(lambda b: fits(ALU[op](a, b))))]) for a in X])], L[r] + LL)
def high(op, r):
    g = {"lh": LH, "0": LL[:16], "1": LL[16:], **digits("a", H[r])}
    return lookup(CHAIN, [classes(g, [((f"a{a}",), ("lh",), (str(c),), [(0, both(lambda b: fits(ALU[op](a + c * CARRY.get(op, 0), b))))])
                                      for a in X for c in (0, 1)])], H[r] + latch)
g = {"h0": LH[:1], "h": LH[1:16], "H0": LH[16:17], "H": LH[17:], "l0": [LL[0], LL[16]], "l": LL[1:16] + LL[17:], "f": F.values()}
plain = single({x[b]: x[b % 16] for x in (LH, LL) for b in X2})
flags = lookup(CHAIN, [classes(g, [((), (h, l, "f"), (), [(0, plain), (1, plain), (2, to(F[int(h[-1] + l == "0l0"), int(h[0] == "H")], F.values()))])
                                   for h in ("h0", "h", "H0", "H") for l in ("l0", "l")])], [*latch, *F.values()])
hl = {**digits("h", LH), **digits("l", LL)}
def every(f): return [f(h, l) for h in X for l in X]    # one rule for each value of the latch
sets = [single({**{H[r][b]: H[r][x] for r in REG for b in X}, **{L[r][b]: L[r][x] for r in REG for b in X}}) for x in X]
write = [lookup(CHAIN, [classes({"o": ["OUT"], "rh": H[r], "rl": L[r], **hl},
    every(lambda h, l: ((), ("o", "rh", "rl"), (f"h{h}", f"l{l}"), [(1, sets[h]), (2, sets[l])])))], ["OUT", *H[r], *L[r], *latch]) for r in REG]
shr = lookup(CHAIN, [classes(hl, every(lambda h, l: ((), (f"h{h}", f"l{l}"), (),
    [(0, to(LH[h >> 1 | (l & 1) << 4], LH)), (1, to(LL[l >> 1 | (h & 1) << 3], LL))])))], latch)

# Memory. RAM is to the right of the latch, and the screen to its left.
stop = {k: to(s, ["OUT"]) for k, s in STOP.items()}
off = to("LH.off", LH)                  # without a latch no rule even starts, so a halted CPU costs no time
def load(k):
    if k >= RAM: return [(0, copy(MH[k], LH, setH)), (1, copy(ML[k], LL, setL))]
    hi = lookup(CHAIN, [classes({"lh": LH, "ll": LL, **digits("m", MH[k])},
                                [((), ("lh", "ll"), (f"m{x}",), [(0, setH[x])]) for x in X])], latch + MH[k])
    lo = lookup(CHAIN, [classes({"ll": LL, **digits("m", ML[k])},
                                [((), ("ll",), (f"m{x}",), [(0, setL[x])]) for x in X])], LL + ML[k])
    return [(0, hi), (1, lo)]
setM = [single({M[k][b]: M[k][x] for M in (MH, ML) for k in range(MEMORY) for b in X}) for x in X]
def store(k):
    part = lambda V, M: lookup(CHAIN, [classes({"m": M, **digits("v", V)}, [((), (f"v{x}", "m"), (), [(1, setM[x])]) for x in X])], V + M)
    return [(2, part(VH, MH[k])), (3, part(VL, ML[k]))]
addresses = [(k >> 4, k & 15, k) for k in range(MEMORY)]
loads = lookup(CHAIN, [classes(hl, [((), (f"h{h}", f"l{l}"), (), load(k)) for h, l, k in addresses])], latch)
stores = lookup(CHAIN, [classes({**hl, "vh": VH, "vl": VL}, [((), (f"h{h}", f"l{l}", "vh", "vl"), (), store(k)) for h, l, k in addresses[:RAM]])],
                latch + VH + VL)
poke = lookup(CHAIN, [classes({"o": ["OUT"], **hl}, [((), ("o", f"h{h}", f"l{l}"), (), [(0, to(POKE[k], ["OUT"]))])
                                                     for h, l, k in addresses[RAM:]])], ["OUT", *latch])
def paint(k):
    part = lambda V, M: lookup(CHAIN, [classes({"s": ["SCR"], "m": M, **digits("v", V)},
                                               [((), ("s", "m"), (f"v{x}",), [(1, setM[x])]) for x in X])], ["SCR", *V, *M])
    return [(0, part(VH, MH[k])), (0, part(VL, ML[k]))]
pokes = list(POKE.values())
paints = lookup(CHAIN, [classes({"s": ["SCR"], **{k: [g_] for k, g_ in POKE.items()}},
    [((), ("s", k), (), [*paint(k), (1, to("OUT", pokes))]) for k in POKE])], ["SCR", *pokes])
finish_poke = ctx([["SCR"]], [(0, paints)], ahead=[pokes])
setVH, setVL = [to(VH[x], VH) for x in X], [to(VL[x], VL) for x in X]
value = [[(4, copy(H[r], VH, setVH)), (5, copy(L[r], VL, setVL))] for r in REG]

# Input and output
heads = list(INH.values())
used = single({INH[g]: USED[g] for g in INH})
consume = lookup(CHAIN, [ctx([heads, inAll], [(0, used), (1, head)]), ctx([heads], [(0, used)])], heads + inAll)
typed = {f"i{b}": [INH[g] for g in INH if code[g] == b] for b in range(256)}
get = lookup(CHAIN, [classes({"lh": LH, "ll": LL, **typed},
    [((), ("lh", "ll", f"i{b}"), (), [(0, setH[b >> 4]), (1, setL[b & 15]), (2, consume)]) for b in range(256)] +
    [((), ("lh", "ll"), (), [(0, setH[0]), (1, setL[0])])])], latch + heads)
def printer(f):
    done = {}
    def act(n): return done[f(n)] if f(n) in done else done.setdefault(f(n), multi({"OUT": [*f(n), "OUT"]}))
    return lookup(CHAIN, [classes({"o": ["OUT"], **hl}, every(lambda h, l: ((), ("o",), (f"h{h}", f"l{l}"), [(0, act(h * 16 + l))])))],
                  ["OUT", *latch])
put, putn = printer(lambda n: (O.get(n, O_OTHER),)), printer(lambda n: tuple(O[ord(c)] for c in str(n)))

# A jump marks the slot it goes to and stops executing this word. `step` does the rest.
def target(n): return lookup(CHAIN, [ctx([LL, [SLOT[n]]], [(1, to(SLOTJ[n], [SLOT[n]]))])], LL + [SLOT[n]])
goto = lookup(CHAIN, [classes(hl, [((), (f"h{n >> 4}", f"l{n & 15}"), (), [(1, target(n))]) for n in range(WORDS)])], latch)
rest, wake = single(dict(zip(A, W))), single(dict(zip(W, A)))
TAKEN = {"JMP": F, "JR": F, "JZ": [(1, 0), (1, 1)], "JNZ": [(0, 0), (0, 1)], "JC": [(0, 1), (1, 1)]}

state = {"o": ["OUT"], "lh": LH, "ll": LL, "vh": VH, "vl": VL}
g_jump, g = {**state, **{f: [F[f]] for f in F}}, {**state, "f": F.values()}
for w in range(4096):
    op, d, kind, k = decode(w)
    if op in TAKEN: g_jump.setdefault(op, []).append(A[w])
    else: g.setdefault((op, d), []).append(A[w])
jumps = [((), ("o", "lh", "ll", f, "vh", "vl", op), (), [(1, goto), (6, rest)]) for op in TAKEN for f in TAKEN[op]]
rules = []
for key in [k for k in g if k not in state and k != "f"]:
    op, r = key
    if op in ("LDI", "MOV"): acts = [(0, write[r])]
    elif op in ALU: acts = [(2, low(op, r)), (1, high(op, r)), (1, flags), (0, write[r])]
    elif op == "CMP": acts = [(2, low("SUB", r)), (1, high("SUB", r)), (1, flags)]
    elif op == "SHR": acts = [(1, shr), (1, flags), (0, write[r])]
    elif op == "LD": acts = [(1, loads), (1, flags), (0, write[r])]
    elif op == "ST": acts = [(0, poke), *value[r], (1, stores)]
    elif op == "IN": acts = [(1, get), (1, flags), (0, write[r])]
    elif op in ("OUT", "OUTN"): acts = [(0, put if op == "OUT" else putn)]
    else: acts = [(0, stop["ok" if op == "HLT" else "ins"]), (1, off)]
    rules.append(((), ("o", "lh", "ll", "f", "vh", "vl"), (key,), acts))
execute = lookup(CHAIN, [finish_poke, classes(g_jump, jumps), classes(g, rules)], ["SCR", *pokes, "OUT", *STOP.values(), *latch, *F.values(), *VH, *VL, *A])

# ------------------------------------------------------------ cycle 3/3: step
step = lookup(CHAIN, [classes({"a": A, "slot": SLOT, "jump": SLOTJ, "w": W}, [
    ((), ("a", "slot", "w"), (), [(0, rest), (2, wake)]),
    ((), ("a",), (), [(0, rest)]),
    ((), ("jump", "w"), (), [(0, single(dict(zip(SLOTJ, SLOT)))), (1, wake)])])], A + SLOT + SLOTJ, flags=0)
run(step)
# HarfBuzz limits how many bytes it checks when loading a font, counting shared tables every time they
# are listed. `read` is big, so it is listed once, and each cycle starts it through a tiny lookup.
start = lookup(CHAIN, [ctx([LH], [(0, read)])], LH)
for _ in range(args.cycles):
    for l in (start, execute, step): run(l)

# -------------------------------------------------------------------- epilogue
run(lookup(CHAIN, [finish_poke], ["SCR", *pokes]))
run(lookup(CHAIN, [ctx([["OUT"]], [(0, to(msg["time"], ["OUT"]))], ahead=[A]),
                   ctx([["OUT"]], [(0, to(msg["left"], ["OUT"]))])], ["OUT", *A]))
run(single({**dict(zip(A, W)), "bang": v["!"], STOP["ins"]: msg["ins"],
            **{x: g_ for D in (P, IN, INH, USED) for g_, x in D.items()}}))

# ------------------------------------------------------------------------ GDEF
gdef = newTable("GDEF"); t = gdef.table = ot.GDEF()
t.Version = 0x00010002
t.GlyphClassDef = ot.GlyphClassDef()
t.GlyphClassDef.classDefs = {**dict.fromkeys(vis + KEY, 1), **dict.fromkeys(tiles, 2), **dict.fromkeys(marks, 3)}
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
for kind, flag, f, subs in lookups:
    where.append(pos)
    pos += 6 + 10 * len(subs) + 2 * (f is not None)
assert max(where) < 65536, "too many cycles for 16-bit lookup offsets"
tables, data, seen, size = [], [], {}, pos
for (kind, flag, f, subs), at in zip(lookups, where):
    hdr = 6 + 2 * len(subs) + 2 * (f is not None)
    rec = u16(7, flag, len(subs), *(hdr + 8 * i for i in range(len(subs)))) + (b"" if f is None else u16(f))
    for i, st in enumerate(subs):
        b = blob(st); b += b"\0" * (len(b) % 2)
        if b not in seen: seen[b] = size; size += len(b); data.append(b)
        rec += struct.pack(">HHL", 1, kind, seen[b] - (at + hdr + 8 * i))
    tables.append(rec)
langsys = u16(4, 0) + u16(0, 0xFFFF, 1, 0)
scripts = u16(2) + b"DFLT" + u16(14) + b"latn" + u16(14 + len(langsys)) + langsys * 2
features = u16(1) + b"calt" + u16(8) + u16(0, len(program), *range(len(lookups), len(listing)))
o1 = 10; o2 = o1 + len(scripts); o3 = o2 + len(features)
body = u16(1, 0, o1, o2, o3) + scripts + features + u16(len(listing), *(where[i] for i in listing)) + b"".join(tables + data)
gsub = DefaultTable("GSUB"); gsub.data = body; font["GSUB"] = gsub
font.save(args.out)
print(f"{args.out}: {len(order)} glyphs, {len(lookups)} distinct lookups, {len(program)} executed, "
      f"{args.cycles} cycles, GSUB {len(body) // 1024} KB")
