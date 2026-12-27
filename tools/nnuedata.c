/* nnuedata.c -- training positions for tools/train.py, as a shared library.
 *
 * nd_pack turns the data files of tools/datagen.py (src/data.h) into two
 * files of 32-byte samples, for training and for validation. nd_batch turns
 * samples into net inputs and targets. The feature numbers come from
 * src/nnue.h, the same functions the engine uses.
 *
 * Left out:
 *   - copied games: the same position after the random opening and the same
 *     moves and scores from there. The search is deterministic, so the same
 *     opening moves in another order give one too (20 % of data/v1 in all).
 *     Copies that the decided rule of datagen.c ended at different plies are
 *     not found. With 6-10 random moves those are under 1 % of 5M games, and
 *     they stay on the same side of the split;
 *   - random opening moves, which have no score;
 *   - positions in check, and those whose move is a capture or a promotion:
 *     the search never takes a static eval of the first, and the second
 *     kind is settled by quiescence;
 *   - short mates (MATE_NEAR), which are tactics and not an evaluation;
 *   - positions where a king cannot leave the rim in time: eval() scores
 *     those without the net.
 * Opening positions that were searched (REC_RANDOM) train on their score only:
 * random moves came after them, so the result says little. Many games share
 * the first plies, so each such position is used once.
 *
 * One game in VAL_GAMES goes to validation, whole, because the positions of
 * a game share its result. The position after the opening decides which, so
 * games from the same start (two data sets, other node counts) stay together. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/data.h"
#include "../src/eval.h"
#include "../src/nnue.h"
#include "../src/search.h"

#define VAL_GAMES 50
#define MATE_NEAR 10           /* plies to mate, from the score */
#define SEEN_BITS 28           /* 2 GB, for 134M games, opening and search positions */

typedef struct {
    uint64_t occ;
    uint8_t pieces[16];        /* as Record */
    int16_t score;             /* side to move's view */
    uint8_t countdown, depth;
    uint8_t side, result;      /* result 0 loss, 1 draw, 2 win */
    uint8_t score_only, pad;
} Sample;
_Static_assert(sizeof(Sample) == 32, "train.py reads 32-byte samples");

/* counts[]: records read, games, copies, opening, check, noisy, mate,
 * doomed king, repeated opening position, written for training, written for
 * validation */
enum { N_READ, N_GAMES, N_COPIES, N_OPENING, N_CHECK, N_NOISY, N_MATE, N_DOOMED, N_REPEAT,
       N_TRAIN, N_VAL, N_COUNTS_OUT };

static NNState nn;
static uint64_t *seen;
static size_t nseen;

static uint64_t mix(uint64_t a, uint64_t b)
{
    uint64_t z = a * 0x9E3779B97F4A7C15ULL + b + 1;
    z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ z >> 27) * 0x94D049BB133111EBULL;
    return z ^ z >> 31;
}

void nd_init(void) { pos_init(); }

/* starts a new pack: forgets the games seen */
int nd_begin(void)
{
    free(seen);
    nseen = 0;
    seen = calloc((size_t)1 << SEEN_BITS, sizeof *seen);
    return seen != NULL;
}

void nd_end(void)
{
    free(seen);
    seen = NULL;
}

/* 1 = new, 0 = seen before, -1 = the table is full */
static int first_time(uint64_t key)
{
    size_t mask = ((size_t)1 << SEEN_BITS) - 1, i = key & mask;
    key |= !key;
    while (seen[i]) {
        if (seen[i] == key)
            return 0;
        i = (i + 1) & mask;
    }
    if (++nseen > mask / 2)
        return -1;
    seen[i] = key;
    return 1;
}

static int noisy(const Record *r)
{
    if (r->extra & REC_RANDOM)   /* the move is not the search's */
        return (r->extra & REC_NOISY) != 0;
    int to = MOVE_TO(r->move), from = MOVE_FROM(r->move);
    if (r->occ >> to & 1 || MOVE_PROMO(r->move) || REC_IN_PLACE(r))
        return 1;
    int pc = 0;
    for (Bitboard b = r->occ; b; pc++)
        if (pop_lsb(&b) == from)
            break;
    return to == r->ep && (from & 7) != (to & 7) &&
           (r->pieces[pc / 2] >> (pc % 2 * 4) & 15) % 6 == PAWN;
}

