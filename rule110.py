#!/usr/bin/env python3
"""Generates Rule110: a font that draws a cellular automaton under a line of 0s and 1s.

Each generation is one contextual lookup. Lookups edit the text left to right, so by the
time a cell is processed its left neighbour has already changed. Cells therefore carry
two bits, (old, new): a cell reads `old` from the left and `new` from the right. Two
alphabets, a and b, alternate to tell processed cells from unprocessed ones.

A live cell also inserts px.N, a zero-width square drawn N rows below the line.
"""
import argparse
from fontTools.ttLib import TTFont
from fontTools.fontBuilder import FontBuilder
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

ap = argparse.ArgumentParser()
ap.add_argument("--rule", type=int, default=110, help="elementary automaton number, 0-255")
ap.add_argument("--rows", type=int, default=64, help="generations to draw")
args = ap.parse_args()
assert 0 <= args.rule < 256 and 1 <= args.rows <= 80
name = f"Rule{args.rule}"

base = TTFont("base/FragmentMono-Regular.ttf")
cmap, shapes = base.getBestCmap(), base.getGlyphSet()
CELL, GAP, TOP = 370, 30, -160      # cell size, gap between squares, top of the first row

chars = {c: cmap[c] for c in range(32, 127)}
zero, one = chars[ord("0")], chars[ord("1")]
cell = {(s, old, new): f"{s}.{old}{new}" for s in "ab" for old in (0, 1) for new in (0, 1)}
typed = {zero: "typed.0", one: "typed.1"}
px = [f"px.{n}" for n in range(1, args.rows + 1)]
marks = [*typed.values(), *px]
order = [".notdef", *chars.values(), *cell.values(), *marks]

def letter(g, scale=1, dx=0):
    pen, flat = TTGlyphPen(None), DecomposingRecordingPen(shapes)
    shapes[g].draw(flat); flat.replay(TransformPen(pen, (scale, 0, 0, scale, dx, 0)))
    return pen.glyph()
def square(n):
    top, side = TOP - (n - 1) * CELL, CELL - GAP
    pen = TTGlyphPen(None)
    pen.moveTo((0, top)); pen.lineTo((side, top)); pen.lineTo((side, top - side)); pen.lineTo((0, top - side))
    pen.closePath()
    return pen.glyph()
digit = lambda g: letter(g, .6, (CELL - GAP - .6 * shapes[g].width) / 2)
glyphs = {g: letter(g) for g in [".notdef", *chars.values()]}
glyphs.update({zero: digit(zero), one: digit(one), "typed.0": digit(zero), "typed.1": digit(one)})
glyphs.update({g: TTGlyphPen(None).glyph() for g in cell.values()})
glyphs.update({g: square(n) for n, g in enumerate(px, 1)})
adv = {g: 0 if g in marks else CELL if g in (zero, one, *cell.values()) else shapes[g].width for g in order}

fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(order)
fb.setupCharacterMap(chars)
fb.setupGlyf(glyphs)
glyf = fb.font["glyf"]
fb.setupHorizontalMetrics({g: (adv[g], getattr(glyf[g], "xMin", 0) or 0) for g in order})
asc, desc = 800, TOP - args.rows * CELL - 200       # one tall line, so nothing gets clipped
fb.setupHorizontalHeader(ascent=asc, descent=desc)
fb.setupNameTable({
    "copyright": "Copyright 2022 The Fragment-Mono Project Authors (https://github.com/weiweihuanghuang/fragment-mono). Cellular automaton added.",
    "familyName": name, "styleName": "Regular", "uniqueFontIdentifier": f"{name}-Regular",
    "fullName": name, "psName": f"{name}-Regular", "version": "Version 1.000",
    "licenseDescription": "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
    "licenseInfoURL": "https://scripts.sil.org/OFL"})
fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, usWinAscent=asc, usWinDescent=-desc)
fb.setupPost()

helpers, steps = [], []
for n, square_ in enumerate(px, 1):
    src, dst = "ab" if n % 2 else "ba"
    # What each neighbour looks like when it is alive. A missing neighbour counts as dead.
    left = f"[{cell[dst, 1, 0]} {cell[dst, 1, 1]}]"
    right = f"[{cell[src, 0, 1]} {cell[src, 1, 1]}]"
    rules = []
    for me in (0, 1):
        for alive in (0, 1):
            subs = "".join(f" sub {cell[src, o, me]} by {square_ + ' ' if alive else ''}{cell[dst, me, alive]};" for o in (0, 1))
            helpers.append(f"lookup set{n}_{me}{alive} {{{subs} }} set{n}_{me}{alive};")
        now = f"[{cell[src, 0, me]} {cell[src, 1, me]}]'"
        for l, r in ((1, 1), (1, 0), (0, 1), (0, 0)):   # most specific first
            alive = args.rule >> (l << 2 | me << 1 | r) & 1
            rules.append(f"  sub {left if l else ''} {now} lookup set{n}_{me}{alive} {right if r else ''};")
    steps.append(f"lookup gen{n} {{\n  lookupflag IgnoreMarks;\n" + "\n".join(rules) + f"\n}} gen{n};")
addOpenTypeFeaturesFromString(fb.font, "\n".join([
    "languagesystem DFLT dflt; languagesystem latn dflt;",
    f"table GDEF {{ GlyphClassDef [{' '.join([*chars.values(), *cell.values()])}], , [{' '.join(marks)}], ; }} GDEF;",
    *helpers, "feature calt {",
    f"lookup load {{ sub {zero} by typed.0 {cell['a', 0, 0]}; sub {one} by typed.1 {cell['a', 0, 1]}; }} load;",
    *steps, "} calt;"]))
fb.save(f"{name}.ttf")
print(f"{name}.ttf: {len(order)} glyphs, {args.rows} generations, {len(steps) + 1} lookups executed")
