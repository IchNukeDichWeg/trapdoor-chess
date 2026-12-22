/* net.S -- the net in use, built into the engine (the Makefile gives NET_FILE).
 * An assembler file, because .incbin works with every compiler and link-time
 * optimization does not touch it. */
#if defined(__APPLE__)
#define SYM(x) _##x
        .section __TEXT,__const
#elif defined(_WIN32)
#define SYM(x) x
        .section .rdata,"dr"
#else
#define SYM(x) x
        .section .rodata
        .hidden net_builtin
        .hidden net_builtin_end
#endif
        .globl SYM(net_builtin)
        .globl SYM(net_builtin_end)
        .balign 64
SYM(net_builtin):
        .incbin NET_FILE
SYM(net_builtin_end):
        .byte 0
#if defined(__linux__) && defined(__ELF__)
        .section .note.GNU-stack,"",%progbits
#endif
