/* nnue.h -- the neural net evaluation (PROMPT 6.1), side to move's view.
 *
 * Shape: (NN_BUCKETS x 768 -> H) x 2 -> 16 -> 32 -> 1, with NN_STACKS copies
 * of the last three layers. H comes from the net file.
 *
 * Inputs, once per colour ("perspective"): the board is turned so that the
 * colour plays up the board, and mirrored so that its king stands on files
 * a-d. A feature is (king bucket, own or enemy, piece type, square). The
 * countdown is one more input, one of 25, the same row for both colours: the
 * net cannot tell a safe rook from a doomed one without it.
 *
 * The king buckets differ before and after the drop, because the king starts
 * on rank 1 and always stands on b2-g7 later, and because a piece on the rim
 * is worth something else once the rim is about to go. The buckets follow
 * where the kings stood in data/v1 (docs/design.md).
 *
 * The index functions below are the only copy in C: the engine and the
 * training-data library (tools/nnuedata.c) both use them. tests/test_nnue.py
 * has its own in Python. */
#pragma once
#include <stdint.h>
#include "position.h"

#define NN_MAGIC "TDNNUE1"     /* 7 characters and the 0 byte */
#define NN_FEATURE_SET 1       /* raise it when any index function changes */
#define NN_BUCKETS 11
#define NN_BUCKETS_PRE 4       /* the first ones are for positions before the drop */
#define NN_INPUTS (NN_BUCKETS * 768)
#define NN_COUNTS (START_COUNTDOWN + 1)
#define NN_STACKS 8
#define NN_L1 16
#define NN_L2 32
#define NN_MAX_H 1024          /* H is a multiple of 32 */
#define NN_MAX_PLY 256
#define NN_MAX_SCORE 14000     /* cp; below KING_LOST_SCORE of eval.h */

/* quantization: what the float 1.0 is */
#define NN_QA 255              /* accumulator */
#define NN_QU 127              /* first-layer output, squared */
#define NN_QB 64               /* 8-bit weights */
#define NN_QC 512              /* 16-bit weights of the last two layers */
#define NN_QH (NN_QU * NN_QB)  /* outputs of the small layers */

typedef struct {               /* the file: this header, then the weights */
    char magic[8];
    uint32_t feature_set, h, inputs, stacks, l1, l2;
    int32_t scale;             /* centipawns per 1.0 of output */
    uint32_t reserved;
    uint64_t hash;             /* FNV-1a over the weights */
} NNHeader;
_Static_assert(sizeof(NNHeader) == 48, "the header is 48 bytes on disk");

/* king bucket of one perspective; ksq is already turned and mirrored */
static inline int nn_king_bucket(int ksq, int dropped)
{
    static const uint8_t PRE[8][4] = {
        {0, 0, 0, 1}, {2, 2, 2, 3}, {3, 3, 3, 3}, {3, 3, 3, 3},
        {3, 3, 3, 3}, {3, 3, 3, 3}, {3, 3, 3, 3}, {3, 3, 3, 3}};
    static const uint8_t POST[8][4] = {
        {4, 4, 4, 5}, {4, 4, 4, 5}, {6, 6, 6, 7}, {8, 8, 8, 8},
        {9, 9, 9, 9}, {10, 10, 10, 10}, {10, 10, 10, 10}, {10, 10, 10, 10}};
    return (dropped ? POST : PRE)[ksq >> 3][ksq & 3];
}

/* what to XOR a square with to see it from colour c, whose king is on ksq */
static inline int nn_orient(int c, int ksq)
{
    return (c == BLACK ? 56 : 0) ^ ((ksq & 7) > 3 ? 7 : 0);
}

/* pc is a board[] code, colour * 6 + type */
static inline int nn_feature(int c, int bucket, int orient, int pc, int sq)
{
    int own = pc / 6 == c ? pc % 6 : 6 + pc % 6;
    return (bucket * 12 + own) * 64 + (sq ^ orient);
}

/* which copy of the last layers: by countdown, then by the pieces left */
static inline int nn_stack(int countdown, int pieces)
{
    if (countdown)
        return countdown > 16 ? 0 : countdown > 8 ? 1 : countdown > 4 ? 2 : 3;
    return pieces > 15 ? 4 : pieces > 10 ? 5 : pieces > 6 ? 6 : 7;
}

extern int nnue_loaded;        /* 1 = eval() uses the net */

typedef struct {
    _Alignas(64) int16_t v[NN_MAX_H];
    _Alignas(64) uint8_t board[64];          /* the pieces v is the sum of */
} NNCached;   /* after the drop v also holds the countdown row, as in NNSlot */

/* The sums of the last position the net had to work out at every ply. A score
 * from the table nnue_kept leaves the slot as it was. */
typedef struct {
    _Alignas(64) int16_t v[2][NN_MAX_H];
    _Alignas(64) uint8_t board[64];
    int8_t view[2];                          /* bucket * 2 + mirrored */
    char apart[896];     /* a slot and the one a ply up are 1024 bytes apart modulo 4096 */
} NNSlot;

/* First-layer sums to start from (nnue.c says how). One for every thread that
 * evaluates; all zeros is a valid start, and a new net empties it. */
typedef struct {
    NNCached cache[2][NN_BUCKETS][2];        /* [perspective][bucket][mirrored] */
    NNSlot slots[NN_MAX_PLY];
    int net_id;
} NNState;

int nnue_load(const char *path, char *err, int errlen);   /* 1 = ok, else no net */
#define NN_BUILTIN "<builtin>"                             /* its name in EvalFile */
int nnue_load_builtin(char *err, int errlen);              /* the net in the engine itself */
void nnue_unload(void);
/* Both kings must be on the board. ply (0 to NN_MAX_PLY - 1) only helps to find
 * a sum to start from, so any value gives the same score. */
int nnue_eval(const Pos *p, NNState *st, int ply);
/* the same, with a table of the scores already computed; needs p->rkey. Key and
 * score of an entry are one word, so threads can share it without a lock. */
int nnue_eval_kept(const Pos *p, NNState *st, int ply);
/* fetches the place of p in the table of scores, for an evaluation soon */
#define NN_KEPT_SIZE (1 << 18)
extern _Atomic uint64_t nnue_kept[NN_KEPT_SIZE];   /* all threads share it */
static inline void nnue_prefetch(const Pos *p)
{
    __builtin_prefetch(&nnue_kept[pos_tt_key(p) & (NN_KEPT_SIZE - 1)]);
}
/* the same from scratch in plain C: what nnue_eval must give (symtest) */
int nnue_eval_ref(const Pos *p);
