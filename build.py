#!/usr/bin/env python3
"""Generates BrainFont: a font whose OpenType GSUB rules run Brainfuck.

The glyph buffer is the machine:   OUT | tape cells | GO program... ! input...

Every cycle is the same four lookups (alu, seekF, seekB, step). An OpenType
lookup only runs once per layout, so the loop is unrolled by listing the same
four lookups over and over. All the copies point at one shared piece of rule
data, so an extra cycle costs 16 bytes (plus some padding, see below). fontTools won't write that sharing
efficiently, so the GSUB table is assembled by hand at the bottom of this file.
"""
import argparse, struct
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.ttLib.tables.otBase import OTTableWriter
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString

ap = argparse.ArgumentParser()
# 1200 is about the most HarfBuzz (Chrome, Firefox) accepts: it allows 16384 subtable
# visits per font and a cycle uses 13. CoreText (TextEdit, Pages, Safari) has no such
# limit, but each cycle makes every layout of a running program slower.
ap.add_argument("--cycles", type=int, default=1200)
ap.add_argument("-o", "--out", default="BrainFont.ttf")
args = ap.parse_args()

base = TTFont("base/FragmentMono-Regular.ttf")
bcmap, bgs = base.getBestCmap(), base.getGlyphSet()

ADD, MOVE, DEPTH = 16, 4, 8         # longest folded run of +/-, of >/<, bracket nesting
OUT_Y = -1150                       # baseline of the output row
ADV = 618

# ---------------------------------------------------------------- glyph names
chars = list(range(32, 127)) + [0x2013, 0x2014, 0x2026]     # smart dashes, ellipsis
V = {c: bcmap[c] for c in chars}                            # visible glyphs
v = {chr(c): g for c, g in V.items()}
vis = list(V.values())
P = {g: g + ".p" for g in vis}                              # program text
IN = {g: g + ".in" for g in vis}                            # unread input
INH = {g: g + ".inh" for g in vis}                          # next input character
IND = {g: g + ".ind" for g in vis}                          # just consumed
USED = {g: g + ".used" for g in vis}

C = [f"c.{n}" for n in range(256)]                          # tape cell
CUR = [f"cur.{n}" for n in range(256)]                      # cell under the pointer
R = {k: [f"curR{k}.{n}" for n in range(256)] for k in range(1, MOVE + 1)}
L = {k: [f"curL{k}.{n}" for n in range(256)] for k in range(1, MOVE + 1)}

visual = {}                                                 # instruction -> visible glyph
def ins(name, ch): visual[name] = v[ch]; return name
add = {k: ins(f"add.{k}", "+") for k in range(1, ADD + 1)}
sub = {k: ins(f"sub.{k}", "-") for k in range(1, ADD + 1)}
right = {k: ins(f"right.{k}", ">") for k in range(1, MOVE + 1)}
left = {k: ins(f"left.{k}", "<") for k in range(1, MOVE + 1)}
dot, comma, clear, bang = ins("op.put", "."), ins("op.get", ","), ins("op.clear", "["), ins("op.halt", "!")
opn = [ins(f"open.{d}", "[") for d in range(DEPTH)]
cls = [ins(f"close.{d}", "]") for d in range(DEPTH)]
ops = [*add.values(), *sub.values(), *right.values(), *left.values(), dot, comma, clear, *opn, *cls]
instrs = ["GO", *ops, bang]
IP = {i: "ip." + i for i in instrs}
brk = opn + cls
SF = [{b: f"sf{d}.{b}" for b in brk} for d in range(DEPTH)]  # forward jump rippling past b
SB = [{b: f"sb{d}.{b}" for b in brk} for d in range(DEPTH)]  # backward jump rippling past b
skip = {ch: v[ch] + ".s" for ch in "+-<>]"}                  # swallowed by a folded run
bad = {ch: v[ch] + ".bad" for ch in "[]"}
O = {c: f"o.{c}" for c in list(range(32, 127)) + [10]}
O_OTHER = "o.other"
MSG = {"bad": "?bad brackets", "tape": "?tape underflow", "time": "?out of cycles"}
msg = {k: "msg." + k for k in MSG}
outs = [*O.values(), O_OTHER, *msg.values()]

