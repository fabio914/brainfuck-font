; Prints a string from memory.
        MOV r1, text
next:   LD  r0, [r1]        ; LD sets the zero flag, so the 0 after the string ends the loop
        JZ  done
        OUT r0
        ADD r1, 1
        JMP next
done:   HLT

.data
text:   .string "Hello World!"
