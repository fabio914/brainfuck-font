"""Reference Brainfuck interpreter, counting the font's machine cycles too."""
import re
def fold(src):
    src = "".join(c for c in src if c in "+-<>[].,")
    ops = [m[0] for m in re.finditer(r"\+{1,16}|-{1,16}|>{1,4}|<{1,4}|[\[\].,]", src)]
    out = []
    for o in ops:
        out.append(o)
        if out[-3:] in (["[", "-", "]"], ["[", "+", "]"]): out[-3:] = ["0"]
    return out
def run(text, limit=10**6):
    """Returns (output bytes, status, cycles). text is `program!input`."""
    src, _, inp = text.partition("!")
    ops, inp = fold(src), [ord(c) for c in inp]
    stack, match = [], {}
    for i, o in enumerate(ops):
        if o == "[": stack.append(i)
        if len(stack) > 8: return b"", "bad", 0
        if o == "]":
            if not stack: return b"", "bad", 0
            j = stack.pop(); match[i], match[j] = j, i
    if stack: return b"", "bad", 0
    tape, p, ip, out, n = [0], 0, 0, bytearray(), 1
    while ip < len(ops):
        if n >= limit: return bytes(out), "time", n
        o = ops[ip]; n += 1
        if o[0] == "+": tape[p] = (tape[p] + len(o)) % 256
        elif o[0] == "-": tape[p] = (tape[p] - len(o)) % 256
        elif o[0] == ">":
            p += len(o); tape += [0] * (p + 1 - len(tape))
        elif o[0] == "<":
            p -= len(o)
            if p < 0: return bytes(out), "tape", n
        elif o == ".": out.append(tape[p])
        elif o == ",": tape[p] = inp.pop(0) if inp else 0
        elif o == "0": tape[p] = 0
        elif o == "[" and tape[p] == 0: ip = match[ip]
        elif o == "]" and tape[p] != 0: ip = match[ip]
        ip += 1
    return bytes(out), "ok", n
