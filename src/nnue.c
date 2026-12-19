/* nnue.c -- loads a net and evaluates with it (nnue.h has the shape).
 *
 * The first layer is the sum of one row per piece. It is kept, not
 * recomputed: for every perspective, king bucket and mirroring there is one
 * cached sum with the piece sets it belongs to. An evaluation compares them
 * with the board and adds or takes away only the pieces that differ. The
 * search walks the tree depth first, so that is a few pieces, and nothing in
 * the search has to know about it. The drop and a king move that changes the
 * bucket need no special case: they use another entry.
 *
 * All arithmetic is on integers, so the NEON, AVX2 and plain versions give
 * the same score; symtest checks that against nnue_eval_ref. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nnue.h"

#if defined(__ARM_NEON) && defined(__ARM_FEATURE_DOTPROD)
#include <arm_neon.h>
#define USE_NEON 1
#elif defined(__AVX2__)
#include <immintrin.h>
#define USE_AVX2 1
#endif

#define ALIGN _Alignas(64)

int nnue_loaded;

static int H;
static int32_t scale;
static int16_t *ft;                          /* [NN_INPUTS][H] */
static int16_t *count_row;                   /* [NN_COUNTS][H], the bias added in */
static struct {
    ALIGN int8_t w1[NN_L1][2 * NN_MAX_H];
    int32_t b1[NN_L1];
    ALIGN int16_t w2[NN_L2][NN_L1];
    int32_t b2[NN_L2];
    ALIGN int16_t w3[NN_L2];
    int32_t b3;
} stacks[NN_STACKS];

typedef struct {
    ALIGN int16_t v[NN_MAX_H];
    Bitboard pcs[2][6];                      /* the pieces v is the sum of */
} Cached;
static Cached cache[2][NN_BUCKETS][2];       /* [perspective][bucket][mirrored] */

/* ---- loading ----------------------------------------------------------- */

