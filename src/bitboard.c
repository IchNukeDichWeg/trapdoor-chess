/* bitboard.c -- attack tables and magic sliders, built once at startup.
 *
 * The magic numbers are the fixed-shift set Pygin's Constants.c ships
 * (perft-verified there). The tables are filled from a plain ray walk, and
 * bb_init aborts if two occupancies that need different attack sets land on
 * one slot, so a bad magic cannot slip through silently. */
#include <stdio.h>
#include <stdlib.h>
#include "bitboard.h"

Bitboard KNIGHT_ATT[64], KING_ATT[64], PAWN_ATT[2][64];
Bitboard BETWEEN[64][64], LINE[64][64];
Bitboard ROOK_RAYS[64], BISHOP_RAYS[64];
Magic ROOK_M[64], BISHOP_M[64];
Bitboard ROOK_MASK[64], BISHOP_MASK[64];
Bitboard ROOK_TABLE[64][4096], BISHOP_TABLE[64][512];

const uint64_t ROOK_MAGIC[64] = {
    0x8a80104000800020ULL, 0x0140002000100040ULL, 0x02801880a0017001ULL, 0x0100081001000420ULL,
    0x0200020010080420ULL, 0x03001c0002010008ULL, 0x8480008002000100ULL, 0x2080088004402900ULL,
    0x0000800098204000ULL, 0x2024401000200040ULL, 0x0100802000801000ULL, 0x0120800800801000ULL,
    0x0208808088000400ULL, 0x0002802200800400ULL, 0x2200800100020080ULL, 0x0801000060821100ULL,
    0x0080044006422000ULL, 0x0100808020004000ULL, 0x12108a0010204200ULL, 0x0140848010000802ULL,
    0x0481828014002800ULL, 0x8094004002004100ULL, 0x4010040010010802ULL, 0x0000020008806104ULL,
    0x0100400080208000ULL, 0x2040002120081000ULL, 0x0021200680100081ULL, 0x0020100080080080ULL,
    0x0002000a00200410ULL, 0x0000020080800400ULL, 0x0080088400100102ULL, 0x0080004600042881ULL,
    0x4040008040800020ULL, 0x0440003000200801ULL, 0x0004200011004500ULL, 0x0188020010100100ULL,
    0x0014800401802800ULL, 0x2080040080800200ULL, 0x0124080204001001ULL, 0x0200046502000484ULL,
    0x0480400080088020ULL, 0x1000422010034000ULL, 0x0030200100110040ULL, 0x0000100021010009ULL,
    0x2002080100110004ULL, 0x0202008004008002ULL, 0x0020020004010100ULL, 0x2048440040820001ULL,
    0x0101002200408200ULL, 0x0040802000401080ULL, 0x4008142004410100ULL, 0x02060820c0120200ULL,
    0x0001001004080100ULL, 0x020c020080040080ULL, 0x2935610830022400ULL, 0x0044440041009200ULL,
    0x0280001040802101ULL, 0x2100190040002085ULL, 0x80c0084100102001ULL, 0x4024081001000421ULL,
    0x00020030a0244872ULL, 0x0012001008414402ULL, 0x02006104900a0804ULL, 0x0001004081002402ULL,
};

