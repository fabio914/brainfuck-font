; Prints the primes below LIMIT with the sieve of Eratosthenes. sieve[n] is 1 once n is known to be composite.
LIMIT = 50
        MOV r5, LIMIT
        MOV r6, 1
        MOV r0, 2
next:   LD  r1, [r0]
        JNZ skip
        OUTN r0
        MOV r2, ' '
        OUT r2
        MOV r2, r0
mark:   ADD r2, r0          ; cross out 2n, 3n, 4n ...
        CMP r2, r5
        JC  cross           ; carry: r2 < r5
        JMP skip
cross:  ST  r6, [r2]
        JMP mark
skip:   ADD r0, 1
        CMP r0, r5
        JNE next
        HLT
