#!/usr/bin/env python3
"""Compares the font, shaped by CoreText and HarfBuzz, with a reference interpreter.
usage: run_tests.py font.ttf cycles path/to/ctshape [random program count]"""
import random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import bf
font, cycles, ct = sys.argv[1], int(sys.argv[2]), sys.argv[3]
count = int(sys.argv[4]) if len(sys.argv) > 4 else 200
HELLO = "++++++++[>++++[>++>+++>+++>+<<<<-]>+>+>->>+[<]<-]>>.>---.+++++++..+++.>>.<-.<.+++.------.--------.>>+.>++."
named = {
    "hello": HELLO + "!", "hello with comments": "say hi: " + HELLO.replace("[", " [ ").replace(".", " . ") + " done!",
    "fibonacci": "++++++++[>++++++>>>>>++++++<<<<<<-]++++++++++>>>>>+++++++++>+<<--------[++++++++[->>>>>+>>>>>+<<<<<<<<<<<+>]<[++++++++++++++++++++++++++++++++++++++++++++++++.[-]]<<.>>>>>>>>>>++++++++++++++++++++++++++++++++.++++++++++++++++<++++++++++<<<<<<<<<<----------[+>>>>>>+<-[>>]>[----------<++++++++++>>>>+<]>>>+<-<<<<<<<<<<]>>>>>>>>>--------]!",
    "cat": ",[.,]!hello there", "cat keeps later !": ",[.,]!a!b! c", "reverse": ">,[>,]<[.<]!stressed",
    "uppercase": ",[--------------------------------.,]!brainfuck", "add digits": ",>,<[->+<]>------------------------------------------------.!34",
    "wrap": "-[-]+++++++++++++++++++++++++++++++++[.-----------------]!", "nested skip": "[[[+]+]+[.]]++++[>++++[>++++<-]<-]>>+.!",
    "8 deep": "+[[[[[[[[-]]]]]]]]+++++++++++++++++++++++++++++++++.!", "9 deep": "+[[[[[[[[[>]]]]]]]]].!",
    "unmatched ]": "+]!", "unmatched [": "[+!", "underflow": "+<.!", "far tape": ">" * 90 + "+" * 65 + "." + "<" * 90 + "+" * 66 + ".!",
    "endless": "+[]!", "empty": "!", "adjacent loops": "++[-][-]+[>+<-]>[<+>-]<[>++++++[<++++++>-]<.[-]]!",
    "all input chars": ",[.,]!" + "".join(map(chr, range(32, 127))),
}
smart = {",——[.,]!d": ",----[.,]!d", "+++…—.!": "+++...--.!", ",–.!C": ",--.!C"}   # editor autocorrect
rnd = random.Random(914)
def gen(depth=0):
    s = ""
    for _ in range(rnd.randint(1, 7)):
        r = rnd.random()
        if r < .28 and depth < 4: s += "[" + gen(depth + 1) + rnd.choice(["-", "-", "", "<", ">-"]) + "]"
        elif r < .6: s += rnd.choice("+-") * rnd.choice([1, 1, 2, 3, 5, 17, 33])
        elif r < .8: s += rnd.choice([">", ">", "<", ">>", ">>>>>", "<<", ">>>"])
        elif r < .995: s += rnd.choice([".", ".", ",", "..", " note "])
        else: s += rnd.choice("[]")
    return s
texts = [(k, t, t) for k, t in named.items()] + [("smart: " + k, k, x) for k, x in smart.items()]
texts += [(f"random {i}", t, t) for i, t in ((i, gen() + "!" + rnd.choice(["", "Hi", "x!~"])) for i in range(count))]

def expected(t):
    out, status, _ = bf.run(t, cycles)
    return [f"o.{b}" if 32 <= b < 127 or b == 10 else "o.other" for b in out] + ([] if status == "ok" else ["msg." + status])
def parse(line): return [g for g in line.strip().strip("[]").split("|") if g.startswith(("o.", "msg."))]
def coretext(ts):
    r = subprocess.run([ct, font], input="\n".join(ts) + "\n", text=True, capture_output=True, check=True)
    return [parse(l) for l in r.stdout.splitlines()]
def harfbuzz(ts):
    r = subprocess.run(["hb-shape", "--no-positions", "--no-clusters", "--font-file", font, "--text-file", "-"],
                       input="\n".join(ts) + "\n", text=True, capture_output=True, check=True)
    return [parse(l) for l in r.stdout.splitlines()]
typed, want = [t for _, t, _ in texts], [expected(x) for *_, x in texts]
N = 6
chunks = [range(i, len(typed), N) for i in range(N)]
fails = 0
with ThreadPoolExecutor(N) as pool:
    for name, engine in (("CoreText", coretext), ("HarfBuzz", harfbuzz)):
        got = [None] * len(typed)
        for idx, res in zip(chunks, pool.map(lambda c: engine([typed[i] for i in c]), chunks)):
            assert len(idx) == len(res), (name, len(idx), len(res))
            for i, r in zip(idx, res): got[i] = r
        wrong = [i for i in range(len(typed)) if got[i] != want[i]]
        fails += len(wrong)
        print(f"{name}: {len(typed) - len(wrong)}/{len(typed)} match")
        for i in wrong[:6]: print("  FAIL", texts[i][0], repr(typed[i][:150]), "\n    want", want[i][-12:], "\n    got ", got[i][-12:])
kinds = [w[-1] if w and w[-1].startswith("msg") else "ok" for w in want]
print("expected results:", {k: kinds.count(k) for k in sorted(set(kinds))})
sys.exit(bool(fails))