const uint64_t BISHOP_MAGIC[64] = {
    0x0040040844404084ULL, 0x002004208a004208ULL, 0x0010190041080202ULL, 0x0108060845042010ULL,
    0x0581104180800210ULL, 0x2112080446200010ULL, 0x1080820820060210ULL, 0x03c0808410220200ULL,
    0x0004050404440404ULL, 0x0000021001420088ULL, 0x24d0080801082102ULL, 0x0001020a0a020400ULL,
    0x0000040308200402ULL, 0x0004011002100800ULL, 0x0401484104104005ULL, 0x0801010402020200ULL,
    0x00400210c3880100ULL, 0x0404022024108200ULL, 0x0810018200204102ULL, 0x0004002801a02003ULL,
    0x0085040820080400ULL, 0x810102c808880400ULL, 0x000e900410884800ULL, 0x8002020480840102ULL,
    0x0220200865090201ULL, 0x2010100a02021202ULL, 0x0152048408022401ULL, 0x0020080002081110ULL,
    0x4001001021004000ULL, 0x800040400a011002ULL, 0x00e4004081011002ULL, 0x001c004001012080ULL,
    0x8004200962a00220ULL, 0x8422100208500202ULL, 0x2000402200300c08ULL, 0x8646020080080080ULL,
    0x80020a0200100808ULL, 0x2010004880111000ULL, 0x623000a080011400ULL, 0x42008c0340209202ULL,
    0x0209188240001000ULL, 0x400408a884001800ULL, 0x00110400a6080400ULL, 0x1840060a44020800ULL,
    0x0090080104000041ULL, 0x0201011000808101ULL, 0x1a2208080504f080ULL, 0x8012020600211212ULL,
    0x0500861011240000ULL, 0x0180806108200800ULL, 0x4000020e01040044ULL, 0x300000261044000aULL,
    0x0802241102020002ULL, 0x0020906061210001ULL, 0x5a84841004010310ULL, 0x0004010801011c04ULL,
    0x000a010109502200ULL, 0x0000004a02012000ULL, 0x500201010098b028ULL, 0x8040002811040900ULL,
    0x0028000010020204ULL, 0x06000020202d0240ULL, 0x8918844842082200ULL, 0x4010011029020020ULL,
};

const int ROOK_BITS[64] = {
    12, 11, 11, 11, 11, 11, 11, 12,
    11, 10, 10, 10, 10, 10, 10, 11,
    11, 10, 10, 10, 10, 10, 10, 11,
    11, 10, 10, 10, 10, 10, 10, 11,
    11, 10, 10, 10, 10, 10, 10, 11,
    11, 10, 10, 10, 10, 10, 10, 11,
    11, 10, 10, 10, 10, 10, 10, 11,
    12, 11, 11, 11, 11, 11, 11, 12,
};

const int BISHOP_BITS[64] = {
    6, 5, 5, 5, 5, 5, 5, 6,
    5, 5, 5, 5, 5, 5, 5, 5,
    5, 5, 7, 7, 7, 7, 5, 5,
    5, 5, 7, 9, 9, 7, 5, 5,
    5, 5, 7, 9, 9, 7, 5, 5,
    5, 5, 7, 7, 7, 7, 5, 5,
    5, 5, 5, 5, 5, 5, 5, 5,
    6, 5, 5, 5, 5, 5, 5, 6,
};

static const int ROOK_DIRS[4][2] = {{0, 1}, {1, 0}, {0, -1}, {-1, 0}};
static const int BISHOP_DIRS[4][2] = {{1, 1}, {-1, 1}, {1, -1}, {-1, -1}};

static Bitboard step_att(int sq, const int (*d)[2], int n)
{
    Bitboard bb = 0;
    int f = sq & 7, r = sq >> 3;
    for (int i = 0; i < n; i++) {
        int nf = f + d[i][0], nr = r + d[i][1];
        if (nf >= 0 && nf < 8 && nr >= 0 && nr < 8)
            bb |= 1ULL << (nr * 8 + nf);
    }
    return bb;
}

/* Attacks of a slider on sq along dirs, stopping at (and including) the
 * first occupied square. */
static Bitboard ray_att(int sq, Bitboard occ, const int (*d)[2])
{
    Bitboard bb = 0;
    for (int i = 0; i < 4; i++) {
        int f = (sq & 7) + d[i][0], r = (sq >> 3) + d[i][1];
        while (f >= 0 && f < 8 && r >= 0 && r < 8) {
            Bitboard b = 1ULL << (r * 8 + f);
            bb |= b;
            if (occ & b)
                break;
            f += d[i][0];
            r += d[i][1];
        }
    }
    return bb;
}

