; Prints its input backwards. Run with --input "stressed"
        MOV r1, 0
read:   IN  r0              ; IN gives 0 when there is nothing left
        JZ  write
        ST  r0, [r1]
        ADD r1, 1
        JMP read
write:  SUB r1, 1
        JC  done
        LD  r0, [r1]
        OUT r0
        JMP write
done:   HLT