void nnue_unload(void)
{
    free(ft);
    free(count_row);
    ft = count_row = NULL;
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

int nnue_load(const char *path, char *err, int errlen)
{
    NNHeader h;
    uint8_t *data = NULL;
    const char *why = NULL;
    nnue_unload();
    FILE *f = fopen(path, "rb");
    if (!f)
        return snprintf(err, errlen, "cannot open %s", path), 0;
    if (fread(&h, sizeof h, 1, f) != 1 || memcmp(h.magic, NN_MAGIC, 8))
        why = "not a net file";
    else if (h.feature_set != NN_FEATURE_SET || h.inputs != NN_INPUTS || h.stacks != NN_STACKS ||
             h.l1 != NN_L1 || h.l2 != NN_L2 || !h.h || h.h > NN_MAX_H || h.h % 32 ||
             h.scale < 1 || h.scale > 10000)
        why = "a net of another shape";
    if (!why) {
        H = (int)h.h;
        scale = h.scale;
        size_t row = (size_t)H * sizeof(int16_t);
        size_t stack = NN_L1 * (2 * (size_t)H + 4) + NN_L2 * (2 * NN_L1 + 4) + 2 * NN_L2 + 4;
        size_t size = (NN_INPUTS + 1 + NN_COUNTS) * row + NN_STACKS * stack;
        data = malloc(size + 1);
        ft = aligned_alloc(64, NN_INPUTS * row);
        count_row = aligned_alloc(64, NN_COUNTS * row);
        if (!data || !ft || !count_row)
            why = "no memory for the net";
        else if (fread(data, 1, size + 1, f) != size)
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
            int ok = take(&at, end, ft, NN_INPUTS * row) && take(&at, end, bias, row) &&
                     take(&at, end, count_row, NN_COUNTS * row);
            memset(stacks, 0, sizeof stacks);
            for (int s = 0; s < NN_STACKS; s++) {
                for (int i = 0; i < NN_L1; i++)
                    ok &= take(&at, end, stacks[s].w1[i], 2 * (size_t)H);
                ok &= take(&at, end, stacks[s].b1, sizeof stacks[s].b1) &&
                      take(&at, end, stacks[s].w2, sizeof stacks[s].w2) &&
                      take(&at, end, stacks[s].b2, sizeof stacks[s].b2) &&
                      take(&at, end, stacks[s].w3, sizeof stacks[s].w3) &&
                      take(&at, end, &stacks[s].b3, sizeof stacks[s].b3);
            }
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
    free(data);
    fclose(f);
    if (why) {
        nnue_unload();
        return snprintf(err, errlen, "%s: %s", path, why), 0;
    }
    memset(cache, 0, sizeof cache);          /* no pieces, sum 0 */
    nnue_loaded = 1;
    return 1;
}

/* ---- first layer ------------------------------------------------------- */

typedef struct { int bucket, orient; } View;

static inline View view_of(const Pos *p, int c)
{
    int ksq = lsb(p->pcs[c][KING]), o = nn_orient(c, ksq);
    return (View){nn_king_bucket(ksq ^ o, p->countdown == 0), o};
}

/* v += the rows add[], -= the rows sub[]. One pass over v for up to four
 * rows; the compiler turns the loops into vector code. */
static void change(int16_t *restrict v, const int16_t **add, int na, const int16_t **sub, int ns)
{
    while (na && ns) {
        const int16_t *restrict a = add[--na], *restrict s = sub[--ns];
        if (na && ns) {
            const int16_t *restrict a2 = add[--na], *restrict s2 = sub[--ns];
            for (int i = 0; i < H; i++)
                v[i] = (int16_t)(v[i] + a[i] - s[i] + a2[i] - s2[i]);
        } else {
            for (int i = 0; i < H; i++)
                v[i] = (int16_t)(v[i] + a[i] - s[i]);
        }
    }
    while (na) {
        const int16_t *restrict a = add[--na];
        for (int i = 0; i < H; i++)
            v[i] = (int16_t)(v[i] + a[i]);
    }
    while (ns) {
        const int16_t *restrict s = sub[--ns];
        for (int i = 0; i < H; i++)
            v[i] = (int16_t)(v[i] - s[i]);
    }
}

/* the sum over the pieces of p, from colour c */
static const int16_t *pieces_sum(const Pos *p, int c)
{
    View w = view_of(p, c);
    Cached *e = &cache[c][w.bucket][w.orient & 1];
    const int16_t *add[64], *sub[64];
    int na = 0, ns = 0;
    for (int pc = 0; pc < 12; pc++) {
        Bitboard now = p->pcs[pc / 6][pc % 6], old = e->pcs[pc / 6][pc % 6], b = now ^ old;
        if (!b)
            continue;
        e->pcs[pc / 6][pc % 6] = now;
        while (b) {
            int sq = pop_lsb(&b);
            const int16_t *row = ft + (size_t)nn_feature(c, w.bucket, w.orient, pc, sq) * H;
            if (now >> sq & 1)
                add[na++] = row;
            else
                sub[ns++] = row;
        }
    }
    change(e->v, add, na, sub, ns);
    return e->v;
}

/* clamp to 0..QA, square, scale to 0..QU */
static inline void activate(const int16_t *v, const int16_t *cd, uint8_t *out)
{
#if USE_NEON
    const int16x8_t zero = vdupq_n_s16(0), one = vdupq_n_s16(NN_QA);
    for (int i = 0; i < H; i += 16) {
        int16x8_t a = vaddq_s16(vld1q_s16(v + i), vld1q_s16(cd + i));
        int16x8_t b = vaddq_s16(vld1q_s16(v + i + 8), vld1q_s16(cd + i + 8));
        uint16x8_t x = vreinterpretq_u16_s16(vminq_s16(vmaxq_s16(a, zero), one));
        uint16x8_t y = vreinterpretq_u16_s16(vminq_s16(vmaxq_s16(b, zero), one));
        x = vshrq_n_u16(vmulq_u16(x, x), 9);
        y = vshrq_n_u16(vmulq_u16(y, y), 9);
        vst1q_u8(out + i, vcombine_u8(vmovn_u16(x), vmovn_u16(y)));
    }
#elif USE_AVX2
    const __m256i zero = _mm256_setzero_si256(), one = _mm256_set1_epi16(NN_QA);
    for (int i = 0; i < H; i += 32) {
        __m256i a = _mm256_add_epi16(_mm256_load_si256((const __m256i *)(v + i)),
                                     _mm256_load_si256((const __m256i *)(cd + i)));
        __m256i b = _mm256_add_epi16(_mm256_load_si256((const __m256i *)(v + i + 16)),
                                     _mm256_load_si256((const __m256i *)(cd + i + 16)));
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
        int a = v[i] + cd[i];
        a = a < 0 ? 0 : a > NN_QA ? NN_QA : a;
        out[i] = (uint8_t)(a * a >> 9);
    }
#endif
}

/* ---- the small layers --------------------------------------------------- */

/* sum of u[i] * w[i] over n values, n a multiple of 64; u is 0..127, so the
 * 16-bit pairs of AVX2's maddubs cannot saturate */
static inline int32_t dot(const uint8_t *u, const int8_t *w, int n)
{
#if USE_NEON
    int32x4_t s0 = vdupq_n_s32(0), s1 = s0, s2 = s0, s3 = s0;
    const int8_t *x = (const int8_t *)u;
    for (int i = 0; i < n; i += 64) {
        s0 = vdotq_s32(s0, vld1q_s8(x + i), vld1q_s8(w + i));
        s1 = vdotq_s32(s1, vld1q_s8(x + i + 16), vld1q_s8(w + i + 16));
        s2 = vdotq_s32(s2, vld1q_s8(x + i + 32), vld1q_s8(w + i + 32));
        s3 = vdotq_s32(s3, vld1q_s8(x + i + 48), vld1q_s8(w + i + 48));
    }
    return vaddvq_s32(vaddq_s32(vaddq_s32(s0, s1), vaddq_s32(s2, s3)));
#elif USE_AVX2
    const __m256i ones = _mm256_set1_epi16(1);
    __m256i s = _mm256_setzero_si256();
    for (int i = 0; i < n; i += 32) {
        __m256i m = _mm256_maddubs_epi16(_mm256_load_si256((const __m256i *)(u + i)),
                                         _mm256_load_si256((const __m256i *)(w + i)));
        s = _mm256_add_epi32(s, _mm256_madd_epi16(m, ones));
    }
    __m128i t = _mm_add_epi32(_mm256_castsi256_si128(s), _mm256_extracti128_si256(s, 1));
    t = _mm_add_epi32(t, _mm_shuffle_epi32(t, 0x4E));
    return _mm_cvtsi128_si32(_mm_add_epi32(t, _mm_shuffle_epi32(t, 0xB1)));
#else
    int32_t s = 0;
    for (int i = 0; i < n; i++)
        s += u[i] * w[i];
    return s;
#endif
}

/* u is the side to move's half, then the other's. */
static int small_layers(const uint8_t *u, int s)
{
    int32_t h1[NN_L1], h2[NN_L2];
    for (int i = 0; i < NN_L1; i++) {
        int64_t v = (int64_t)stacks[s].b1[i] + dot(u, stacks[s].w1[i], 2 * H);
        h1[i] = (int32_t)(v < 0 ? 0 : v > NN_QH ? NN_QH : v);
    }
    for (int i = 0; i < NN_L2; i++) {
        int64_t v = stacks[s].b2[i];
        for (int j = 0; j < NN_L1; j++)
            v += (int64_t)h1[j] * stacks[s].w2[i][j];
        v /= NN_QC;
        h2[i] = (int32_t)(v < 0 ? 0 : v > NN_QH ? NN_QH : v);
    }
    int64_t v = stacks[s].b3;
    for (int i = 0; i < NN_L2; i++)
        v += (int64_t)h2[i] * stacks[s].w3[i];
    v = v * scale / ((int64_t)NN_QH * NN_QC);
    return (int)(v > NN_MAX_SCORE ? NN_MAX_SCORE : v < -NN_MAX_SCORE ? -NN_MAX_SCORE : v);
}

int nnue_eval(const Pos *p)
{
    ALIGN uint8_t u[2 * NN_MAX_H];
    const int16_t *cd = count_row + p->countdown * H;
    activate(pieces_sum(p, p->side), cd, u);
    activate(pieces_sum(p, !p->side), cd, u + H);
    return small_layers(u, nn_stack(p->countdown, popcount(p->all)));
}

int nnue_eval_ref(const Pos *p)
{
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
            v += in[j] * stacks[s].w1[i][j];
        h1[i] = v < 0 ? 0 : v > NN_QH ? NN_QH : v;
    }
    for (int i = 0; i < NN_L2; i++) {
        v = stacks[s].b2[i];
        for (int j = 0; j < NN_L1; j++)
            v += h1[j] * stacks[s].w2[i][j];
        v /= NN_QC;
        h2[i] = v < 0 ? 0 : v > NN_QH ? NN_QH : v;
    }
    v = stacks[s].b3;
    for (int i = 0; i < NN_L2; i++)
        v += h2[i] * stacks[s].w3[i];
    v = v * scale / ((int64_t)NN_QH * NN_QC);
    return (int)(v > NN_MAX_SCORE ? NN_MAX_SCORE : v < -NN_MAX_SCORE ? -NN_MAX_SCORE : v);
}
