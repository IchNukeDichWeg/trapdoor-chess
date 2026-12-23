/* nnue.c -- loads a net and evaluates with it (nnue.h has the shape).
 *
 * The first layer is the sum of one row per piece. It is kept, not
 * recomputed, in two places of the caller's NNState, always with the board it
 * belongs to:
 *
 *   slots   the last position worked out at every ply of the search. The one
 *           a ply up is usually the parent, one move away.
 *   cache   one sum per perspective, king bucket and mirroring. It serves
 *           when the king bucket has changed, after the drop, and when no
 *           slot is close.
 *
 * Every use compares the boards and adds or takes away the pieces that
 * differ, so a stale entry costs time and never a wrong score, and the search
 * tells the net nothing but the ply.
 *
 * All arithmetic is on integers, so the NEON, AVX2 and plain versions give
 * the same score; symtest checks that against nnue_eval_ref. */
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nnue.h"
#ifdef __linux__
#include <sys/mman.h>
#define HUGE_ALIGN _Alignas(2 << 20)   /* a 2 MB page of its own */
#else
#define HUGE_ALIGN
#endif

#if defined(NN_PLAIN)          /* make plain: the C loops, for the tests */
#elif defined(__ARM_NEON) && defined(__ARM_FEATURE_DOTPROD)
#include <arm_neon.h>
#define USE_NEON 1
#elif defined(__AVX2__)
#include <immintrin.h>
#define USE_AVX2 1
#if defined(__AVX512F__) && defined(__AVX512BW__) && defined(__AVX512VL__)
#define USE_AVX512 1
#endif
#endif

#define ALIGN _Alignas(64)
#define BLOCK 32                             /* H is a multiple of it */

int nnue_loaded;

static int net_h;                            /* H of the loaded net */
static int32_t scale;
static const int16_t *ft;                    /* [NN_INPUTS][H] */
static int16_t *ft_own;                      /* the same if it is a copy, NULL if it is the built-in net */
static int16_t *count_row;                   /* [NN_COUNTS][H], the bias added in */
/* The weights lie in the order the sums read them, so all 16 and all 32
 * outputs grow side by side: w1 four inputs at a time, w2 input by input. */
typedef struct {
    ALIGN int8_t w1[2 * NN_MAX_H / 4][NN_L1][4];
#if USE_AVX512
    ALIGN int8_t w1_rows[NN_L1 * 2 * NN_MAX_H];    /* w1 again, output by output, 2 * H each */
#endif
    ALIGN int16_t w2[NN_L1][NN_L2];
#if USE_AVX2
    ALIGN int16_t w2_pairs[NN_L1 / 2][NN_L2][2];   /* w2 again, two inputs at a time for madd */
#endif
    ALIGN int16_t w3[NN_L2];
    int32_t b1[NN_L1], b2[NN_L2], b3;
    int two;            /* two groups of w1 can be added in 16 bits (take_stack) */
} Stack;
static Stack stacks[NN_STACKS];

static ALIGN const int16_t zeros[NN_MAX_H];

/* Scores of positions seen before: the upper 48 bits of the key and the
 * score. With v12k200_df2c80e038b1 it answers 18 % of the evaluations in the
 * searches of tools/speed.py (depth 13), mostly in the quiescence search.
 * That was before QsTT. The audit of 22.12.2026 counted 17 % there and 33 to
 * 40 % on 60 game positions. */
HUGE_ALIGN _Atomic uint64_t nnue_kept[NN_KEPT_SIZE];
static int net_id;                           /* counts the nets loaded */

/* ---- loading ----------------------------------------------------------- */

void nnue_unload(void)
{
    free(ft_own);
    free(count_row);
    ft = ft_own = count_row = NULL;
    nnue_loaded = 0;
}

static int take(const uint8_t **at, const uint8_t *end, void *out, size_t n)
{
    if ((size_t)(end - *at) < n)
        return 0;
    memcpy(out, *at, n);
    *at += n;
    return 1;
}

/* Largest first-layer sum the weights allow: 32 pieces, the bias and the
 * countdown. The trainer clips far below it; a file that could overflow 16
 * bits is refused, because its score would depend on the order of the sums. */
static int sums_fit(void)
{
    const int H = net_h;
    for (int i = 0; i < H; i++) {
        int most = 0, row = 0;
        for (int f = 0; f < NN_INPUTS; f++) {
            int w = abs(ft[(size_t)f * H + i]);
            most = w > most ? w : most;
        }
        for (int c = 0; c < NN_COUNTS; c++) {
            int w = abs(count_row[c * H + i]);
            row = w > row ? w : row;
        }
        if (most * 32 + row > 32767)
            return 0;
    }
    return 1;
}

/* One copy of the last layers from the file, where every weight matrix is
 * written output by output. The sums of the last two layers are 32 bits wide;
 * a file whose sums could be larger is refused (training stays below 3 % of
 * the range). */
