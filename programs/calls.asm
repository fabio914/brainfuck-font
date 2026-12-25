; Multiplies with a subroutine. CALL keeps the return address in r7.
        MOV r0, 6
        MOV r1, 7
        CALL show
        MOV r0, 12
        MOV r1, 12
        CALL show
        HLT

show:   MOV r5, r7          ; this calls another subroutine, so save the return address
        OUTN r0
        MOV r4, 'x'
        OUT r4
        OUTN r1
        MOV r4, '='
        OUT r4
        CALL mul
        OUTN r2
        MOV r4, ' '
        OUT r4
        JMP r5

mul:    MOV r2, 0           ; r2 = r0 * r1, by shifting and adding
bit:    SHR r1, r1          ; the bit that falls off goes to the carry flag
        JC  add
        JZ  end
        JMP double
add:    ADD r2, r0
double: ADD r0, r0
        CMP r1, 0
        JNZ bit
end:    RET