marks = [*P.values(), *IN.values(), *INH.values(), *IND.values(), *USED.values(), *C, *CUR]
for k in range(1, MOVE + 1): marks += R[k] + L[k]
marks += instrs + list(IP.values())
for d in range(DEPTH): marks += [*SF[d].values(), *SB[d].values()]
marks += [*skip.values(), *bad.values(), "crash", "BOOT", "OUT", *outs]
order = [".notdef", *vis, *marks]
assert len(order) == len(set(order)) < 65536
gid = {g: i for i, g in enumerate(order)}

# ------------------------------------------------------------------- outlines
narrow = {"+": (.8, 430), "-": (.8, 430), "<": (.8, 430), ">": (.8, 430),
          "[": (1, 330), "]": (1, 330), ".": (1, 300), ",": (1, 300)}
glyphs, adv = {}, {}
def draw(pairs):
    pen = TTGlyphPen(None)
    for g, t in pairs:
        flat = DecomposingRecordingPen(bgs)
        bgs[g].draw(flat); flat.replay(TransformPen(pen, t))
    return pen.glyph()
for c, g in V.items():
    s, w = narrow.get(chr(c), (1, ADV))
    glyphs[g], adv[g] = draw([(g, (s, 0, 0, s, w / 2 - s * ADV / 2, (1 - s) * 322))]), w
empty = TTGlyphPen(None).glyph()
for g in marks: glyphs[g], adv[g] = empty, 0
at = lambda i: (1, 0, 0, 1, i * ADV, OUT_Y)
for c, g in O.items():
    if c != 10: glyphs[g] = draw([(V[c], at(0))])
glyphs[O[10]] = draw([(bcmap[0x21B5], at(0))]) if 0x21B5 in bcmap else empty
glyphs[O_OTHER] = draw([(".notdef", at(0))])
for k, s in MSG.items(): glyphs[msg[k]] = draw([(v[ch], at(i)) for i, ch in enumerate(s)])
glyphs[".notdef"], adv[".notdef"] = draw([(".notdef", (1, 0, 0, 1, 0, 0))]), ADV

fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap({**V, 0xA0: v[" "]})
fb.setupGlyf(glyphs)
gl = fb.font["glyf"]
fb.setupHorizontalMetrics({g: (adv[g], getattr(gl[g], "xMin", 0) or 0) for g in order})
ASC, DESC = 950, OUT_Y - 300
fb.setupHorizontalHeader(ascent=ASC, descent=DESC)
fb.setupNameTable({
    "copyright": "Copyright 2022 The Fragment-Mono Project Authors (https://github.com/weiweihuanghuang/fragment-mono). Brainfuck interpreter added.",
    "familyName": "BrainFont", "styleName": "Regular", "uniqueFontIdentifier": "BrainFont-Regular",
    "fullName": "BrainFont", "psName": "BrainFont-Regular", "version": "Version 1.000",
    "licenseDescription": "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
    "licenseInfoURL": "https://scripts.sil.org/OFL"})
fb.setupOS2(sTypoAscender=ASC, sTypoDescender=DESC, usWinAscent=ASC, usWinDescent=-DESC)
fb.setupPost(isFixedPitch=0)
font = fb.font

# -------------------------------------------------- GPOS: output glyphs in a row
addOpenTypeFeaturesFromString(font, f"""
languagesystem DFLT dflt; languagesystem latn dflt;
markClass [{' '.join(outs)}] <anchor 0 0> @O;
feature mkmk {{ position mark [{' '.join(outs)}] <anchor {ADV} 0> mark @O; }} mkmk;
""", tables=["GPOS"])

# ------------------------------------------------------------- GSUB primitives
SINGLE, MULTI, CHAIN, REVERSE = 1, 2, 6, 8
filters, lookups = [], []           # mark filter sets; (type, filter index or None, subtables)