static uint64_t position_key(const Record *r)
{
    uint64_t half[2];
    memcpy(half, r->pieces, 16);
    uint64_t key = mix(mix(mix(0, r->occ), half[0]), half[1]);
    return mix(key, (uint64_t)r->countdown << 16 | (uint64_t)REC_SIDE(r) << 12 |
                    (uint64_t)REC_CASTLING(r) << 8 | (uint8_t)r->ep);
}

/* which count a record falls under; N_TRAIN = keep it */
static int sort_record(const Record *r)
{
    if (!r->depth)
        return N_OPENING;
    if (REC_CHECK(r))
        return N_CHECK;
    if (noisy(r))
        return N_NOISY;
    if (abs(r->score) > MATE - MATE_NEAR)
        return N_MATE;
    if (r->countdown && r->countdown <= 3) {
        Pos p;
        char err[128];
        int fixed;
        if (!rec_unpack(r, &p, err, sizeof err))
            return -1;
        eval_hand(&p, &fixed);
        if (fixed)
            return N_DOOMED;
    }
    return N_TRAIN;
}

/* The scores of rec[i..end), one game, with the later scores of the game mixed in: the win
 * rate of a position is (1 - td) of its own search and td of the same number one ply later,
 * seen from the other side. A random move breaks the chain, because the later scores do not belong to
 * the position before it, and a score beyond TD_TOP stays
 * as it is. The result is in centipawns again, so the file format does not change. */
#define TD_K 200.0
#define TD_TOP 3000
#define PLY(r) (2 * (r)->fullmove + REC_SIDE(r))
static void mix_scores(const Record *rec, size_t i, size_t end, double td, int16_t *score)
{
    double v = -1;                          /* -1 = no later score */
    for (size_t k = end; k-- > i;) {
        const Record *r = &rec[k];
        score[k] = r->score;
        /* `relabel games` leaves positions out: only the very next ply may be mixed in */
        if (k + 1 < end && PLY(&rec[k + 1]) != PLY(r) + 1)
            v = -1;
        if (r->extra & REC_RANDOM || !r->depth) {
            v = -1;
            continue;
        }
        double own = 1 / (1 + exp(-r->score / TD_K));
        v = v < 0 ? own : (1 - td) * own + td * (1 - v);
        if (abs(r->score) < TD_TOP) {
            double cp = TD_K * log(v / (1 - v));
            score[k] = (int16_t)lround(cp > TD_TOP ? TD_TOP : cp < -TD_TOP ? -TD_TOP : cp);
        }
    }
}

/* Adds one data file. td: see mix_scores, 0 = every score as it was searched. Returns NULL,
 * or what is wrong with it. */