static int take_stack(const uint8_t **at, const uint8_t *end, Stack *s)
{
    const int H = net_h;
    int8_t w1[2 * NN_MAX_H];
    int16_t w2[NN_L1];
    for (int i = 0; i < NN_L1; i++) {
        if (!take(at, end, w1, 2 * (size_t)H))
            return 0;
        for (int j = 0; j < 2 * H; j++)
            s->w1[j / 4][i][j % 4] = w1[j];
#if USE_AVX512
        memcpy(s->w1_rows + (size_t)i * 2 * H, w1, 2 * (size_t)H);
#endif
    }
    /* u is at most 127, so the four weights that meet in one 16-bit lane of two
     * groups must sum to 32767 / 127 = 258 or less */
    s->two = 1;
    for (int g = 0; g < 2 * H / 4; g += 2)
        for (int i = 0; i < NN_L1; i++)
            for (int p = 0; p < 4; p += 2)
                s->two &= abs(s->w1[g][i][p]) + abs(s->w1[g][i][p + 1]) +
                          abs(s->w1[g + 1][i][p]) + abs(s->w1[g + 1][i][p + 1]) <= 32767 / 127;
    if (!take(at, end, s->b1, sizeof s->b1))
        return 0;
    /* the dot products are far below 2^30 and the sum is clamped to
     * 0..NN_QH, so this only keeps it inside 32 bits */
    for (int i = 0; i < NN_L1; i++)
        s->b1[i] = s->b1[i] > 1 << 30 ? 1 << 30 : s->b1[i] < -(1 << 30) ? -(1 << 30) : s->b1[i];
    int64_t most[NN_L2 + 1] = {0};
    for (int i = 0; i < NN_L2; i++) {
        if (!take(at, end, w2, sizeof w2))
            return 0;
        for (int j = 0; j < NN_L1; j++) {
            s->w2[j][i] = w2[j];
            most[i] += (int64_t)abs(w2[j]) * NN_QH;
        }
    }
    if (!take(at, end, s->b2, sizeof s->b2) || !take(at, end, s->w3, sizeof s->w3) ||
        !take(at, end, &s->b3, sizeof s->b3))
        return 0;
#if USE_AVX2
    for (int j = 0; j < NN_L1; j++)
        for (int i = 0; i < NN_L2; i++)
            s->w2_pairs[j / 2][i][j % 2] = s->w2[j][i];
#endif
    for (int i = 0; i < NN_L2; i++) {
        most[i] += llabs((long long)s->b2[i]);
        most[NN_L2] += (int64_t)abs(s->w3[i]) * NN_QH;
    }
    most[NN_L2] += llabs((long long)s->b3);
    for (int i = 0; i <= NN_L2; i++)
        if (most[i] > INT32_MAX)
            return 0;
    return 1;
}

/* bytes of the weights in a file with this H */
static size_t body_size(size_t H)
{
    return (NN_INPUTS + 1 + NN_COUNTS) * H * sizeof(int16_t) +
           NN_STACKS * (NN_L1 * (2 * H + 4) + NN_L2 * (2 * NN_L1 + 4) + 2 * NN_L2 + 4);
}

/* file: the whole net file, len bytes; name is for the error text. stays: the bytes stay
 * where they are, so the first layer (4 MB) is read there and not copied. All engines that
 * run from one file then share these pages, in memory and in the cache of the CPU. */
static int load(const uint8_t *file, size_t len, const char *name, int stays, char *err, int errlen)
{
    NNHeader h;
    const char *why = NULL;
    nnue_unload();
    if (len >= sizeof h)
        memcpy(&h, file, sizeof h);
    if (len < sizeof h || memcmp(h.magic, NN_MAGIC, 8))
        why = "not a net file";
    else if (h.feature_set != NN_FEATURE_SET || h.inputs != NN_INPUTS || h.stacks != NN_STACKS ||
             h.l1 != NN_L1 || h.l2 != NN_L2 || !h.h || h.h > NN_MAX_H || h.h % BLOCK ||
             h.scale < 1 || h.scale > 10000)
        why = "a net of another shape";
    if (!why) {
        const int H = net_h = (int)h.h;
        scale = h.scale;
        size_t row = (size_t)H * sizeof(int16_t);
        const uint8_t *data = file + sizeof h;
        size_t size = body_size(h.h);
        int here = stays && (uintptr_t)data % 64 == 0;
        ft_own = here ? NULL : aligned_alloc(64, NN_INPUTS * row);
        ft = here ? (const int16_t *)(const void *)data : ft_own;
        count_row = aligned_alloc(64, NN_COUNTS * row);
        if (!ft || !count_row)
            why = "no memory for the net";
        else if (len - sizeof h != size)
            why = "the file has the wrong size";
        else {
            uint64_t hash = 0xCBF29CE484222325ULL;
            for (size_t i = 0; i < size; i++)
                hash = (hash ^ data[i]) * 0x100000001B3ULL;
            if (hash != h.hash)
                why = "the file is damaged (hash)";
        }
        if (!why) {
            const uint8_t *at = data, *end = data + size;
            int16_t bias[NN_MAX_H];
            if (ft_own)
                memcpy(ft_own, at, NN_INPUTS * row);
            at += NN_INPUTS * row;      /* the size was checked above */
            int ok = take(&at, end, bias, row) &&
                     take(&at, end, count_row, NN_COUNTS * row);
            memset(stacks, 0, sizeof stacks);
            for (int s = 0; s < NN_STACKS; s++)
                ok = ok && take_stack(&at, end, &stacks[s]);
            for (int c = 0; ok && c < NN_COUNTS; c++)
                for (int i = 0; i < H; i++) {
                    int v = count_row[c * H + i] + bias[i];
                    ok &= v >= -32767 && v <= 32767;
                    count_row[c * H + i] = (int16_t)v;
                }
            if (!ok || at != end || !sums_fit())
                why = "weights out of range";
        }
    }
    if (why) {
        nnue_unload();
        return snprintf(err, errlen, "%s: %s", name, why), 0;
    }
#ifdef __linux__
    madvise(nnue_kept, sizeof nnue_kept, MADV_HUGEPAGE);   /* before the first write */
#endif
    for (int i = 0; i < NN_KEPT_SIZE; i++)
        atomic_store_explicit(&nnue_kept[i], 0, memory_order_relaxed);
    net_id++;
    nnue_loaded = 1;
    return 1;
}