def cov(gs):
    c = ot.Coverage(); c.glyphs = sorted(set(gs), key=gid.get); return c
def filt(gs):
    s = frozenset(gs)
    if s not in filters: filters.append(s)
    return filters.index(s)
def lookup(t, subs, f=None):
    lookups.append((t, None if f is None else filt(f), subs)); return len(lookups) - 1
def single(m):
    s = ot.SingleSubst(); s.mapping = dict(m); return lookup(SINGLE, [s])
def multi(m):
    s = ot.MultipleSubst(); s.mapping = {k: list(x) for k, x in m.items()}; return lookup(MULTI, [s])
def records(acts):
    out = []
    for i, l in acts:
        r = ot.SubstLookupRecord(); r.SequenceIndex, r.LookupListIndex = i, l; out.append(r)
    return out
def ctx(inp, acts=(), back=(), ahead=()):
    """Coverage-based rule. `back` is listed nearest glyph first."""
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
def classes(rules, groups):
    """One class-based subtable. groups: name -> glyphs (disjoint).
    rules: (back, input, ahead, actions), tried in order for each first input class."""
    num = {n: i + 1 for i, n in enumerate(groups)}
    def cdef(names):
        d = ot.ClassDef(); d.classDefs = {}
        for n in names:
            for g in groups[n]:
                assert g not in d.classDefs, g
                d.classDefs[g] = num[n]
        return d
    s = ot.ChainContextSubst(); s.Format = 2
    used = lambda i: sorted({n for r in rules for n in r[i]}, key=num.get)
    s.BacktrackClassDef, s.InputClassDef, s.LookAheadClassDef = cdef(used(0)), cdef(used(1)), cdef(used(2))
    s.Coverage = cov(g for r in rules for g in groups[r[1][0]])
    sets = [None] * (max(num[n] for n in used(1)) + 1)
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

program = []                        # top-level lookups, in execution order
def run(i): program.append(i); return i

# ---------------------------------------------------------------------- loader
pAll, inAll = list(P.values()), list(IN.values())
toP, toIN = single(P), single({**IN, bang: IN[v["!"]]})
run(single({v["!"]: bang}))
# Everything after the first ! is input (ripples left to right) ...
run(lookup(CHAIN, [ctx([vis + [bang]], [(0, toIN)], back=[[bang] + inAll])]))
# ... and everything before it is program (ripples right to left). No "!", no run.
run(lookup(REVERSE, [reverse(P, [bang] + pAll)]))
boot1 = multi({g: ["BOOT", g] for g in pAll + [bang]})
run(lookup(CHAIN, [ctx([pAll + [bang]], back=[pAll]), ctx([pAll + [bang]], [(0, boot1)])]))
run(multi({"BOOT": ["OUT", CUR[0], "GO"]}))
# Undo the editor's smart punctuation
em, en, ell = V[0x2014], V[0x2013], V[0x2026]
run(multi({**{D[x]: [D[v["-"]]] * 2 for D in (P, IN) for x in (em, en)},
           **{D[ell]: [D[v["."]]] * 3 for D in (P, IN)}}))
run(lookup(CHAIN, [ctx([[bang], inAll], [(1, single({IN[g]: INH[g] for g in vis}))])]))
# Fold runs: +++++ becomes one add.5 glyph
bfP = {ch: P[v[ch]] for ch in "+-<>[].,"}
stage = [*bfP.values(), *ops]
toSkip = single({bfP[ch]: skip[ch] for ch in "+-<>"})
folds = []
for ch, table in (("+", add), ("-", sub), (">", right), ("<", left)):
    for k in sorted(table, reverse=True):
        folds.append(ctx([[bfP[ch]]] * k, [(0, single({bfP[ch]: table[k]}))] + [(i, toSkip) for i in range(1, k)]))
