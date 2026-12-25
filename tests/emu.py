"""Reference emulator for CPUFont's instruction set."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from asm import RAM, WORDS, decode

def run(words, data=(), input="", max_cycles=1000):
    """Returns (output glyph values, status, registers, (z, c), cycles used).
    status: ok, time, left (no instruction at this address), addr, ins"""
    if len(words) > WORDS: return [], "long", None, None, 0
    r, ram, z, c, pc, out = [0] * 8, (list(data) + [0] * RAM)[:RAM], 0, 0, 0, []
    inp = [ord(x) for x in input]
    for n in range(max_cycles):
        if pc >= len(words): return out, "left", r, (z, c), n
        op, d, kind, k = decode(words[pc])
        s = r[k] if kind == "reg" else k
        pc += 1
        if op in ("LDI", "MOV"): r[d] = s
        elif op in ("ADD", "SUB", "CMP", "AND", "OR", "XOR", "SHR", "LD", "IN"):
            a = r[d]
            if op == "LD":
                if s >= RAM: return out, "addr", r, (z, c), n + 1
                v = ram[s]
            elif op == "IN": v = inp.pop(0) if inp else 0
            else: v = {"ADD": a + s, "SUB": a - s, "CMP": a - s, "AND": a & s, "OR": a | s, "XOR": a ^ s,
                       "SHR": s >> 1 | (s & 1) << 8}[op]
            z, c = int(v & 255 == 0), int(not 0 <= v <= 255)
            if op != "CMP": r[d] = v & 255
        elif op == "ST":
            if s >= RAM: return out, "addr", r, (z, c), n + 1
            ram[s] = r[d]
        elif op == "OUT": out.append(s)
        elif op == "OUTN": out += map(ord, str(s))
        elif op == "HLT": return out, "ok", r, (z, c), n + 1
        elif op == "JR" or op == "JMP" or op == "JZ" and z or op == "JNZ" and not z or op == "JC" and c: pc = s
        elif op == "???": return out, "ins", r, (z, c), n + 1
    return out, "time" if pc < len(words) else "left", r, (z, c), max_cycles
