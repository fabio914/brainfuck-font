// The assembler of asm.py, for the website. tests/test_asm_js.py checks that both give the same results.
const BASE = 0xE000, WORDS = 128, RAM = 128;
const OPS = ["MOV", "ADD", "SUB", "CMP", "AND", "OR", "XOR", "SHR", "LD", "ST", "IN", "SYS", "JMP", "JZ", "JNZ", "JC"];
const SYS = { OUT: 0, OUTN: 1, JR: 2, HLT: 7 }, ALIAS = { JE: "JZ", JNE: "JNZ", JB: "JC" };
const TAKES = { HLT: 0, IN: 1, OUT: 1, OUTN: 1, JMP: 1, JZ: 1, JNZ: 1, JC: 1, LDI: 2 };
for (const op of OPS.slice(0, 10)) TAKES[op] = 2;

const ldi = (d, v) => d << 8 | v;
const ins = (op, d = 0, src = 0) => 0x800 | OPS.indexOf(op) << 7 | d << 4 | src;
const fail = message => { throw new Error(message); };

const TOKEN = /\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)'|[^\s,"']+|,)/uy;
function tokens(line) {
  const out = [];
  let i = 0;
  line = line.trimEnd();
  while (i < line.length && !line.slice(i).trimStart().startsWith(";")) {
    TOKEN.lastIndex = i;
    const m = TOKEN.exec(line);
    if (!m) fail(`can't read '${line.slice(i).trim()}'`);
    let t = m[1];
    const start = TOKEN.lastIndex - t.length;
    if (!`"'`.includes(t[0]) && t.includes(";")) { t = t.slice(0, t.indexOf(";")); line = line.slice(0, start + t.length); }
    out.push(t);
    i = start + t.length;
  }
  return out;
}
const ESC = { n: "\n", 0: "\0", t: "\t" };
const unquote = t => t.slice(1, -1).replace(/\\(.)/gu, (_, c) => ESC[c] ?? c);
const register = t => /^[rR][0-7]$/.test(t) ? +t[1] : null;

