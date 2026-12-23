/* bitboard.h -- squares, attack tables and magic sliders.
 *
 * Squares: a1 = 0, h1 = 7, a8 = 56, h8 = 63 (the oracle's numbering).
 * After the drop only INNER (b2-g7) exists. That 6x6 board is convex, so a
 * ray between two inner squares never crosses the rim and the full-board
 * magic tables serve both phases unchanged: callers AND targets with the
 * board mask instead. */
#pragma once
#include <stdint.h>
#if defined(__BMI2__) && !defined(__znver1__) && !defined(__znver2__)   /* slow pext */
#include <immintrin.h>
#endif

typedef uint64_t Bitboard;

enum { WHITE, BLACK };
enum { PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING };

#define RIM   0xFF818181818181FFULL   /* files a/h + ranks 1/8, 28 squares */
#define INNER 0x007E7E7E7E7E7E00ULL   /* b2-g7, 36 squares */
#define FILE_A_BB 0x0101010101010101ULL
#define RANK_BB(r) (0xFFULL << (8 * (r)))

static inline int lsb(Bitboard b) { return __builtin_ctzll(b); }
static inline int popcount(Bitboard b) { return __builtin_popcountll(b); }
static inline int pop_lsb(Bitboard *b)
{
    int s = __builtin_ctzll(*b);
    *b &= *b - 1;
    return s;
}
static inline int more_than_one(Bitboard b) { return (b & (b - 1)) != 0; }

extern Bitboard KNIGHT_ATT[64], KING_ATT[64], PAWN_ATT[2][64];
extern Bitboard ROOK_RAYS[64], BISHOP_RAYS[64];   /* attacks on an empty board */
extern Bitboard BETWEEN[64][64];   /* squares strictly between, 0 if not aligned */
extern Bitboard LINE[64][64];      /* full line through both, 0 if not aligned */

extern Bitboard ROOK_MASK[64], BISHOP_MASK[64];
extern const uint64_t ROOK_MAGIC[64], BISHOP_MAGIC[64];
extern const int ROOK_BITS[64], BISHOP_BITS[64];
extern Bitboard ROOK_TABLE[64][4096], BISHOP_TABLE[64][512];

/* what one lookup reads, side by side; filled by bb_init from the arrays above */
typedef struct {
    Bitboard mask;
    uint64_t magic, shift;
    const Bitboard *att;
} Magic;
extern Magic ROOK_M[64], BISHOP_M[64];

static inline Bitboard rook_att(int sq, Bitboard occ)
{
    const Magic *m = &ROOK_M[sq];
#if defined(__BMI2__) && !defined(__znver1__) && !defined(__znver2__)   /* slow pext */
    return m->att[_pext_u64(occ, m->mask)];
#else
    return m->att[(occ & m->mask) * m->magic >> m->shift];
#endif
}

static inline Bitboard bishop_att(int sq, Bitboard occ)
{
    const Magic *m = &BISHOP_M[sq];
#if defined(__BMI2__) && !defined(__znver1__) && !defined(__znver2__)   /* slow pext */
    return m->att[_pext_u64(occ, m->mask)];
#else
    return m->att[(occ & m->mask) * m->magic >> m->shift];
#endif
}

void bb_init(void);