int nnue_load(const char *path, char *err, int errlen)
{
    nnue_unload();
    FILE *f = fopen(path, "rb");
    if (!f)
        return snprintf(err, errlen, "cannot open %s", path), 0;
    size_t most = sizeof(NNHeader) + body_size(NN_MAX_H) + 1;   /* a longer file is wrong anyway */
    uint8_t *file = malloc(most);
    int ok = file ? load(file, fread(file, 1, most, f), path, 0, err, errlen)
                  : (snprintf(err, errlen, "%s: no memory for the net", path), 0);
    free(file);
    fclose(f);
    return ok;
}

int nnue_load_builtin(char *err, int errlen)
{
    extern const uint8_t net_builtin[], net_builtin_end[];   /* net.S */
    return load(net_builtin, (size_t)(net_builtin_end - net_builtin), NN_BUILTIN, 1, err, errlen);
}

/* makes st empty, with nothing in it from the net before. The countdown is
 * always 0 after the drop, so the sums of those king buckets start with its
 * row in them and activate() adds nothing. */
static void start_state(NNState *st)
{
    memset(st->cache, 0, sizeof st->cache);  /* sum 0 for an empty board */
    for (int c = 0; c < 2; c++)
        for (int b = NN_BUCKETS_PRE; b < NN_BUCKETS; b++)
            for (int m = 0; m < 2; m++)
                memcpy(st->cache[c][b][m].v, count_row, (size_t)net_h * sizeof *count_row);
    for (int i = 0; i < 2 * NN_BUCKETS * 2; i++)
        memset((&st->cache[0][0][0])[i].board, EMPTY, 64);
    for (int i = 0; i < NN_MAX_PLY; i++) {
        memset(st->slots[i].board, EMPTY, 64);
        st->slots[i].view[0] = st->slots[i].view[1] = -1;
    }
    st->net_id = net_id;
}

/* ---- first layer ------------------------------------------------------- */

/* The functions of an evaluation take H as an argument and are compiled twice:
 * for a net with H 256, where every loop has a fixed length, and for any H. */
#define INLINE static inline __attribute__((always_inline))
#define FAST_H 256

typedef struct { int bucket, orient; } View;

static inline View view_of(const Pos *p, int c)
{
    int ksq = lsb(p->pcs[c][KING]), o = nn_orient(c, ksq);
    return (View){nn_king_bucket(ksq ^ o, p->countdown == 0), o};
}

/* A piece's row for one perspective: the same index as nn_feature, with the
 * divisions by 6 done once. An empty square gets some row, which no caller uses. */
typedef struct { const int16_t *base; const uint8_t *own; int orient; } Rows;

INLINE Rows rows_of(const int H, int c, View w)
{
    static const uint8_t OWN[2][EMPTY + 1] = {
        {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 0}, {6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 0}};
    return (Rows){ft + (size_t)w.bucket * 768 * H, OWN[c], w.orient};
}

INLINE const int16_t *row(const int H, const Rows *r, int pc, int sq)
{
    return r->base + (size_t)(r->own[pc] * 64 + (sq ^ r->orient)) * H;
}

/* out and also = in + the rows add[] - the rows sub[]; all three may be the
 * same. A piece of the sum that fits the registers takes every row before the
 * next piece, so v is read and written once, however many rows there are. */
#if USE_AVX512
typedef uint16_t Vec __attribute__((vector_size(64), aligned(2), may_alias));
#else
typedef uint16_t Vec __attribute__((vector_size(32), aligned(2), may_alias));
#endif
#define LANES ((int)(sizeof(Vec) / sizeof(int16_t)))
#define VEC(v, i) (*(Vec *)((int16_t *)(v) + (i)))
#define TILE (BLOCK * 2)
#define VECS (TILE * 2 / (int)sizeof(Vec))

INLINE void change(const int H, int16_t *out, int16_t *also, const int16_t *in,
                   const int16_t *const *add, int na, const int16_t *const *sub, int ns)
{
    for (int i = 0; i < H; i += BLOCK) {
        Vec t[VECS];
        if (H - i >= TILE) {
            memcpy(t, in + i, sizeof t);
            for (int k = 0; k < na; k++)
                for (int j = 0; j < VECS; j++)
                    t[j] += ((const Vec *)(add[k] + i))[j];
            for (int k = 0; k < ns; k++)
                for (int j = 0; j < VECS; j++)
                    t[j] -= ((const Vec *)(sub[k] + i))[j];
            memcpy(out + i, t, sizeof t);
            memcpy(also + i, t, sizeof t);
            i += BLOCK;
        } else {            /* H is an odd number of blocks: the last one */
            memcpy(t, in + i, sizeof t / 2);
            for (int k = 0; k < na; k++)
                for (int j = 0; j < VECS / 2; j++)
                    t[j] += ((const Vec *)(add[k] + i))[j];
            for (int k = 0; k < ns; k++)
                for (int j = 0; j < VECS / 2; j++)
                    t[j] -= ((const Vec *)(sub[k] + i))[j];
            memcpy(out + i, t, sizeof t / 2);
            memcpy(also + i, t, sizeof t / 2);
        }
    }
}