folds.append(ctx([[bfP["."], bfP[","]]], [(0, single({bfP["."]: dot, bfP[","]: comma}))]))
run(lookup(CHAIN, folds, stage))
# Fold [-] and [+] into one "clear"
run(lookup(CHAIN, [ctx([[bfP["["]], [add[1], sub[1]], [bfP["]"]]],
    [(0, single({bfP["["]: clear})), (1, single({add[1]: skip["+"], sub[1]: skip["-"]})), (2, single({bfP["]"]: skip["]"]}))])], stage))
# Label each bracket with its nesting depth
o_, c_ = [bfP["["]], [bfP["]"]]
setO = [single({o_[0]: opn[d]}) for d in range(DEPTH)]
setC = [single({c_[0]: cls[d]}) for d in range(DEPTH)]
depth = []
for d in range(DEPTH):
    if d + 1 < DEPTH: depth.append(ctx([o_], [(0, setO[d + 1])], back=[[opn[d]]]))
    depth.append(ctx([o_], [(0, setO[d])], back=[[cls[d]]]))
    depth.append(ctx([c_], [(0, setC[d])], back=[[opn[d]]]))
    if d: depth.append(ctx([c_], [(0, setC[d - 1])], back=[[cls[d]]]))
depth += [ctx([o_ + c_], back=[brk + o_ + c_]), ctx([o_], [(0, setO[0])])]
run(lookup(CHAIN, depth, brk + o_ + c_))
run(single({o_[0]: bad["["], c_[0]: bad["]"]}))
unclosed = [b for b in brk if b != cls[0]]
toBad = single({**{b: bad["["] for b in opn}, **{b: bad["]"] for b in cls}})
run(lookup(CHAIN, [ctx([brk], ahead=[brk]), ctx([unclosed], [(0, toBad)])], brk))
badAll = list(bad.values())
run(lookup(CHAIN, [ctx([["GO"]], ahead=[badAll]), ctx([["GO"]], [(0, single({"GO": IP["GO"]}))])], ["GO"] + badAll))

# --------------------------------------------------------------- cycle 1/4: alu
# Sees only OUT, the current cell, the current instruction and the next input.
sym = lambda n: O.get(n, O_OTHER)
groups = {"OUT": ["OUT"]}
for n in range(256):                # current cell, grouped by what "." would print
    groups.setdefault("=" + sym(n), []).append(CUR[n])
val = [k for k in groups if k.startswith("=")]
for i in ops: groups[i] = [IP[i]]
for x in vis: groups["inh:" + x] = [INH[x]]
rules = [((), ("OUT",), (k, dot), [(0, multi({"OUT": [k[1:], "OUT"]}))]) for k in val]
cell = lambda f: single({CUR[n]: f(n) for n in range(256)})
onCur = [((add[k],), cell(lambda n: CUR[(n + k) % 256])) for k in add]
onCur += [((sub[k],), cell(lambda n: CUR[(n - k) % 256])) for k in sub]
onCur += [((right[k],), cell(lambda n: R[k][n])) for k in right] + [((left[k],), cell(lambda n: L[k][n])) for k in left]
zero = cell(lambda n: CUR[0])
onCur += [((clear,), zero)]
code = {g: c for c, g in V.items()}
onCur += [((comma, "inh:" + x), cell(lambda n: CUR[code[x] if code[x] < 256 else 63])) for x in vis]
onCur += [((comma,), zero)]         # end of input reads as 0
# Classes overlap between these three jobs, so each gets its own subtable.
alu_in = {**groups, "cur": CUR}
def alu_table(rs):
    used = {n for r in rs for part in r[:3] for n in part}
    return classes(rs, {k: x for k, x in alu_in.items() if k in used})
takeF = [single({IP[opn[d]]: SF[d][opn[d]]}) for d in range(DEPTH)]
takeB = [single({IP[cls[d]]: SB[d][cls[d]]}) for d in range(DEPTH)]
alu_in["zero"], alu_in["nonzero"] = [CUR[0]], CUR[1:]
alu_in["inhAll"] = list(INH.values())
consume = single({INH[x]: IND[x] for x in vis})
alu = lookup(CHAIN, [
    alu_table(rules),
    alu_table([((), ("cur",), a, [(0, l)]) for a, l in onCur]),
    alu_table([(("zero",), (opn[d],), (), [(0, takeF[d])]) for d in range(DEPTH)] +
              [(("nonzero",), (cls[d],), (), [(0, takeB[d])]) for d in range(DEPTH)] +
              [((comma,), ("inhAll",), (), [(0, consume)])]),
], ["OUT", *CUR, *(IP[i] for i in ops), *INH.values()])

