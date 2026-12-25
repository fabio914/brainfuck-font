; Prints the Fibonacci numbers that fit in a byte.
        MOV r0, 0
        MOV r1, 1
        MOV r3, ' '
next:   OUTN r0
        OUT r3
        MOV r2, r0          ; r0, r1 = r1, r0 + r1
        MOV r0, r1
        ADD r1, r2
        JC  last            ; carry: the sum went past 255
        JMP next
last:   OUTN r0
        HLT