/** Returns { words, data }, or throws an Error whose message starts with the line number. */
export function assemble(source) {
  const code = [], data = [], names = new Map();
  let section = "code";
  const define = (name, v) => {
    if (names.has(name)) fail(`'${name}' is defined twice`);
    if (register(name) !== null || !/^[A-Za-z_.]\w*$/.test(name)) fail(`'${name}' can't be a name`);
    names.set(name, v);
  };
  const value = (t, top = 255) => {
    let v, m;
    if (t[0] === "'") v = unquote(t).codePointAt(0);
    else if (names.has(t)) v = names.get(t);
    else if (/^-?(\d+|0[xX][0-9a-fA-F]+|0[bB][01]+)$/.test(t)) v = t[0] === "-" ? -Number(t.slice(1)) : Number(t);
    else if ((m = /^(.+)([+-])(\w+)$/.exec(t))) v = value(m[1]) + (m[2] === "+" ? 1 : -1) * value(m[3]);
    else fail(`unknown name '${t}'`);
    if (v < -128 || v > 255) fail(`${t} is ${v}, which doesn't fit in a byte`);
    v &= 255;
    if (v > top) fail(`${t} is ${v}, but the most allowed here is ${top}`);
    return v;
  };
  const at = (n, f) => { try { return f(); } catch (e) { throw new Error(`line ${n}: ${e.message}`); } };

  const first = (n, line) => {                              // labels, sizes and data layout
    const t = tokens(line);
    while (t.length && t[0].endsWith(":") && !`"'`.includes(t[0][0])) define(t.shift().slice(0, -1), (section === "code" ? code : data).length);
    if (!t.length) return;
    if (t.length === 3 && t[1] === "=") return define(t[0], value(t[2]));
    const args = [];
    let op = t[0].toUpperCase(), need = false;
    for (const x of t.slice(1)) {
      if ((x === ",") !== need) fail("arguments must be separated by commas");
      if (x !== ",") args.push(x);
      need = !need;
    }
    if (t.length > 1 && !need) fail("there is a comma without an argument after it");
    if (op === ".DATA" || op === ".CODE") { section = op.slice(1).toLowerCase(); return; }
    if ([".STRING", ".BYTE", ".SPACE"].includes(op)) {
      if (section !== "data") fail(`${t[0]} belongs after .data`);
      if (!args.length) fail(`${t[0]} needs a value`);
      if (op === ".SPACE") for (let k = value(args[0]); k; k--) data.push([n, "0"]);
      else if (op === ".BYTE") data.push(...args.map(a => [n, a]));
      else for (const a of args) {
        if (a[0] !== '"') fail(".string needs text in double quotes");
        for (const c of unquote(a) + "\0") data.push([n, String(c.codePointAt(0))]);
      }
      return;
    }
    if (section === "data") fail(`${t[0]} is not data (use .code to go back to instructions)`);
    op = ALIAS[op] ?? op;
    if (op === "CALL") {                                    // r7 holds the return address
      if (args.length !== 1) fail("CALL takes 1 argument");
      code.push([n, "LDI", ["r7", String(code.length + 2)]], [n, "JMP", args]);
    } else if (op === "RET") {
      if (args.length) fail("RET takes no arguments");
      code.push([n, "JMP", ["r7"]]);
    } else code.push([n, op, args]);
  };
  source.split(/\r\n|\r|\n/).forEach((line, i) => at(i + 1, () => first(i + 1, line)));

  const small = (t, hint) => {
    const r = register(t);
    if (r !== null) return r;
    const v = value(t);
    if (v > 7) fail(`${t} is too big: constants here go up to 7, so ${hint}`);
    return 8 | v;
  };
  const second = (op, a) => {
    const want = Object.hasOwn(TAKES, op) ? TAKES[op] : fail(`unknown instruction ${op}`);
    if (a.length !== want) fail(`${op} takes ${want} argument${want === 1 ? "" : "s"}`);
    if (op === "HLT") return ins("SYS", SYS.HLT);
    if (op === "OUT" || op === "OUTN") return ins("SYS", SYS[op], small(a[0], "load it into a register first"));
    if (op[0] === "J") {
      const r = register(a[0]);
      if (r === null) return ins(op) | value(a[0], WORDS - 1);
      return op === "JMP" ? ins("SYS", SYS.JR, r) : fail("only JMP can go to an address in a register");
    }
    const d = register(a[0]);
    if (d === null) fail(`'${a[0]}' is not a register (r0 to r7)`);
    if (op === "IN") return ins("IN", d);
    if (op === "LDI" || op === "MOV" && register(a[1]) === null) return ldi(d, value(a[1]));
    if (op === "LD" || op === "ST") {
      if (!/^\[.+\]$/.test(a[1])) fail(`write the address as [${a[1].replace(/^[[\]]+|[[\]]+$/g, "")}]`);
      return ins(op, d, small(a[1].slice(1, -1), "load the address into a register first"));
    }
    return ins(op, d, small(a[1], "load it into a register first"));
  };
  const words = code.map(([n, op, args]) => at(n, () => second(op, args)));
  const bytes = data.map(([n, x]) => at(n, () => value(x)));
  if (words.length > WORDS) fail(`the program has ${words.length} words, but only ${WORDS} fit`);
  if (bytes.length > RAM) fail(`there are ${bytes.length} bytes of data, but only ${RAM} fit`);
  return { words, data: bytes };
}

/** The text to set in CPUFont. See to_text in asm.py for what `browser` does. */
export function toText({ words, data }, input = "", browser = false) {
  const text = list => list.map(w => String.fromCharCode(BASE + w)).join("");
  if (browser) {
    const bytes = [...input].map(c => c.codePointAt(0)).map(c => c < 256 ? c : 63);
    input = text([...bytes, ...Array(200 + 4 * words.length).fill(0)].map(b => 0x800 + b));
  }
  return text(words) + "!" + text(data) + input;
}