/* the squares on which two boards differ */
static inline Bitboard board_diff(const uint8_t *a, const uint8_t *b)
{
#if USE_NEON
    static const uint8_t BIT[16] = {1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128};
    const uint8x16_t bit = vld1q_u8(BIT);
    uint8x16_t d[4];
    for (int i = 0; i < 4; i++)
        d[i] = vbicq_u8(bit, vceqq_u8(vld1q_u8(a + 16 * i), vld1q_u8(b + 16 * i)));
    uint8x16_t s = vpaddq_u8(vpaddq_u8(d[0], d[1]), vpaddq_u8(d[2], d[3]));
    return vgetq_lane_u64(vreinterpretq_u64_u8(vpaddq_u8(s, s)), 0);
#elif USE_AVX2
    uint32_t same[2];
    for (int i = 0; i < 2; i++)
        same[i] = (uint32_t)_mm256_movemask_epi8(
            _mm256_cmpeq_epi8(_mm256_loadu_si256((const __m256i *)(a + 32 * i)),
                              _mm256_loadu_si256((const __m256i *)(b + 32 * i))));
    return ~((Bitboard)same[1] << 32 | same[0]);
#else
    Bitboard d = 0;
    for (int sq = 0; sq < 64; sq++)
        d |= (Bitboard)(a[sq] != b[sq]) << sq;
    return d;
#endif
}

/* out and also = in + the rows that turn board `from` into `to` on the squares
 * d; all three may be the same. The lists grow without a branch on what stands on a square,
 * and up to two new pieces and four old ones share one loop with rows of zeros
 * in the free places: both are faster than branches the CPU cannot predict. */
INLINE void update_h(const int H, int16_t *out, int16_t *also, const int16_t *in, const uint8_t *from,
                     const uint8_t *to, Bitboard d, int c, View w)
{
    const int16_t *add[66], *sub[68];
    const Rows r = rows_of(H, c, w);
    int na = 0, ns = 0;
    while (d) {
        int sq = pop_lsb(&d), old = from[sq], now = to[sq];
        sub[ns] = row(H, &r, old, sq);
        ns += old != EMPTY;
        add[na] = row(H, &r, now, sq);
        na += now != EMPTY;
    }
    if (na <= 2 && ns <= 4) {
        add[na] = add[na + 1] = sub[ns] = sub[ns + 1] = sub[ns + 2] = sub[ns + 3] = zeros;
        const int16_t *a0 = add[0], *a1 = add[1];
        const int16_t *s0 = sub[0], *s1 = sub[1], *s2 = sub[2], *s3 = sub[3];
        for (int i = 0; i < H; i += LANES) {
            Vec t = VEC(in, i) + VEC(a0, i) + VEC(a1, i) -
                    (VEC(s0, i) + VEC(s1, i) + (VEC(s2, i) + VEC(s3, i)));
            VEC(out, i) = t;
            if (also != out)
                VEC(also, i) = t;
        }
        return;
    }
    change(H, out, also, in, add, na, sub, ns);
}

static inline __attribute__((always_inline)) void update_fast(int16_t *out, int16_t *also, const int16_t *in, const uint8_t *from, const uint8_t *to,
                        Bitboard d, int c, View w)
{
    update_h(FAST_H, out, also, in, from, to, d, c, w);
}

static void update_any(int16_t *out, int16_t *also, const int16_t *in, const uint8_t *from, const uint8_t *to,
                       Bitboard d, int c, View w)
{
    update_h(net_h, out, also, in, from, to, d, c, w);
}

/* the same when one piece went from src to dst, the usual case; out may be in.
 * Without a capture the second row to take away is all zeros, which is faster
 * than a branch the CPU cannot predict. */
INLINE void update_move(const int H, int16_t *out, const int16_t *in,
                        const uint8_t *from, const uint8_t *to, int src, int dst, int c, View w)
{
    const Rows r = rows_of(H, c, w);
    const int16_t *a = row(H, &r, to[dst], dst), *s = row(H, &r, from[src], src);
    const int16_t *x = from[dst] == EMPTY ? zeros : row(H, &r, from[dst], dst);
    for (int i = 0; i < H; i += LANES)
        VEC(out, i) = VEC(in, i) + VEC(a, i) - (VEC(s, i) + VEC(x, i));
}

