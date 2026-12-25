#!/usr/bin/env python3
"""Checks that web/asm.js gives the same results as asm.py, for correct and broken programs. Needs Node.js.
usage: test_asm_js.py [random program count]"""
import base64, glob, json, os, random, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, ".."))
from asm import AsmError, assemble, to_text

rnd = random.Random(12)
NAMES = ["a", "loop", "_x", ".l", "end", "msg", "N"]
NUMBERS = ["0", "1", "7", "8", "007", "127", "128", "255", "256", "-1", "-128", "-129", "0x10", "0XfF", "0b101", "-0x10", "'a'", "';'", "'\\n'", "'\\''", "' '", "'é'", "'€'"]
OPS = "MOV ADD SUB CMP AND OR XOR SHR LD ST LDI IN OUT OUTN JMP JZ JNZ JC JE JNE JB CALL RET HLT mov Jmp FOO SYS JR toString".split()
STRINGS = ['"hi"', '"a;b, c"', '"\\"q\\"\\n\\0\\\\"', '""', '"é€"', '"🙂"', '"open', "'ab'"]
def operand():
    r = rnd.random()
    if r < .45: return rnd.choice("rR") + str(rnd.randrange(8 if rnd.random() < .97 else 10))
    if r < .7: return rnd.choice(NUMBERS[:4] if rnd.random() < .6 else NUMBERS)
    if r < .85: return rnd.choice(NAMES)
    if r < .9: return rnd.choice(NAMES) + rnd.choice("+-") + rnd.choice(["1", "N", "0x2", "a+1"])
    return "[" + operand() + "]"
def statement():
    r = rnd.random()
    if r < .1: return rnd.choice([".data", ".code", ".DATA"])
    if r < .2: return rnd.choice([".string ", ".byte ", ".space "]) + ", ".join(rnd.choice([rnd.choice(STRINGS), operand(), rnd.choice(NUMBERS)]) for _ in range(rnd.randrange(3)))
    if r < .25: return rnd.choice(NAMES) + " = " + operand()
    op = rnd.choice(OPS[:-5] if rnd.random() < .97 else OPS)
    n = {"IN": 1, "OUT": 1, "OUTN": 1, "HLT": 0, "RET": 0, "CALL": 1}.get(op, 1 if op[0] in "Jj" else 2)
    if rnd.random() < .04: n = rnd.randrange(4)
    args = [operand() for _ in range(n)]
    if op in ("LD", "ST") and n == 2 and rnd.random() < .9: args[1] = "[" + args[1].strip("[]") + "]"
    if n and rnd.random() < .9: args[0] = f"r{rnd.randrange(8)}" if n == 2 else args[0]
    return op + " " + rnd.choice([", ", ",", " , ", ", ", ", ", ", ", " "] if rnd.random() < .3 else [", "]).join(args)
def program():
    lines, names = [], rnd.sample(NAMES, len(NAMES))
    for _ in range(rnd.choice([1, 2, 4, 8])):
        label = names.pop() + ": " if names and rnd.random() < .4 else ""
        lines.append(rnd.choice(["", "  ", "\t"]) + label + statement() + rnd.choice(["", "", "", " ; note, 'x", ";", " ,"] if rnd.random() < .4 else [""]))
    return "\n".join(lines)
sources = [open(f).read() for f in sorted(glob.glob(os.path.join(here, "..", "programs", "*.asm")))]
sources += ["", "HLT\r\nHLT\n\n", "HLT\n" * 129, ".data\n.space 129", ".data\n.space 128", "JMP 128", "x: x: HLT", "r1: HLT", "1a: HLT"]
sources += [program() for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 20000)]

def python(source):
    try: words, data, _ = assemble(source)
    except AsmError as e: return str(e)
    return [to_text(words, data, "in €!"), to_text(words, data, "in €!", browser=True)]
script = """import { assemble, toText } from %s; import { readFileSync } from "fs";
const run = s => { try { const p = assemble(s); return [toText(p, "in €!"), toText(p, "in €!", true)]; } catch (e) { return e.message; } };
console.log(JSON.stringify(JSON.parse(readFileSync(0, "utf8")).map(run)));""" % json.dumps(
    "data:text/javascript;base64," + base64.b64encode(open(os.path.join(here, "..", "web", "asm.js"), "rb").read()).decode())
r = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(sources), text=True, capture_output=True)
if r.returncode: sys.exit(r.stderr)
plain = lambda x: x.replace('"', "'").replace("\\", "") if isinstance(x, str) else x      # Python quotes names in its own way
want, got = [python(s) for s in sources], json.loads(r.stdout)
wrong = [i for i in range(len(sources)) if plain(want[i]) != plain(got[i])]
print(f"{len(sources) - len(wrong)}/{len(sources)} match, {sum(isinstance(w, list) for w in want)} of them valid programs")
for i in wrong[:6]: print("  FAIL", repr(sources[i][:300]), "\n    asm.py", ascii(want[i])[:200], "\n    asm.js", ascii(got[i])[:200])
sys.exit(bool(wrong))