# ------------------------------------------------- cycle 2/4, 3/4: bracket jumps
# A taken jump ripples across every deeper bracket until one of the same depth.
seekset = brk + [x for S in (SF, SB) for m in S for x in m.values()]
fg = {b: [b] for b in brk}
fg.update({f"sf{d}": list(SF[d].values()) for d in range(DEPTH)})
rippleF = [single(SF[d]) for d in range(DEPTH)]
land = [single({cls[d]: IP[cls[d]]}) for d in range(DEPTH)]
seekF = lookup(CHAIN, [classes(
    [((f"sf{d}",), (b,), (), [(0, land[d] if b == cls[d] else rippleF[d])])
     for d in range(DEPTH) for b in brk if b == cls[d] or int(b[-1]) > d], fg)], seekset)
seekB = lookup(REVERSE, [reverse(
    {**{b: SB[d][b] for b in brk if int(b[-1]) > d}, opn[d]: IP[opn[d]]}, SB[d].values())
    for d in range(DEPTH)], seekset)

# -------------------------------------------------------------- cycle 4/4: step
# Move the tape pointer, clean up after jumps, advance to the next instruction.
sigs = {x: b for S in (SF, SB) for m in S for b, x in m.items()}
running = [IP[i] for i in instrs if i != bang]
nexts = [i for i in instrs if i != "GO"]
sg = {"c": C, "ip": running, "next": nexts, "sig": list(sigs), "ind": list(IND.values()), "in": inAll}
for k in R: sg[f"R{k}"], sg[f"L{k}"] = R[k], L[k]
leave = single({x[n]: C[n] for x in [*R.values(), *L.values()] for n in range(256)})
enter = single({C[n]: CUR[n] for n in range(256)})
grow = {m: multi({x[n]: [C[n]] + [C[0]] * (m - 1) + [CUR[0]] for x in [C, *R.values()] for n in range(256)})
        for m in range(1, MOVE + 1)}
rules = []
for k in range(MOVE, 0, -1):
    rules.append(((), ("c",) * k + (f"L{k}",), (), [(0, enter), (k, leave)]))
    rules.append(((), (f"R{k}",) + ("c",) * k, (), [(0, leave), (k, enter)]))
    for j in range(k - 1, 0, -1):   # ran off the right end: the tape grows
        rules.append(((), (f"R{k}",) + ("c",) * j, (), [(0, leave), (j, grow[k - j])]))
    rules.append(((), (f"R{k}",), (), [(0, grow[k])]))
crash = single({x: "crash" for k in L for x in L[k]})
rules += [((), (f"L{k}",), (), [(0, crash)]) for k in L]
unip = single({IP[i]: i for i in instrs})
toip = single({**{i: IP[i] for i in nexts}, **{x: IP[b] for x, b in sigs.items()}})
rules += [((), ("ip", n), (), [(0, unip), (1, toip)]) for n in ("next", "sig")]
rules.append(((), ("sig",), (), [(0, single(sigs))]))
used = single({IND[x]: USED[x] for x in vis})
rules.append(((), ("ind", "in"), (), [(0, used), (1, single({IN[x]: INH[x] for x in vis}))]))
rules.append(((), ("ind",), (), [(0, used)]))
step = lookup(CHAIN, [classes(rules, sg)], [x for gs in sg.values() for x in gs])

for _ in range(args.cycles):
    for l in (alu, seekF, seekB, step): run(l)

# -------------------------------------------------------------------- epilogue
run(lookup(CHAIN, [ctx([["OUT"]], [(0, single({"OUT": msg[k]}))], ahead=[a])
                   for k, a in (("bad", badAll), ("tape", ["crash"]), ("time", running))],
           ["OUT", "crash", *badAll, *running]))