const char *nd_pack(const char *path, const char *train_path, const char *val_path,
                    uint64_t *counts, double td)
{
    const char *why = NULL;
    FILE *f = fopen(path, "rb"), *out[2] = {fopen(train_path, "ab"), fopen(val_path, "ab")};
    Record *rec = NULL;
    Sample *sample = NULL;
    int16_t *score = NULL;
    size_t n = 0;
    uint32_t head[2];
    char magic[8];
    if (!f || !out[0] || !out[1])
        why = "cannot open the files";
    else if (fread(magic, 8, 1, f) != 1 || memcmp(magic, DATA_MAGIC, 8) ||
             fread(head, sizeof head, 1, f) != 1 || head[0] != sizeof(Record))
        why = "not a version 1 data file";
    else {
        fseek(f, 0, SEEK_END);
        long size = ftell(f) - 16;
        fseek(f, 16, SEEK_SET);
        n = (size_t)size / sizeof(Record);
        rec = malloc(n * sizeof *rec + 1);
        sample = malloc(n * sizeof *sample + 1);
        score = malloc(n * sizeof *score + 1);
        if (size % (long)sizeof(Record))
            why = "a cut-off record";
        else if (!rec || !sample || !score || fread(rec, sizeof *rec, n, f) != n)
            why = "cannot read the records";
    }
    for (size_t i = 0, end; !why && i < n; i = end) {
        uint64_t start = 0, key = 0;
        for (end = i; end < n && rec[end].game == rec[i].game; end++) {
            if (!rec[end].depth || rec[end].extra & REC_RANDOM)
                continue;
            if (!start)     /* the position after the random opening */
                start = key = position_key(&rec[end]);
            key = mix(key, (uint64_t)rec_move(&rec[end]) << 16 | (uint16_t)rec[end].score);
        }
        if (!key)       /* only REC_RANDOM records: the tree positions of tools/relabel.c */
            start = key = mix(position_key(&rec[i]), 13);
        counts[N_READ] += end - i;
        counts[N_GAMES]++;
        int fresh = first_time(key);
        if (fresh < 0)
            why = "more games than the table holds (SEEN_BITS)";
        if (!fresh)
            counts[N_COPIES]++;
        if (fresh != 1)
            continue;
        int val = mix(start, 7) % VAL_GAMES == 0;
        mix_scores(rec, i, end, td, score);
        size_t m = 0;
        for (size_t k = i; k < end; k++) {
            const Record *r = &rec[k];
            int kind = sort_record(r);
            if (kind < 0 || REC_RESULT(r) > 2 || popcount(r->occ) > 32) {
                why = "a damaged record";
                break;
            }
            if (kind == N_TRAIN && r->extra & REC_RANDOM) {
                fresh = first_time(mix(position_key(r), 11));
                if (fresh < 0) {
                    why = "more positions than the table holds (SEEN_BITS)";
                    break;
                }
                if (!fresh)
                    kind = N_REPEAT;
            }
            if (kind != N_TRAIN) {
                counts[kind]++;
                continue;
            }
            Sample *s = &sample[m++];
            memset(s, 0, sizeof *s);
            s->occ = r->occ;
            memcpy(s->pieces, r->pieces, 16);
            s->score = td > 0 ? score[k] : r->score;
            s->countdown = r->countdown;
            s->depth = r->depth;
            s->side = REC_SIDE(r);
            s->result = REC_RESULT(r);
            s->score_only = (r->extra & REC_RANDOM) != 0;
        }
        counts[val ? N_VAL : N_TRAIN] += m;
        if (!why && fwrite(sample, sizeof *sample, m, out[val]) != m)
            why = "cannot write (disk full?)";
    }
    for (int i = 0; i < 2; i++)
        if (out[i] && fclose(out[i]) && !why)
            why = "cannot write (disk full?)";
    if (f)
        fclose(f);
    free(rec);
    free(sample);
    free(score);
    return why;
}

/* Scores of samples idx[0..n), side to move's view: by the net at `path`, or
 * by the hand-written eval if path is NULL. Returns NULL or an error. */
const char *nd_eval(const char *path, const Sample *all, const int64_t *idx, int n, int32_t *score)
{
    static char err[256];
    nnue_unload();
    if (path && !nnue_load(path, err, sizeof err))
        return err;
    for (int i = 0; i < n; i++) {
        const Sample *s = &all[idx[i]];
        Pos p;
        memset(&p, 0, sizeof p);
        memset(p.board, EMPTY, sizeof p.board);
        p.all = s->occ;
        p.side = (int8_t)s->side;
        p.countdown = s->countdown;
        p.ep = -1;
        Bitboard b = s->occ;
        for (int j = 0; b; j++) {
            int sq = pop_lsb(&b), pc = s->pieces[j / 2] >> (j % 2 * 4) & 15;
            p.board[sq] = (uint8_t)pc;
            p.pcs[pc / 6][pc % 6] |= 1ULL << sq;
            p.occ[pc / 6] |= 1ULL << sq;
        }
        p.rkey = pos_rkey_scratch(&p);   /* the table of kept scores looks at it */
        score[i] = eval(&p, &nn, 0);
    }
    nnue_unload();
    return NULL;
}

