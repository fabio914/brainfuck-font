#!/usr/bin/env python3
"""Plays every possible game of tic-tac-toe against programs/tictactoe.asm in the emulator, and checks that
tictactoe.html holds that same program."""
import os, re
import emu
from asm import assemble, to_text
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
words, data, names = assemble(open(os.path.join(here, "programs", "tictactoe.asm")).read())
LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
results, longest = {}, 0
def won(board, who): return any(all(board[i] == who for i in l) for l in LINES)
def play(moves):
    global longest
    out, status, _, _, used, memory = emu.run(words, data, "\1" + "".join(chr(m + 1) for m in moves), 5000)
    board, text = memory[:9], "".join(map(chr, out)); longest = max(longest, used)
    assert status == "ok" and not won(board, 1), (moves, status, board)
    assert all(board[m] == 1 for m in moves) and board.count(1) == len(moves), (moves, board)
    over = won(board, 3) or 0 not in board
    assert text == ("I win!" if won(board, 3) else "Draw." if over else "Your turn"), (moves, board, text)
    assert board.count(3) == len(moves) - (0 not in board), (moves, board)
    for i in range(9):                                      # what the screen shows is the board
        rows = [memory[128 + i // 3 * 32 + i % 3 + 4 * r] for r in range(8)]
        p = names["pictures"] + 8 * board[i]
        assert rows == data[p:p + 8], (moves, i)
    if over: results[text] = results.get(text, 0) + 1; return
    for m in range(9):
        if board[m] == 0: play(moves + [m])
        else:                                               # a taken square changes nothing
            r = emu.run(words, data, "\1" + "".join(chr(x + 1) for x in moves + [m]), 5000)
            assert r[5][:9] == board and "".join(map(chr, r[0])) == "Taken", (moves, m)
play([])
print(f"every game ends well: {results}. Longest run {longest} instructions, {len(words)} words, {len(data)} bytes")
assert longest < 2000
page = os.path.join(here, "tictactoe.html")
if os.path.exists(page):
    css = "".join(f"\\{ord(c):X} " if ord(c) > 126 else c for c in to_text(words, data))
    assert re.search(r'negative: "(.*?)"', open(page).read())[1] == css, "tictactoe.html has an old copy of the program"
    print("tictactoe.html is up to date")
