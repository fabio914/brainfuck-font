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

## Bonus: a CPU

`CPUFont.ttf` is an 8-bit CPU. Each character is one 12-bit machine word: word `892` (hex) is the character U+E892, which
means `ADD r1,r2`. The font draws every word as its instruction, runs the program, and shows the output and the registers
underneath.

![Three programs running on the CPU](Screenshots/cpu.png)

Install it and open `cpu-hello.rtf`, `cpu-fibonacci.rtf`, `cpu-primes.rtf` or `cpu-sierpinski.rtf`. To write your own, use the assembler:

            MOV r1, text
    next:   LD  r0, [r1]
            JZ  done
            OUT r0
            ADD r1, 1
            JMP next
    done:   HLT
    .data
    text:   .string "Hello World!"

    python3 asm.py programs/hello.asm | pbcopy                # paste it into any text set in CPUFont
    python3 asm.py programs/hello.asm --rtf hello-cpu.rtf     # or make a TextEdit document
    python3 asm.py programs/hello.asm --list                  # show the words
    python3 asm.py programs/reverse.asm --input stressed      # input comes after the data

There are eight registers, `r0` to `r7`, 128 bytes of memory, a screen, and up to 128 words of program.

| Bits | Meaning |
| --- | --- |
| `0 ddd vvvvvvvv` | Load a value into register `d`. After the `!`, a byte of memory instead |
| `1 oooo ddd 0sss` | Operation `o` on registers `d` and `s` |
| `1 oooo ddd 1kkk` | The same with a constant from 0 to 7 |
| `1 11cc aaaaaaa` | Jump to an address |

- `MOV` `ADD` `SUB` `AND` `OR` `XOR`, `CMP` (a `SUB` that only sets the flags), and `SHR a, b` (a = b / 2)
- `LD r, [address]` and `ST r, [address]`
- `JMP`, `JZ` / `JE`, `JNZ` / `JNE`, `JC` / `JB` (after a `CMP`: less than). `JMP` also takes a register
- `OUT` prints a character, `OUTN` a number, `IN` reads a character or 0 at the end, and `HLT` stops
- `CALL` and `RET` keep the return address in `r7`, so save it before a nested call
- `.data`, `.code`, `.string` (ends with a 0), `.byte`, `.space` and `NAME = value`

`MOV`, `ST`, `OUT` and jumps leave the flags alone. Everything else sets them.

### The screen

Addresses 128 to 255 are a screen of 32 by 32 pixels, drawn below the registers. Each row is 4 bytes, and the highest bit
is on the left. Programs can read it back too. `programs/sierpinski.asm` is an example.

The glyphs that hold these bytes are also the picture: each one draws its own four pixels, so drawing needs no extra rules.

### Limits

- A program can run **2,000 instructions**, then `?out of time`. It has to stay on one line.
- It needs at least two instructions in TextEdit, because CoreText won't let a very short text grow this much.
- Program and memory are separate, so programs can't change themselves.
- **In Chrome and Firefox**, use `asm.py --browser`. It adds invisible characters, because browsers limit a font's work by
  the length of the text, and writes the input as words, because Chrome shapes ordinary letters separately.

Every register, memory byte and program word has its own glyphs, and a rule can ignore any set of glyphs. A rule that
ignores all memory except byte 37 finds byte 37 right next to the CPU, however far away it is. Each instruction is three
lookups (read the operand, execute, step), which start others for the register, address and operation involved.

    python3 cpu.py                   # CPUFont.ttf
    python3 tests/test_cpu.py CPUFont.ttf 2000 /tmp/ctshape 120
    python3 tests/test_cpu.py CPUFont.ttf 2000 /tmp/ctshape 120 --only browser      # needs uharfbuzz

### Tic-tac-toe without JavaScript

![A game of tic-tac-toe](Screenshots/tictactoe.png)

[`tictactoe.html`](https://fabio914.github.io/brainfuck-font/tictactoe.html) is a game with no script at all. The opponent
is `programs/tictactoe.asm`, running in the font, and it never loses.

- The squares are checkboxes. CSS counters turn the ticked ones into the digits of a number.
- A `@counter-style` writes that number for the font. Its digits are input bytes and its minus sign is the whole program,
  so the number, written out, is the program followed by your moves.
- The font can't remember anything, so it replays the game from the start after each move.

After changing the program, copy the new text into `tictactoe.html`. `tests/test_tictactoe.py` checks that it matches, and
plays every possible game in the emulator.

### Testing it

The tests compare the font with an emulator (`tests/emu.py`). The website has its own copy of the assembler in
`web/asm.js`, and `tests/test_asm_js.py` (needs Node.js) checks that it agrees with `asm.py`.

## Website

`index.html` is the main page, and `tictactoe.html` the game. They use the fonts in this folder and in `web/`, and the programs in `programs/`. To preview it, run
`python3 -m http.server` here and open <http://localhost:8000>.

## License

The code is under the MIT License (`LICENSE`). The fonts (`BrainFont.ttf`, `Rule110.ttf`,
`LifeFont.ttf`, `CPUFont.ttf`, `web/LifeFont-web.ttf` and `base/FragmentMono-Regular.ttf`) are under the SIL Open Font License (`OFL.txt`). Their letter shapes are from
[Fragment Mono](https://github.com/weiweihuanghuang/fragment-mono).
The website's text is set in Familjen Grotesk, under the same license (`web/FamiljenGrotesk-OFL.txt`).
