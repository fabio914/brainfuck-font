; Draws a Sierpinski triangle: the pixel at x, y is on when x AND y is 0.
; The screen is 32 by 32 pixels, at addresses 128 to 255. Each row is 4 bytes, and the top bit is on the left.
        MOV r0, 128         ; where to draw
        MOV r1, 0           ; y
        MOV r5, 8
        MOV r6, 32
row:    MOV r2, 0           ; x, 8 pixels at a time
byte:   MOV r3, r1
        AND r3, r2
        JNZ put             ; the screen is already blank
        MOV r3, r1
        AND r3, 7
        LD  r4, [r3]
        ST  r4, [r0]
put:    ADD r0, 1
        JZ  done            ; past the last address
        ADD r2, r5
        CMP r2, r6
        JB  byte
        ADD r1, 1
        JMP row
done:   HLT

.data                       ; x AND y = 0 for x from 0 to 7, for each y
        .byte 0xFF, 0xAA, 0xCC, 0x88, 0xF0, 0xA0, 0xC0, 0x80