/* fills st->slots[ply] for p */
INLINE const NNSlot *sums(const int H, const Pos *p, NNState *st, int ply)
{
    void (*const update)(int16_t *, int16_t *, const int16_t *, const uint8_t *, const uint8_t *, Bitboard,
                         int, View) = H == FAST_H ? update_fast : update_any;
    NNSlot *me = &st->slots[ply], *near = me;
    Bitboard d = board_diff(me->board, p->board);
    if (ply) {
        Bitboard e = board_diff(st->slots[ply - 1].board, p->board);
        if (popcount(e) <= popcount(d)) {
            d = e;
            near = &st->slots[ply - 1];
        }
    }
    /* one move from the parent: two squares, one of them empty now. The same
     * from the last position at this ply: its move went to another square. */
    int n = popcount(d), move = 0, src = 0, dst = 0;
    if (n == 2) {
        int a = lsb(d), b = lsb(d & (d - 1));
        src = p->board[a] == EMPTY ? a : b;
        dst = a ^ b ^ src;
        move = p->board[src] == EMPTY && p->board[dst] != EMPTY && near->board[src] != EMPTY;
    }
    for (int c = 0; c < 2; c++) {
        View w = view_of(p, c);
        int view = w.bucket * 2 + (w.orient & 1);
        if (near->view[c] == view && move)
            update_move(H, me->v[c], near->v[c], near->board, p->board, src, dst, c, w);
        else if (near->view[c] == view && n <= 6)
            update(me->v[c], me->v[c], near->v[c], near->board, p->board, d, c, w);
        else {
            NNCached *k = &st->cache[c][w.bucket][w.orient & 1];
            update(k->v, me->v[c], k->v, k->board, p->board, board_diff(k->board, p->board), c, w);
            memcpy(k->board, p->board, 64);
        }
        me->view[c] = (int8_t)view;
    }
    memcpy(me->board, p->board, 64);
    return me;
}

/* clamp to 0..QA, square, scale to 0..QU; cd NULL = its row is in v already */
INLINE void activate(const int H, const int16_t *v, const int16_t *cd, uint8_t *out)
{
#if USE_NEON
    for (int i = 0; i < H; i += 16) {
        /* narrowing with saturation is the clamp to 0..255 */
        uint8x16_t x = vqmovun_high_s16(
            vqmovun_s16(cd ? vaddq_s16(vld1q_s16(v + i), vld1q_s16(cd + i)) : vld1q_s16(v + i)),
            cd ? vaddq_s16(vld1q_s16(v + i + 8), vld1q_s16(cd + i + 8)) : vld1q_s16(v + i + 8));
        uint16x8_t lo = vmull_u8(vget_low_u8(x), vget_low_u8(x)), hi = vmull_high_u8(x, x);
        /* the upper bytes are the squares >> 8 */
        x = vuzp2q_u8(vreinterpretq_u8_u16(lo), vreinterpretq_u8_u16(hi));
        vst1q_u8(out + i, vshrq_n_u8(x, 1));
    }
#elif USE_AVX512
    const __m512i zero = _mm512_setzero_si512(), one = _mm512_set1_epi16(NN_QA);
    for (int i = 0; i < H; i += 32) {
        __m512i a = _mm512_load_si512(v + i);
        if (cd)
            a = _mm512_add_epi16(a, _mm512_load_si512(cd + i));
        a = _mm512_min_epi16(_mm512_max_epi16(a, zero), one);
        _mm256_store_si256((__m256i *)(out + i),
                           _mm512_cvtepi16_epi8(_mm512_srli_epi16(_mm512_mullo_epi16(a, a), 9)));
    }
#elif USE_AVX2
    const __m256i zero = _mm256_setzero_si256(), one = _mm256_set1_epi16(NN_QA);
    for (int i = 0; i < H; i += 32) {
        __m256i a = _mm256_load_si256((const __m256i *)(v + i));
        __m256i b = _mm256_load_si256((const __m256i *)(v + i + 16));
        if (cd) {
            a = _mm256_add_epi16(a, _mm256_load_si256((const __m256i *)(cd + i)));
            b = _mm256_add_epi16(b, _mm256_load_si256((const __m256i *)(cd + i + 16)));
        }
        a = _mm256_min_epi16(_mm256_max_epi16(a, zero), one);
        b = _mm256_min_epi16(_mm256_max_epi16(b, zero), one);
        a = _mm256_srli_epi16(_mm256_mullo_epi16(a, a), 9);
        b = _mm256_srli_epi16(_mm256_mullo_epi16(b, b), 9);
        /* packus works in two halves; the permute puts them in order */
        _mm256_store_si256((__m256i *)(out + i),
                           _mm256_permute4x64_epi64(_mm256_packus_epi16(a, b), 0xD8));
    }
#else
    for (int i = 0; i < H; i++) {
        int a = v[i] + (cd ? cd[i] : 0);
        a = a < 0 ? 0 : a > NN_QA ? NN_QA : a;
        out[i] = (uint8_t)(a * a >> 9);
    }
#endif
}

/* ---- the small layers --------------------------------------------------- */

/* out[i] += the sum over j of u[j] * w[j][i]. u is 0..127, so the 16-bit
 * pairs of AVX2's maddubs cannot saturate. Four inputs go into one 32-bit
 * lane. The sums are spread over several registers, because an addition has to
 * wait for the one before it in the same register.
 *
 * AVX-512 has 32 registers, one for each output, and reads the weights output
 * by output: a weight is read by the instruction that uses it and no input has
 * to be broadcast, so half as many loads as with four inputs at a time. */
