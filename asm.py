#!/usr/bin/env python3
"""Assembler for CPUFont. Also the one place that defines its instruction set.

usage: asm.py program.asm [--input TEXT] [--rtf out.rtf | --browser | --list]

A program is a line of 12-bit words, each stored as one character: word 0x892 is U+E892.

    data          0 ddd vvvvvvvv      LDI rd, value
    instruction   1 oooo ddd mrrr     rd, then a register (m=0) or a constant from 0 to 7 (m=1)
    jump          1 11cc aaaaaaa      an address from 0 to 127

The text is  program ! data input  where the data words fill the RAM from address 0. The input is plain
text, or words from 0x800 up, which stand for the byte in their low 8 bits.
"""
import argparse, re, sys

BASE = 0xE000                       # character of word 0
WORDS, RAM, MEMORY = 128, 128, 256  # longest program, bytes of RAM, and the screen after them: 32 rows of 4 bytes
OPS = ["MOV", "ADD", "SUB", "CMP", "AND", "OR", "XOR", "SHR", "LD", "ST", "IN", "SYS", "JMP", "JZ", "JNZ", "JC"]
SYS = {"OUT": 0, "OUTN": 1, "JR": 2, "HLT": 7}      # what SYS does is in its rd field
ALIAS = {"JE": "JZ", "JNE": "JNZ", "JB": "JC"}      # nicer names after a CMP

def ldi(d, v): return d << 8 | v
def ins(op, d=0, src=0): return 0x800 | OPS.index(op) << 7 | d << 4 | src
def jump(op, addr): return 0x800 | OPS.index(op) << 7 | addr

def decode(w):
    """Returns (name, rd, kind, value), where kind is "reg", "imm" or None."""
    if w < 0x800: return "LDI", w >> 8, "imm", w & 255
    op, d, kind, k = OPS[w >> 7 & 15], w >> 4 & 7, "imm" if w & 8 else "reg", w & 7
    if op[0] == "J": return op, None, "imm", w & 127
    if op == "IN": return op, d, None, 0
    if op == "SYS":
        op = next((n for n, x in SYS.items() if x == d), "???")
        return (op, None, None, 0) if op in ("HLT", "???") else (op, None, kind, k)
    return op, d, kind, k

def disassemble(w):
    """Returns the mnemonic and its operands."""
    op, d, kind, k = decode(w)
    src = {"reg": f"r{k}", "imm": str(k), None: ""}[kind]
    if op in ("LD", "ST"): src = f"[{src}]"
    return "JMP" if op == "JR" else op, ",".join(x for x in ("" if d is None else f"r{d}", src) if x)

class AsmError(Exception): pass

TOKEN = re.compile(r"""\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)'|[^\s,"']+|,)""")
def tokens(line):
    """Splits a line at spaces and commas, dropping the comment. Strings and 'c' stay whole."""
    out, i = [], 0
    line = line.rstrip()
    while i < len(line):
        if line[i:].lstrip().startswith(";"): break
        m = TOKEN.match(line, i)
        if not m: raise AsmError(f"can't read {line[i:].strip()!r}")
        t = m[1]
        if t[0] not in "\"'" and ";" in t: t = t[:t.index(";")]; line = line[:m.start(1) + len(t)]
        out.append(t); i = m.start(1) + len(t)
    return out
ESC = {"n": "\n", "0": "\0", "t": "\t"}
def unquote(t): return re.sub(r"\\(.)", lambda m: ESC.get(m[1], m[1]), t[1:-1])
def register(t): return int(t[1]) if re.fullmatch(r"[rR][0-7]", t) else None