/* Groups of positions whose scores mean the same: the countdown before the
 * drop, the number of pieces after it. */
#define ND_GROUPS 14
static int group_of(int countdown, int pieces)
{
    static const uint8_t BY_PIECES[33] = {4, 4, 4, 4, 5, 6, 7, 8, 8, 9, 9, 10, 10, 11, 11, 11,
        12, 12, 12, 12, 12, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13};
    return countdown ? nn_stack(countdown, pieces) : BY_PIECES[pieces];
}

void nd_groups(const Sample *all, const int64_t *idx, int n, int32_t *group)
{
    for (int i = 0; i < n; i++)
        group[i] = group_of(all[idx[i]].countdown, popcount(all[idx[i]].occ));
}

/* The first layer for the trainer on a CPU, where PyTorch does it on one core. idx is
 * [n][32], table [rows][h]; row number `none` is empty. nd_sum adds up the rows of the
 * samples lo..hi. nd_sum_back adds each sample's gradient to its rows, only those with
 * row % parts == part, so that threads with other parts never write the same row. */
void nd_sum(const int32_t *restrict idx, const float *restrict table, float *restrict out, int h, int none, int lo, int hi)
{
    for (int i = lo; i < hi; i++) {
        float *restrict o = out + (size_t)i * h;
        memset(o, 0, sizeof *o * h);
        for (int k = 0; k < 32; k++) {
            int r = idx[i * 32 + k];
            if (r == none)
                continue;
            const float *restrict w = table + (size_t)r * h;
            for (int j = 0; j < h; j++)
                o[j] += w[j];
        }
    }
}

void nd_sum_back(const int32_t *restrict idx, const float *restrict grad, float *restrict table, int h, int none, int n,
                 int part, int parts)
{
    for (int i = 0; i < n; i++)
        for (int k = 0; k < 32; k++) {
            int r = idx[i * 32 + k];
            if (r == none || r % parts != part)
                continue;
            const float *restrict g = grad + (size_t)i * h;
            float *restrict w = table + (size_t)r * h;
            for (int j = 0; j < h; j++)
                w[j] += g[j];
        }
}

/* Inputs and targets of samples idx[0..n). us and them are [n][32] feature
 * numbers, filled up with NN_INPUTS. The target is a win rate: the search
 * score through a sigmoid of width k[group], blended with the game result. The
 * score weighs `reach` when the search could see past the drop (or the drop
 * is over) and `far` when it could not (PROMPT 6.2). A score_only sample has
 * no result to blend. */
void nd_batch(const Sample *all, const int64_t *idx, int n, const float *k, float reach, float far,
              int32_t *us, int32_t *them, int32_t *count, int32_t *stack, float *target)
{
    for (int i = 0; i < n; i++) {
        const Sample *s = &all[idx[i]];
        int sq[32], pc[32], np = 0, king[2] = {0, 0};
        for (Bitboard b = s->occ; b; np++) {
            sq[np] = pop_lsb(&b);
            pc[np] = s->pieces[np / 2] >> (np % 2 * 4) & 15;
            if (!s->countdown)     /* as eval() shows it to the net */
                pc[np] = pos_worth(pc[np], sq[np]);
            if (pc[np] % 6 == KING)
                king[pc[np] / 6] = sq[np];
        }
        for (int half = 0; half < 2; half++) {
            int c = half ? !s->side : s->side;
            int32_t *out = (half ? them : us) + i * 32;
            int o = nn_orient(c, king[c]);
            int bucket = nn_king_bucket(king[c] ^ o, s->countdown == 0);
            for (int j = 0; j < 32; j++)
                out[j] = j < np ? nn_feature(c, bucket, o, pc[j], sq[j]) : NN_INPUTS;
        }
        count[i] = s->countdown;
        stack[i] = nn_stack(s->countdown, np);
        float w = s->score_only ? 1.0f : s->countdown > s->depth ? far : reach;
        target[i] = w / (1.0f + expf(-(float)s->score / k[group_of(s->countdown, np)])) + (1.0f - w) * s->result * 0.5f;
    }
}