INLINE void layer1(const int H, const uint8_t *u, const Stack *st, int32_t *out)
{
    const int two = st->two;
    (void)two;
#if !USE_AVX512
    const int8_t (*w)[NN_L1][4] = st->w1;
#endif
#if USE_NEON
    int32x4_t a[4][4];
    for (int k = 0; k < 4; k++)
        for (int i = 0; i < 4; i++)
            a[k][i] = vdupq_n_s32(0);
    for (int g = 0; g < 2 * H / 4; g += 4) {
        int8x16_t x = vreinterpretq_s8_u8(vld1q_u8(u + 4 * g));
#define GROUP(k) \
        a[k][0] = vdotq_laneq_s32(a[k][0], vld1q_s8(w[g + k][0]), x, k); \
        a[k][1] = vdotq_laneq_s32(a[k][1], vld1q_s8(w[g + k][4]), x, k); \
        a[k][2] = vdotq_laneq_s32(a[k][2], vld1q_s8(w[g + k][8]), x, k); \
        a[k][3] = vdotq_laneq_s32(a[k][3], vld1q_s8(w[g + k][12]), x, k);
        GROUP(0) GROUP(1) GROUP(2) GROUP(3)
#undef GROUP
    }
    for (int i = 0; i < 4; i++) {
        int32x4_t s = vaddq_s32(vaddq_s32(a[0][i], a[1][i]), vaddq_s32(a[2][i], a[3][i]));
        vst1q_s32(out + 4 * i, vaddq_s32(vld1q_s32(out + 4 * i), s));
    }
#elif USE_AVX512
    __m512i a[NN_L1], t[8], q[4];
    for (int i = 0; i < NN_L1; i++)
        a[i] = _mm512_setzero_si512();
    for (int j = 0; j < 2 * H; j += 64) {
        __m512i x = _mm512_load_si512(u + j);
        for (int i = 0; i < NN_L1; i++) {
            __m512i y = _mm512_load_si512(st->w1_rows + i * 2 * H + j);
#ifdef __AVX512VNNI__
            a[i] = _mm512_dpbusd_epi32(a[i], x, y);
#else
            a[i] = _mm512_add_epi32(a[i], _mm512_madd_epi16(_mm512_maddubs_epi16(x, y), _mm512_set1_epi16(1)));
#endif
        }
    }
    /* the 16 registers added up, each into its own lane of one register */
    for (int i = 0; i < 8; i++)
        t[i] = _mm512_add_epi32(_mm512_unpacklo_epi32(a[2 * i], a[2 * i + 1]),
                                _mm512_unpackhi_epi32(a[2 * i], a[2 * i + 1]));
    for (int i = 0; i < 4; i++)
        q[i] = _mm512_add_epi32(_mm512_unpacklo_epi64(t[2 * i], t[2 * i + 1]),
                                _mm512_unpackhi_epi64(t[2 * i], t[2 * i + 1]));
    /* q[i] has outputs 4i to 4i + 3, each split over its four quarters */
    __m512i lo = _mm512_add_epi32(_mm512_shuffle_i32x4(q[0], q[1], 0x44), _mm512_shuffle_i32x4(q[0], q[1], 0xEE));
    __m512i hi = _mm512_add_epi32(_mm512_shuffle_i32x4(q[2], q[3], 0x44), _mm512_shuffle_i32x4(q[2], q[3], 0xEE));
    __m512i s = _mm512_add_epi32(_mm512_shuffle_i32x4(lo, hi, 0x88), _mm512_shuffle_i32x4(lo, hi, 0xDD));
    _mm512_storeu_si512(out, _mm512_add_epi32(_mm512_loadu_si512(out), s));
#elif USE_AVX2
#ifndef __AVXVNNI__
    const __m256i ones = _mm256_set1_epi16(1);
#endif
    __m256i a[4][2];
    for (int k = 0; k < 4; k++)
        a[k][0] = a[k][1] = _mm256_setzero_si256();
#ifndef __AVXVNNI__
    if (two)
        for (int g = 0; g < 2 * H / 4; g += 8)
            for (int k = 0; k < 4; k++) {
                int32_t four, next;
                memcpy(&four, u + 4 * (g + 2 * k), 4);
                memcpy(&next, u + 4 * (g + 2 * k + 1), 4);
                __m256i x = _mm256_set1_epi32(four), z = _mm256_set1_epi32(next);
                for (int i = 0; i < 2; i++) {
                    __m256i t = _mm256_add_epi16(
                        _mm256_maddubs_epi16(x, _mm256_load_si256((const __m256i *)w[g + 2 * k][8 * i])),
                        _mm256_maddubs_epi16(z, _mm256_load_si256((const __m256i *)w[g + 2 * k + 1][8 * i])));
                    a[k][i] = _mm256_add_epi32(a[k][i], _mm256_madd_epi16(t, ones));
                }
            }
    else
#endif
    for (int g = 0; g < 2 * H / 4; g += 4)
        for (int k = 0; k < 4; k++) {
            int32_t four;
            memcpy(&four, u + 4 * (g + k), 4);
            __m256i x = _mm256_set1_epi32(four);
            for (int i = 0; i < 2; i++) {
                __m256i y = _mm256_load_si256((const __m256i *)w[g + k][8 * i]);
#ifdef __AVXVNNI__
                a[k][i] = _mm256_dpbusd_avx_epi32(a[k][i], x, y);
#else
                a[k][i] = _mm256_add_epi32(a[k][i], _mm256_madd_epi16(_mm256_maddubs_epi16(x, y), ones));
#endif
            }
        }
    for (int i = 0; i < 2; i++) {
        __m256i s = _mm256_add_epi32(_mm256_add_epi32(a[0][i], a[1][i]),
                                     _mm256_add_epi32(a[2][i], a[3][i]));
        __m256i *o = (__m256i *)(out + 8 * i);
        _mm256_storeu_si256(o, _mm256_add_epi32(_mm256_loadu_si256(o), s));
    }
#else
    for (int j = 0; j < 2 * H; j++)
        for (int i = 0; i < NN_L1; i++)
            out[i] += u[j] * w[j / 4][i][j % 4];
#endif
}

