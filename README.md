# BrainFont

A font that runs Brainfuck. There is no app, script or WebAssembly: the interpreter is made of
OpenType substitution rules (`GSUB`), the same feature that draws ligatures.

![Hello World running in TextEdit](Screenshots/hello.png)

![Fibonacci running in TextEdit](Screenshots/fib.png)

Inspired by [Shellvetica](https://eieio.games/shellvetica/), a Unix-like shell in a font.

## Using it

Install `BrainFont.ttf`, then open `hello.rtf` or `fibonacci.rtf` in TextEdit.

To write your own, set some text in BrainFont, type a program, and end it with `!`. The output appears
underneath. Anything after the `!` is the program's input.

    ,[.,]!this gets echoed

## Limits

- **One line per program.** Text engines lay out each line separately, so a program that wraps breaks.
- **1,200 cycles**, then `?out of cycles`. Runs of up to 16 `+`/`-` or 4 `<`/`>`, and `[-]`, count as one cycle.
  Hello World takes 584 and Fibonacci up to 55 takes 1,163.
- Brackets nest up to 8 deep. Cells are 8-bit and wrap. The tape grows to the right. End of input reads as 0.
- **Turn off Smart Dashes when typing by hand** (TextEdit: Edit > Substitutions). macOS turns both `--` and
  `---` into `—`, which the font reads as `--`. Pasted programs are fine.

## Building and testing

    pip install fonttools
    python3 build.py                 # BrainFont.ttf, works in CoreText and HarfBuzz
    python3 build.py --cycles 5000   # CoreText only (TextEdit, Pages), and slow to lay out

    swiftc -O tests/ctshape.swift -o /tmp/ctshape
    python3 tests/run_tests.py BrainFont.ttf 1200 /tmp/ctshape 500

The tests compare both text engines with a normal interpreter (`tests/bf.py`), and need `hb-shape`.

## How it works

The glyphs are the machine: `OUT | tape cells | GO program... ! input...`. Loading folds runs of
instructions and labels each bracket with its depth. Each cycle is then four lookups:

1. `alu`: apply the current instruction to the current cell, print, read input, decide jumps
2. `seekF`: ripple a forward jump to the `]` of the same depth
3. `seekB`: ripple a backward jump to the matching `[`, using a right-to-left lookup
4. `step`: move the tape pointer and advance to the next instruction

A lookup runs once per layout, so the loop is unrolled: the same four are listed 1,200 times, all
pointing at one copy of the rules.

## Bonus: Rule 110

`Rule110.ttf` is a second font. It treats a line of `0`s and `1`s as a row of cells and draws the next 64
generations of the [Rule 110](https://en.wikipedia.org/wiki/Rule_110) cellular automaton below it, live as
you type. Install it and open `rule110.rtf`.

![Rule 110 drawn by the font](Screenshots/rule110.png)

The pattern grows to the left, so start with plenty of `0`s. Cells past either end count as 0.

Each generation is a single lookup. Lookups edit text from left to right, so a cell's left neighbour has
already changed by the time the cell is processed. Every cell glyph therefore stores its old and new value.

    python3 rule110.py               # Rule110.ttf
    python3 rule110.py --rule 30     # Rule30.ttf, or any other rule from 0 to 255
    python3 tests/test_rule110.py Rule110.ttf 110 64 /tmp/ctshape

## License

The code is under the MIT License (`LICENSE`). The fonts (`BrainFont.ttf`, `Rule110.ttf` and
`base/FragmentMono-Regular.ttf`) are under the SIL Open Font License (`OFL.txt`). Their letter shapes are from
[Fragment Mono](https://github.com/weiweihuanghuang/fragment-mono).
