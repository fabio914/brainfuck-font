#!/usr/bin/env python3
"""Compares CPUFont, shaped by CoreText and HarfBuzz, with the emulator in emu.py.
usage: test_cpu.py font.ttf cycles path/to/ctshape [random program count] [--only ENGINE]
ENGINE is coretext, harfbuzz or browser: the HarfBuzz in the uharfbuzz package, which is as strict as
current browsers. Without --only, the first two run. Run them as separate commands to save time."""
import glob, os, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import emu
from asm import MEMORY, OPS, SYS, AsmError, assemble, ins, jump, ldi, to_text
only = ["coretext", "harfbuzz"]
if "--only" in sys.argv:
    i = sys.argv.index("--only"); only = [sys.argv[i + 1]]; del sys.argv[i:i + 2]
font, cycles, ct = sys.argv[1], int(sys.argv[2]), sys.argv[3]
count = int(sys.argv[4]) if len(sys.argv) > 4 else 300
here = os.path.dirname(os.path.abspath(__file__))

cases = []                                              # (name, words, data, input)
def case(name, source, input=""):
    words, data, _ = assemble(source); cases.append((name, words, data, input))
for f in sorted(glob.glob(os.path.join(here, "..", "programs", "*.asm"))):
    case(os.path.basename(f), open(f).read(), "stressed" if "reverse" in f else "")
# Every operation on every pair of digits, with and without carries between them.
for op in ("ADD", "SUB", "CMP", "AND", "OR", "XOR"):
    for lo in range(0, 256, 51):
        case(f"{op} from {lo}", f"""
                MOV r1, {lo}
        next:   MOV r2, r3
                {op} r2, r1
                OUTN r2
                JC c
        back:   JNZ nz
                MOV r5, 'z'
                OUT r5
        nz:     ADD r1, 7
                ADD r3, r1
                ADD r4, 1
                CMP r4, 40
                JNZ next
                HLT
        c:      MOV r5, 'c'
                OUT r5
                JMP back""".replace("CMP r4, 40", "MOV r6, 40\nCMP r4, r6"))
case("all bytes shifted", "x: SHR r1, r0\nOUTN r1\nJC c\nb: OUT r0\nADD r0, 3\nJNZ x\nHLT\nc: MOV r2, 'c'\nOUT r2\nCMP r0, 0\nJMP b2\nb2: MOV r7, b\nJMP r7")
case("fill memory", "x: ST r0, [r0]\nADD r0, 1\nMOV r1, 128\nCMP r0, r1\nJNZ x\ny: SUB r0, 1\nLD r2, [r0]\nOUTN r2\nJNZ y\nHLT")
case("fill and read the screen", "MOV r0, 128\nx: ST r0, [r0]\nLD r1, [r0]\nADD r2, r1\nADD r0, 1\nJNZ x\nMOV r0, 255\nLD r1, [r0]\nOUTN r1\nOUTN r2\nHLT")
case("write the same pixel twice", "MOV r0, 200\nMOV r1, 90\nST r1, [r0]\nST r0, [r0]\nLD r2, [r0]\nHLT")
cases.append(("stops right after a write", [ldi(0, 255), ldi(1, 129), ins("ST", 0, 1)], [], ""))
cases.append(("runs out of time while writing", [ldi(1, 129), ins("ADD", 0, 9), ins("ST", 0, 1), jump("JMP", 1)], [], ""))
case("last byte", "MOV r1, 127\nLD r0, [r1]\nOUT r0\nMOV r2, '!'\nST r2, [r1]\nLD r3, [r1]\nOUT r3\nHLT\n.data\n.space 127\n.byte 'x'")
case("endless", "x: JMP x"); case("no HLT", "MOV r0, 1"); case("jump too far", "JMP 9"); case("jump far", "MOV r0, 200\nJMP r0")
case("echo", "x: IN r0\nJZ e\nOUT r0\nJMP x\ne: HLT", "".join(map(chr, range(33, 127))) + " !")
case("input starts with !", "IN r0\nOUT r0\nHLT", "!ab"); case("only HLT", "HLT")
cases.append(("bad instruction", [ldi(1, 5), ins("SYS", 4)], [], ""))
cases.append(("128 words", [ins("ADD", 1, 9)] * 127 + [ins("SYS", SYS["HLT"])], [], ""))
cases.append(("jump over 126 words", [jump("JMP", 127)] + [ins("SYS", 4)] * 126 + [ins("SYS", 7)], [], ""))
cases.append(("129 words", [ins("ADD", 1, 9)] * 128 + [ins("SYS", 7)], [], ""))

game = assemble(open(os.path.join(here, "..", "programs", "tictactoe.asm")).read())[:2]
for moves in ("", "1", "19", "192", "5", "55", "58274", "159", "24", "123456789"):
    cases.append((f"tic-tac-toe {moves}", *game, "\1" + "".join(chr(int(m)) for m in moves)))

rnd = random.Random(110)
def word(n):
    r = rnd.random()
    if r < .22: return ldi(rnd.randrange(8), rnd.choice([rnd.randrange(256), rnd.randrange(128), rnd.randrange(128, 256), rnd.randrange(n)]))
    if r < .40: return jump(rnd.choice(["JMP", "JZ", "JNZ", "JNZ", "JC", "JC"]), min(127, rnd.randrange(n + (r > .39))))
    if r < .55: return ins("SYS", rnd.choice([0, 1, 1]), rnd.randrange(16))
    if r < .56: return ins("SYS", rnd.choice([2, 3, 7]), rnd.randrange(16))
    return ins(rnd.choice(OPS[:11]), rnd.randrange(8), rnd.choice([rnd.randrange(8), rnd.randrange(16)]))