restore = {**visual, **{IP[i]: visual[i] for i in instrs if i in visual}, **{x: visual[b] for x, b in sigs.items()}}
for D in (P, IN, INH, IND, USED): restore.update({x: g for g, x in D.items()})
restore.update({x: v[ch] for D in (skip, bad) for ch, x in D.items()})
run(single(restore))

# ------------------------------------------------------------------------ GDEF
gdef = newTable("GDEF"); t = gdef.table = ot.GDEF()
t.Version = 0x00010002
t.GlyphClassDef = ot.GlyphClassDef()
t.GlyphClassDef.classDefs = {**{g: 1 for g in vis}, **{g: 3 for g in marks}}
t.AttachList = t.LigCaretList = t.MarkAttachClassDef = None
t.MarkGlyphSetsDef = ot.MarkGlyphSetsDef()
t.MarkGlyphSetsDef.MarkSetTableFormat = 1
t.MarkGlyphSetsDef.Coverage = [cov(s) for s in filters]
t.MarkGlyphSetsDef.MarkSetCount = len(filters)
font["GDEF"] = gdef

# ------------------------------------------------- GSUB, assembled byte by byte
class Ignore:                           # fontTools wants to report the type to a parent table
    def setValue(self, value): pass
def blob(st):
    w = OTTableWriter(tableTag="GSUB"); w["LookupType"] = Ignore()
    st.compile(w, font); return w.getAllData()
listing = list(range(len(lookups)))     # helpers keep their indices ...
first = len(listing)
listing += program                      # ... and the program follows, with repeats
u16 = lambda *x: struct.pack(f">{len(x)}H", *x)

head = 2 + 2 * len(listing)             # LookupList: count + offsets
pos, where = head, []
for t_, f_, subs in lookups:
    where.append(pos)
    pos += 6 + 2 * len(subs) + (2 if f_ is not None else 0) + 8 * len(subs)
assert max(where) < 65536, "too many cycles for 16-bit lookup offsets"
tables, data, seen = b"", b"", {}
for (t_, f_, subs), at_ in zip(lookups, where):
    hdr = 6 + 2 * len(subs) + (2 if f_ is not None else 0)
    rec = u16(7, 0x10 if f_ is not None else 0, len(subs), *(hdr + 8 * i for i in range(len(subs))))
    if f_ is not None: rec += u16(f_)
    for i, st in enumerate(subs):
        b = blob(st)
        if b not in seen: seen[b] = pos + len(data); data += b + b"\0" * (len(b) % 2)
        rec += struct.pack(">HHL", 1, t_, seen[b] - (at_ + hdr + 8 * i))
    tables += rec
lookup_list = u16(len(listing), *(where[i] for i in listing)) + tables + data
langsys = u16(4, 0) + u16(0, 0xFFFF, 1, 0)      # default LangSys, one feature
scripts = u16(2) + b"DFLT" + u16(14) + b"latn" + u16(14 + len(langsys)) + langsys * 2
features = u16(1) + b"calt" + u16(8) + u16(0, len(program), *range(first, len(listing)))
o1 = 10; o2 = o1 + len(scripts); o3 = o2 + len(features)
assert o3 < 65536, "too many cycles for the 16-bit GSUB header"
body = u16(1, 0, o1, o2, o3) + scripts + features + lookup_list
# HarfBuzz caps its validation effort at a multiple of the table size, counting
# shared data every time it is reached. Zero padding buys enough budget.
body += b"\0" * max(0, args.cycles * 180 - len(body))
from fontTools.ttLib.tables.DefaultTable import DefaultTable
gsub = DefaultTable("GSUB"); gsub.data = body
font["GSUB"] = gsub
font.save(args.out)
print(f"{args.out}: {len(order)} glyphs, {len(lookups)} distinct lookups, {len(program)} executed, "
      f"{args.cycles} cycles, GSUB {len(body)//1024} KB")
