# BrainFont

A font that runs Brainfuck. There is no app, script or WebAssembly: the interpreter is made of
OpenType substitution rules (`GSUB`), the same feature that draws ligatures.

**[Try the fonts in your browser](https://fabio914.github.io/brainfuck-font/)**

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

## Bonus: Game of Life

`LifeFont.ttf` plays [Conway's Game of Life](https://en.wikipedia.org/wiki/Conway%27s_Game_of_Life) on a 40 by 30
board. A font has no clock, so **your typing is the clock**.

![A glider gun drawn by the font](Screenshots/life.gif)

Install it, open `life-glider.rtf` or `life-gun.rtf`, put the cursor at the end, and hold down the `.` key. Every
character after the `!` is one generation. Delete goes back in time.

Patterns are in [RLE](https://conwaylife.com/wiki/Run_Length_Encoded), the usual format for sharing them: `b` is a
dead cell, `o` a live one, `$` ends a row, and numbers repeat. Paste only the pattern, without the `x = ...` line, and
keep it on one line. Start with `5$` to move it down five rows.

- The clock stops at generation 200. Patterns can be up to 200 characters long.
- Cells beyond the edge are always dead, so gliders crash into it.
- The board appears once there are 6 characters, counting the `!` and the ticks. CoreText won't let a shorter text
  grow that much.

The font unrolls the pattern into one long line of cells, so the cell above is always 41 glyphs back. Each generation
is three lookups: start the cells whose time has come, add up each cell with its left and right neighbours, then
combine that with the rows above and below. Runs of empty space are skipped 20 cells at a time.

    python3 life.py                  # LifeFont.ttf, see --help for other sizes
    python3 tests/test_life.py LifeFont.ttf 40 30 200 /tmp/ctshape

Chrome and Firefox limit how much work a font may do on one text, so there `LifeFont.ttf` goes blank after a few
generations. The website uses a lighter build that stays within the limit:

    python3 life.py --light --width 40 --height 24 --ticks 150 -o web/LifeFont-web.ttf
    pip install uharfbuzz            # a HarfBuzz as strict as current browsers
    python3 tests/test_life.py web/LifeFont-web.ttf 40 24 150 /tmp/ctshape 60 --browser

## Website

`index.html` is the whole site. It uses the fonts in this folder and in `web/`. To preview it, run
`python3 -m http.server` here and open <http://localhost:8000>.

## License

The code is under the MIT License (`LICENSE`). The fonts (`BrainFont.ttf`, `Rule110.ttf`,
`LifeFont.ttf`, `web/LifeFont-web.ttf` and `base/FragmentMono-Regular.ttf`) are under the SIL Open Font License (`OFL.txt`). Their letter shapes are from
[Fragment Mono](https://github.com/weiweihuanghuang/fragment-mono).
The website's text is set in Familjen Grotesk, under the same license (`web/FamiljenGrotesk-OFL.txt`).
