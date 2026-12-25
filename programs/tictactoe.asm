; Tic-tac-toe. You are X, and you can't win.
; The input is a 1, then your moves so far, as bytes from 1 to 9. The whole game is replayed every time.
X = 1
O = 3
        MOV r4, yours       ; r4 is the message to show at the end
        IN  r0              ; the 1 is only there because CSS can't write a number that starts with 0
turn:   IN  r0
        JZ  draw
        SUB r0, 1
        LD  r1, [r0]        ; the board is at address 0
        JZ  free
        MOV r4, taken
        JMP turn
free:   MOV r4, yours
        MOV r1, X
        ST  r1, [r0]
        ADD r7, r0          ; r7 is the sum of your moves
        ADD r5, 1           ; r5 counts them
        CMP r5, 5
        JE  tie

; Add up each line. O O _ makes 6, so win. X X _ makes 2, so block it.
        MOV r2, lines
        MOV r6, 0
line:   LD  r1, [r2]
        LD  r3, [r1]
        ADD r2, 1
        LD  r1, [r2]
        LD  r1, [r1]
        ADD r3, r1
        ADD r2, 1
        LD  r1, [r2]
        LD  r1, [r1]
        ADD r3, r1
        ADD r2, 1
        CMP r3, 6
        JE  win
        CMP r3, 2
        JNE next
        MOV r6, r2
next:   MOV r1, replies     ; which come right after the lines
        CMP r2, r1
        JNE line

        ADD r2, r7          ; nothing urgent: look up a reply, starting at the sum of your moves
        CMP r6, 0
        JZ  find
        MOV r2, r6
        JMP back
win:    MOV r4, mine
back:   SUB r2, 3
find:   LD  r0, [r2]        ; take the first free square of the line, or of the replies
        ADD r2, 1
        LD  r1, [r0]
        JNZ find
        MOV r1, O
        ST  r1, [r0]
        MOV r1, mine
        CMP r4, r1
        JNE turn
        JMP draw
tie:    MOV r4, nobody

; Each square is 8 by 8 pixels, so it is one byte wide.
draw:   MOV r0, 0
        MOV r2, 128
square: LD  r1, [r0]
        ADD r1, r1
        ADD r1, r1
        ADD r1, r1
        MOV r3, pictures
        ADD r1, r3
row:    LD  r3, [r1]
        ST  r3, [r2]
        ADD r2, 4
        ADD r1, 1
        MOV r3, r1
        AND r3, 7
        JNZ row
        MOV r3, 31          ; back to the top, one byte to the right
        SUB r2, r3
        MOV r3, r2
        AND r3, 3
        CMP r3, 3
        JNE same
        MOV r3, 29          ; or down to the next three squares
        ADD r2, r3
same:   ADD r0, 1
        MOV r3, 9
        CMP r0, r3
        JNE square

text:   LD  r0, [r4]
        JZ  done
        OUT r0
        ADD r4, 1
        JMP text
done:   HLT

.data
board:  .space 9
nobody: .string "Draw."
        .space 1            ; the pictures have to start at a multiple of 8
pictures:
        .byte 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0x01, 0xFF
        .byte 0x01, 0x45, 0x29, 0x11, 0x29, 0x45, 0x01, 0xFF
mine:   .string "I win!"    ; O is 3, so there is room for a picture 2 here
        .space 1
        .byte 0x01, 0x39, 0x45, 0x45, 0x45, 0x39, 0x01, 0xFF
lines:  .byte 0,1,2, 3,4,5, 6,7,8, 0,3,6, 1,4,7, 2,5,8, 0,4,8, 2,4,6
replies:                    ; found by a search. With these, the font never loses
        .byte 4,2,4,6,8,2,4,4,4,4,3,6,4,4,2,2,8,8,8,7,8,5,5,3,3,8,4,3,4,5,8,1,0,2
yours:  .string "Your turn"
taken:  .string "Taken"