/* Relevant-occupancy mask: the rays without their last (edge) square. */
static Bitboard rel_mask(int sq, const int (*d)[2])
{
    Bitboard bb = 0;
    for (int i = 0; i < 4; i++) {
        int f = (sq & 7) + d[i][0], r = (sq >> 3) + d[i][1];
        while (f + d[i][0] >= 0 && f + d[i][0] < 8 && r + d[i][1] >= 0 &&
               r + d[i][1] < 8) {
            bb |= 1ULL << (r * 8 + f);
            f += d[i][0];
            r += d[i][1];
        }
    }
    return bb;
}

static void fill_table(int sq, Bitboard mask, uint64_t magic, int bits,
                       Bitboard *table, const int (*d)[2], const char *name)
{
    Bitboard sub = 0;
    do {
#if defined(__BMI2__) && !defined(__znver1__) && !defined(__znver2__)   /* slow pext */
        uint64_t idx = _pext_u64(sub, mask);
#else
        uint64_t idx = (sub * magic) >> (64 - bits);
#endif
        Bitboard att = ray_att(sq, sub, d);
        /* att is never empty on 8x8, so 0 marks a free slot */
        if (table[idx] && table[idx] != att) {
            fprintf(stderr, "bad %s magic on square %d\n", name, sq);
            exit(1);
        }
        table[idx] = att;
        sub = (sub - mask) & mask;
    } while (sub);
}

void bb_init(void)
{
    static const int KN[8][2] = {{1, 2}, {2, 1}, {2, -1}, {1, -2},
                                 {-1, -2}, {-2, -1}, {-2, 1}, {-1, 2}};
    static const int KG[8][2] = {{1, 0}, {1, 1}, {0, 1}, {-1, 1},
                                 {-1, 0}, {-1, -1}, {0, -1}, {1, -1}};
    static const int PW[2][2] = {{-1, 1}, {1, 1}};
    static const int PB[2][2] = {{-1, -1}, {1, -1}};
    for (int sq = 0; sq < 64; sq++) {
        KNIGHT_ATT[sq] = step_att(sq, KN, 8);
        KING_ATT[sq] = step_att(sq, KG, 8);
        PAWN_ATT[WHITE][sq] = step_att(sq, PW, 2);
        PAWN_ATT[BLACK][sq] = step_att(sq, PB, 2);
        ROOK_MASK[sq] = rel_mask(sq, ROOK_DIRS);
        BISHOP_MASK[sq] = rel_mask(sq, BISHOP_DIRS);
        fill_table(sq, ROOK_MASK[sq], ROOK_MAGIC[sq], ROOK_BITS[sq],
                   ROOK_TABLE[sq], ROOK_DIRS, "rook");
        fill_table(sq, BISHOP_MASK[sq], BISHOP_MAGIC[sq], BISHOP_BITS[sq],
                   BISHOP_TABLE[sq], BISHOP_DIRS, "bishop");
        ROOK_M[sq] = (Magic){ROOK_MASK[sq], ROOK_MAGIC[sq], 64 - ROOK_BITS[sq], ROOK_TABLE[sq]};
        BISHOP_M[sq] = (Magic){BISHOP_MASK[sq], BISHOP_MAGIC[sq], 64 - BISHOP_BITS[sq],
                               BISHOP_TABLE[sq]};
        ROOK_RAYS[sq] = rook_att(sq, 0);
        BISHOP_RAYS[sq] = bishop_att(sq, 0);
    }
    for (int a = 0; a < 64; a++)
        for (int b = 0; b < 64; b++) {
            Bitboard ab = (1ULL << a) | (1ULL << b);
            BETWEEN[a][b] = LINE[a][b] = 0;
            if (a == b)
                continue;
            if (rook_att(a, 0) & (1ULL << b)) {
                BETWEEN[a][b] = rook_att(a, 1ULL << b) & rook_att(b, 1ULL << a);
                LINE[a][b] = (rook_att(a, 0) & rook_att(b, 0)) | ab;
            } else if (bishop_att(a, 0) & (1ULL << b)) {
                BETWEEN[a][b] = bishop_att(a, 1ULL << b) & bishop_att(b, 1ULL << a);
                LINE[a][b] = (bishop_att(a, 0) & bishop_att(b, 0)) | ab;
            }
        }
}