#if USE_AVX2
/* The second and third layer. madd multiplies 16-bit pairs and adds each pair, in one
 * instruction; compilers widen every number to 32 bits first. take_stack has checked
 * that no sum leaves 32 bits. Returns the last sum, without b3. */
INLINE int32_t layers23(const int32_t *s1, const Stack *st)
{
#if USE_AVX512
    const __m512i zero512 = _mm512_setzero_si512(), top512 = _mm512_set1_epi32(NN_QH);
    __m512i in = _mm512_min_epi32(_mm512_max_epi32(_mm512_loadu_si512(s1), zero512), top512);
    ALIGN int32_t pair[NN_L1 / 2];      /* two inputs of 16 bits each */
    _mm256_store_si256((__m256i *)pair, _mm512_cvtepi32_epi16(in));
    __m512i s0 = _mm512_loadu_si512(st->b2), s1b = _mm512_loadu_si512(st->b2 + 16);
    for (int j = 0; j < NN_L1 / 2; j++) {
        __m512i x = _mm512_set1_epi32(pair[j]);
        __m512i y0 = _mm512_load_si512(st->w2_pairs[j][0]), y1 = _mm512_load_si512(st->w2_pairs[j][16]);
#ifdef __AVX512VNNI__
        s0 = _mm512_dpwssd_epi32(s0, x, y0);
        s1b = _mm512_dpwssd_epi32(s1b, x, y1);
#else
        s0 = _mm512_add_epi32(s0, _mm512_madd_epi16(x, y0));
        s1b = _mm512_add_epi32(s1b, _mm512_madd_epi16(x, y1));
#endif
    }
    s0 = _mm512_min_epi32(_mm512_srli_epi32(_mm512_max_epi32(s0, zero512), 9), top512);
    s1b = _mm512_min_epi32(_mm512_srli_epi32(_mm512_max_epi32(s1b, zero512), 9), top512);
    _Static_assert(NN_QC == 1 << 9, "the shift above");
    __m512i h = _mm512_inserti64x4(_mm512_castsi256_si512(_mm512_cvtepi32_epi16(s0)), _mm512_cvtepi32_epi16(s1b), 1);
    return _mm512_reduce_add_epi32(_mm512_madd_epi16(h, _mm512_load_si512(st->w3)));
#else
    const __m256i zero = _mm256_setzero_si256(), top = _mm256_set1_epi32(NN_QH);
    __m256i lo = _mm256_loadu_si256((const __m256i *)s1), hi = _mm256_loadu_si256((const __m256i *)(s1 + 8));
    lo = _mm256_min_epi32(_mm256_max_epi32(lo, zero), top);
    hi = _mm256_min_epi32(_mm256_max_epi32(hi, zero), top);
    ALIGN int32_t pair[NN_L1 / 2];      /* two inputs of 16 bits each */
    _mm256_store_si256((__m256i *)pair, _mm256_permute4x64_epi64(_mm256_packus_epi32(lo, hi), 0xD8));
    __m256i s[4], sum;
    for (int i = 0; i < 4; i++)
        s[i] = _mm256_loadu_si256((const __m256i *)(st->b2 + 8 * i));
    for (int j = 0; j < NN_L1 / 2; j++) {
        __m256i x = _mm256_set1_epi32(pair[j]);
        for (int i = 0; i < 4; i++)
            s[i] = _mm256_add_epi32(s[i], _mm256_madd_epi16(
                x, _mm256_load_si256((const __m256i *)st->w2_pairs[j][8 * i])));
    }
    for (int i = 0; i < 4; i++)
        s[i] = _mm256_min_epi32(_mm256_srli_epi32(_mm256_max_epi32(s[i], zero), 9), top);
    _Static_assert(NN_QC == 1 << 9, "the shift above");
    /* packus leaves the quarters in the order 0 2 1 3, so they go back in place */
    __m256i a = _mm256_permute4x64_epi64(_mm256_packus_epi32(s[0], s[1]), 0xD8);
    __m256i b = _mm256_permute4x64_epi64(_mm256_packus_epi32(s[2], s[3]), 0xD8);
    sum = _mm256_add_epi32(_mm256_madd_epi16(a, _mm256_load_si256((const __m256i *)st->w3)),
                           _mm256_madd_epi16(b, _mm256_load_si256((const __m256i *)(st->w3 + 16))));
    __m128i q = _mm_add_epi32(_mm256_castsi256_si128(sum), _mm256_extracti128_si256(sum, 1));
    q = _mm_add_epi32(q, _mm_shuffle_epi32(q, 0x4E));
    q = _mm_add_epi32(q, _mm_shuffle_epi32(q, 0xB1));
    return _mm_cvtsi128_si32(q);
#endif
}
#endif