def assemble(source):
    """Returns (program words, data bytes, labels)."""
    code, data, names, section = [], [], {}, "code"         # code: (line number, op, arguments)
    def define(name, v):
        if name in names: raise AsmError(f"{name!r} is defined twice")
        if register(name) is not None or not re.fullmatch(r"[A-Za-z_.]\w*", name): raise AsmError(f"{name!r} can't be a name")
        names[name] = v
    def value(t, top=255):
        """A number, a character, a name, or name+number."""
        if t[0] == "'": v = ord(unquote(t))
        elif t in names: v = names[t]
        elif re.fullmatch(r"-?(\d+|0[xX][0-9a-fA-F]+|0[bB][01]+)", t): v = int(t, 0) if not t.lstrip("-").isdigit() else int(t)
        elif m := re.fullmatch(r"(.+)([+-])(\w+)", t): v = value(m[1]) + (1 if m[2] == "+" else -1) * value(m[3])
        else: raise AsmError(f"unknown name {t!r}")
        if not -128 <= v <= 255: raise AsmError(f"{t} is {v}, which doesn't fit in a byte")
        v &= 255
        if v > top: raise AsmError(f"{t} is {v}, but the most allowed here is {top}")
        return v
    def at(n, f, *a):
        try: return f(*a)
        except AsmError as e: raise AsmError(f"line {n}: {e}") from None

    def first(line):                                        # labels, sizes and data layout
        nonlocal section
        t = tokens(line)
        while t and t[0].endswith(":") and t[0][0] not in "\"'":
            define(t.pop(0)[:-1], len(code) if section == "code" else len(data))
        if not t: return
        if len(t) == 3 and t[1] == "=": return define(t[0], value(t[2]))
        op, args, need = t[0].upper(), [], False
        for x in t[1:]:
            if (x == ",") != need: raise AsmError("arguments must be separated by commas")
            if x != ",": args.append(x)
            need = not need
        if t[1:] and not need: raise AsmError("there is a comma without an argument after it")
        if op in (".DATA", ".CODE"): section = op[1:].lower(); return
        if op in (".STRING", ".BYTE", ".SPACE"):
            if section != "data": raise AsmError(f"{t[0]} belongs after .data")
            if not args: raise AsmError(f"{t[0]} needs a value")
            if op == ".SPACE": data.extend([(n, "0")] * value(args[0]))
            elif op == ".BYTE": data.extend((n, a) for a in args)
            else:
                for a in args:
                    if a[0] != '"': raise AsmError(".string needs text in double quotes")
                    data.extend((n, str(ord(c))) for c in unquote(a) + "\0")
            return
        if section == "data": raise AsmError(f"{t[0]} is not data (use .code to go back to instructions)")
        op = ALIAS.get(op, op)
        if op == "CALL":                                    # r7 holds the return address
            if len(args) != 1: raise AsmError("CALL takes 1 argument")
            code.append((n, "LDI", ["r7", str(len(code) + 2)])); code.append((n, "JMP", args))
        elif op == "RET":
            if args: raise AsmError("RET takes no arguments")
            code.append((n, "JMP", ["r7"]))
        else: code.append((n, op, args))
    for n, line in enumerate(source.splitlines(), 1): at(n, first, line)

    def small(t, hint):
        r = register(t)
        if r is not None: return r
        v = value(t)
        if v > 7: raise AsmError(f"{t} is too big: constants here go up to 7, so {hint}")
        return 8 | v
    def second(op, a):
        kinds = {0: ["HLT"], 1: ["IN", "OUT", "OUTN", "JMP", "JZ", "JNZ", "JC"], 2: ["LDI", *OPS[:10]]}
        want = next((k for k, x in kinds.items() if op in x), None)
        if want is None: raise AsmError(f"unknown instruction {op}")
        if len(a) != want: raise AsmError(f"{op} takes {want} argument{'s' * (want != 1)}")
        if op == "HLT": return ins("SYS", SYS[op])
        if op in ("OUT", "OUTN"): return ins("SYS", SYS[op], small(a[0], "load it into a register first"))
        if op[0] == "J":
            r = register(a[0])
            if r is None: return jump(op, value(a[0], WORDS - 1))
            if op != "JMP": raise AsmError(f"only JMP can go to an address in a register")
            return ins("SYS", SYS["JR"], r)
        d = register(a[0])
        if d is None: raise AsmError(f"{a[0]!r} is not a register (r0 to r7)")
        if op == "IN": return ins("IN", d)
        if op == "LDI" or op == "MOV" and register(a[1]) is None: return ldi(d, value(a[1]))
        if op in ("LD", "ST"):
            if not re.fullmatch(r"\[.+\]", a[1]): raise AsmError(f"write the address as [{a[1].strip('[]')}]")
            return ins(op, d, small(a[1][1:-1], "load the address into a register first"))
        return ins(op, d, small(a[1], "load it into a register first"))
    words = [at(n, second, op, a) for n, op, a in code]
    data = [at(n, value, x) for n, x in data]
    if len(words) > WORDS: raise AsmError(f"the program has {len(words)} words, but only {WORDS} fit")
    if len(data) > RAM: raise AsmError(f"there are {len(data)} bytes of data, but only {RAM} fit")
    return words, data, names

def to_text(words, data=(), input="", browser=False):
    """Browsers split text where the script changes, so there the input is made of words too. They also limit
    the work a font does to a multiple of the text's length, so zeros, which are invisible, make it longer."""
    if browser: input = "".join(chr(BASE + 0x800 + (ord(c) if ord(c) < 256 else 63)) for c in input + "\0" * (200 + 4 * len(words)))
    return "".join(chr(BASE + w) for w in words) + "!" + "".join(chr(BASE + b) for b in data) + input

def to_rtf(text, size=24):
    body = "".join(f"\\uc0\\u{ord(c)} " if ord(c) > 126 else "\\" + c if c in "\\{}" else c for c in text)
    return ("{\\rtf1\\ansi\\ansicpg1252\\cocoartf2907\n\\cocoatextscaling0\\cocoaplatform0"
            "{\\fonttbl\\f0\\fnil\\fcharset0 CPUFont-Regular;}\n{\\colortbl;\\red255\\green255\\blue255;}\n"
            "\\paperw24000\\paperh15840\\margl1000\\margr1000\\vieww22000\\viewh4000\\viewkind0\n"
            f"\\pard\\partightenfactor0\n\n\\f0\\fs{size} \\cf0 {body}}}\n")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Assembles a program for CPUFont and prints the text to paste.")
    ap.add_argument("source")
    ap.add_argument("--input", default="", help="text for the program to read with IN")
    ap.add_argument("--rtf", metavar="FILE", help="write a TextEdit document instead")
    ap.add_argument("--size", type=int, default=12, help="font size of the document")
    ap.add_argument("--browser", action="store_true", help="print text that also works in Chrome and Firefox")
    ap.add_argument("--list", action="store_true", help="print the words and what they mean")
    args = ap.parse_args()
    try: words, data, names = assemble(open(args.source).read())
    except (AsmError, OSError) as e: sys.exit(f"{args.source}: {e}")
    if args.input[:1] and ord(args.input[0]) >= BASE: sys.exit("the input can't start with a machine word")
    text = to_text(words, data, args.input, args.browser)
    if args.list:
        for i, w in enumerate(words): print(f"{i:3}  U+{BASE + w:X}  {w:012b}  {' '.join(disassemble(w))}")
        for i, b in enumerate(data): print(f"[{i:3}] U+{BASE + b:X}  {b:3}  {chr(b) if 32 <= b < 127 else ''}")
    elif args.rtf:
        with open(args.rtf, "w") as f: f.write(to_rtf(text, args.size * 2))
        print(f"{args.rtf}: {len(words)} words, {len(data)} bytes of data")
    else: print(text)
