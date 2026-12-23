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
/* the first layer starts 48 bytes into the file; it has to be on a multiple of 64 to be
 * read in place (src/nnue.c), and then all engines of a machine share its 4 MB */
        .balign 64
        .skip 16
SYM(net_builtin):
        .incbin NET_FILE
SYM(net_builtin_end):
        .byte 0
#if defined(__linux__) && defined(__ELF__)
        .section .note.GNU-stack,"",%progbits
#endif