/* u is the side to move's half, then the other's. Without AVX2 the loops over 16 and 32
 * outputs are left to the compiler, which turns them into vector code. */
INLINE int small_layers(const int H, const uint8_t *u, const Stack *st)
{
    int32_t s1[NN_L1], s3 = st->b3;
    memcpy(s1, st->b1, sizeof s1);
    layer1(H, u, st, s1);
#if USE_AVX2
    s3 += layers23(s1, st);
#else
    int32_t s2[NN_L2];
    int16_t h1[NN_L1], h2[NN_L2];
    memcpy(s2, st->b2, sizeof s2);
    for (int i = 0; i < NN_L1; i++)
        h1[i] = (int16_t)(s1[i] < 0 ? 0 : s1[i] > NN_QH ? NN_QH : s1[i]);
    for (int j = 0; j < NN_L1; j++)
        for (int i = 0; i < NN_L2; i++)
            s2[i] += h1[j] * st->w2[j][i];
    for (int i = 0; i < NN_L2; i++) {
        int32_t v = s2[i] < 0 ? 0 : s2[i] / NN_QC;
        h2[i] = (int16_t)(v > NN_QH ? NN_QH : v);
    }
    for (int i = 0; i < NN_L2; i++)
        s3 += h2[i] * st->w3[i];
#endif
    int64_t v = (int64_t)s3 * scale / ((int64_t)NN_QH * NN_QC);
    return (int)(v > NN_MAX_SCORE ? NN_MAX_SCORE : v < -NN_MAX_SCORE ? -NN_MAX_SCORE : v);
}

INLINE int eval_h(const int H, const Pos *p, NNState *st, int ply)
{
    ALIGN uint8_t u[2 * NN_MAX_H];
    const NNSlot *s = sums(H, p, st, ply);
    if (p->countdown) {
        const int16_t *cd = count_row + p->countdown * H;
        activate(H, s->v[p->side], cd, u);
        activate(H, s->v[!p->side], cd, u + H);
    } else {
        activate(H, s->v[p->side], NULL, u);
        activate(H, s->v[!p->side], NULL, u + H);
    }
    return small_layers(H, u, &stacks[nn_stack(p->countdown, popcount(p->all))]);
}

int nnue_eval(const Pos *p, NNState *st, int ply)
{
    if (st->net_id != net_id)
        start_state(st);
    return net_h == FAST_H ? eval_h(FAST_H, p, st, ply) : eval_h(net_h, p, st, ply);
}

int nnue_eval_kept(const Pos *p, NNState *st, int ply)
{
    uint64_t key = pos_tt_key(p);
    _Atomic uint64_t *e = &nnue_kept[key & (NN_KEPT_SIZE - 1)];
    uint64_t old = atomic_load_explicit(e, memory_order_relaxed);
    if ((old ^ key) >> 16 == 0)
        return (int16_t)old;
    int s = nnue_eval(p, st, ply);
    atomic_store_explicit(e, (key & ~0xFFFFULL) | (uint16_t)s, memory_order_relaxed);
    return s;
}

int nnue_eval_ref(const Pos *p)
{
    const int H = net_h;
    int32_t in[2 * NN_MAX_H];
    for (int half = 0; half < 2; half++) {
        int c = half ? !p->side : p->side;
        View w = view_of(p, c);
        for (int i = 0; i < H; i++) {
            int a = count_row[p->countdown * H + i];
            for (int sq = 0; sq < 64; sq++)
                if (p->board[sq] != EMPTY)
                    a += ft[(size_t)nn_feature(c, w.bucket, w.orient, p->board[sq], sq) * H + i];
            a = a < 0 ? 0 : a > NN_QA ? NN_QA : a;
            in[half * H + i] = a * a / 512;
        }
    }
    int s = nn_stack(p->countdown, popcount(p->all));
    int64_t h1[NN_L1], h2[NN_L2], v;
    for (int i = 0; i < NN_L1; i++) {
        v = stacks[s].b1[i];
        for (int j = 0; j < 2 * H; j++)
            v += in[j] * stacks[s].w1[j / 4][i][j % 4];
        h1[i] = v < 0 ? 0 : v > NN_QH ? NN_QH : v;
    }
    for (int i = 0; i < NN_L2; i++) {
        v = stacks[s].b2[i];
        for (int j = 0; j < NN_L1; j++)
            v += h1[j] * stacks[s].w2[j][i];
        v /= NN_QC;
        h2[i] = v < 0 ? 0 : v > NN_QH ? NN_QH : v;
    }
    v = stacks[s].b3;
    for (int i = 0; i < NN_L2; i++)
        v += h2[i] * stacks[s].w3[i];
    v = v * scale / ((int64_t)NN_QH * NN_QC);
    return (int)(v > NN_MAX_SCORE ? NN_MAX_SCORE : v < -NN_MAX_SCORE ? -NN_MAX_SCORE : v);
}