for i in range(count):
    n = rnd.choice([3, 8, 20, 40, 90])
    cases.append((f"random {i}", [word(n) for _ in range(n)] + [ins("SYS", 7)], [rnd.randrange(256) for _ in range(rnd.choice([0, 5, 60]))],
                  "".join(chr(rnd.randrange(32, 127)) for _ in range(rnd.choice([0, 0, 12])))))

def expected(words, data, input):
    out, status, r, f, _, memory = emu.run(words, data, input, cycles)
    if status == "long": return [], status, None, None, None
    return [f"o.{b}" if 32 <= b < 127 or b == 10 else "o.other" for b in out], status, r, f, memory
def parse(line):
    names = line.strip().strip("[]").split("|")
    out = [g for g in names if g.startswith("o.")]
    status = next((g[4:] for g in names if g.startswith("msg.")), "ok")
    if status == "long": return [], status, None, None, None
    digits = {g[:3]: int(g[4:], 16) for g in names if g[:1] == "r" and g[2:4] in ("h.", "l.")}
    flags = [(int(g[2]), int(g[3])) for g in names if g.startswith("F.")]
    if len(digits) != 16 or len(flags) != 1: return "broken", names[:5], len(names), None, None
    ram = dict((g.split(".") for g in names if g[:1] == "m" and g[1:2].isdigit()))
    memory = [int(ram.get(f"m{k}h", "0") + ram.get(f"m{k}l", "0"), 16) for k in range(MEMORY)]
    return out, status, [digits[f"r{r}h"] * 16 + digits[f"r{r}l"] for r in range(8)], flags[0], memory

for bad, why in (("ADD r1, 8", "too big"), ("x: JMP y", "unknown name"), ("FOO r1", "unknown instruction"), ("ADD r1", "takes 2"),
                 ("a: HLT\na: HLT", "defined twice"), ("MOV r1, 256", "fit in a byte"), ("LD r1, r2", "[r2]"), ("ADD 1, r1", "not a register"),
                 ("HLT\n" * 129, "only 128 fit"), ("ADD r1 r2", "separated by commas"), ("ADD r1, r2,", "comma without")):
    try: assemble(bad)
    except AsmError as e: assert why in str(e), (bad, str(e))
    else: raise AssertionError(f"{bad!r} should not assemble")
w, d, _ = assemble("CALL f ; not ';'\nHLT\nf: MOV r1, ';'\nRET\n.data\ns: .string \"a;b, \\\"c\\\"\\n\"\n.byte s+1, -1, 0x10")
assert w == [ldi(7, 2), jump("JMP", 3), 0xDF0, ldi(1, 59), ins("SYS", 2, 7)] and bytes(d) == b'a;b, "c"\n\0\x01\xff\x10', (w, d)

NEW_HB = """import sys, uharfbuzz as hb
font = hb.Font(hb.Face(hb.Blob.from_file_path(sys.argv[1])))
for line in sys.stdin:
    b = hb.Buffer(); b.add_str(line.rstrip(chr(10))); b.guess_segment_properties()
    try: hb.shape(font, b)
    except Exception: print("gave up"); continue
    print("|".join(font.glyph_to_string(i.codepoint) for i in b.glyph_infos))"""
engines = {"coretext": [ct, font],
           "harfbuzz": ["hb-shape", "--no-positions", "--no-clusters", "--font-file", font, "--text-file", "-"],
           "browser": [sys.executable, "-c", NEW_HB, font]}
def text(case, name):
    """Browser text everywhere it is needed, and plain text where possible. Old HarfBuzz allows a quarter of the
    work that current ones do, so long programs get more padding there. The input ends in zeros either way."""
    if name == "browser": return to_text(*case[1:], browser=True)
    used = emu.run(*case[1:], cycles)[4] if name == "harfbuzz" else 0
    if name == "coretext" and (len(case[1]) == 1 or "\1" in case[3]):      # too short to grow, or input that isn't text
        return to_text(*case[1:], browser=True)
    return to_text(*case[1:]) if used <= 100 and "\1" not in case[3] else to_text(*case[1:], browser=True) + chr(0xE800) * min(4000, used * 2)
K = 3
def shape(job):
    cmd, texts, k = job
    r = subprocess.run(cmd, input="\n".join(texts[k::K]) + "\n", text=True, capture_output=True, check=True)
    lines = r.stdout.splitlines(); assert len(lines) == len(texts[k::K]), (len(lines), len(texts[k::K]))
    return lines
fails = 0
show = lambda r: (r[1], r[2], r[3], r[4] and bytes(r[4]).hex(), len(r[0]), "outputs ending in", r[0][-5:])
with ThreadPoolExecutor(K) as pool:
    for name in only:
        texts, want = [text(c, name) for c in cases], [expected(*c[1:]) for c in cases]
        got = [None] * len(texts)
        for k, lines in enumerate(pool.map(shape, [(engines[name], texts, k) for k in range(K)])): got[k::K] = lines
        wrong = [i for i, l in enumerate(got) if l == "gave up" or parse(l) != want[i]]
        fails += len(wrong)
        print(f"{name}: {len(texts) - len(wrong)}/{len(texts)} match")
        for i in wrong[:5]:
            print("  FAIL", cases[i][0], [f"{w:03X}" for w in cases[i][1]][:12], "\n    want", show(want[i]),
                  "\n    got ", got[i] if got[i] == "gave up" else show(parse(got[i])))
        kinds = [w[1] for w in want]
        print("  expected results:", {k: kinds.count(k) for k in sorted(set(kinds))})
sys.exit(bool(fails))
