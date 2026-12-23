/* texel.c -- fits the weights of src/eval.c to self-play results.
 *
 *   build/texel [options] FILE.tdd ...
 *     --out PATH     write the tuned table (the macro EVAL_WEIGHTS_TUNED)
 *     --lambda X     target = X * game result + (1 - X) * search score as a
 *                    win rate; default 1, the result alone
 *     --sigma CP     how far a weight may drift from the hand value without
 *                    evidence (a Gaussian prior); default 50
 *     --selftest     recover known weights instead of fitting the results
 *
 * The eval is linear in its weights (eval_trace gives the coefficients), so
 * the logistic loss is convex and a few Newton steps reach its one minimum.
 * Pygin's texel.py needs coordinate descent because its eval is not linear.
 *
 * Positions used: no random opening move, not in check, the move played no
 * capture or promotion (the static eval is not meant for those), countdown
 * not 1 (quiescence searches every move there), no mate score, and no king
 * already doomed (the score is then a constant).
 *
 * The scale k of the win rate 1 / (1 + exp(-k * eval)) is fitted on the hand
 * weights and then held, so the tuned eval stays on the same centipawn scale
 * as the search margins. One game in ten is held out, whole games, because
 * the positions of one game share their result. A hash of the random opening
 * picks them: games with the same opening are the same game, and both copies
 * must land on one side. */
#include <math.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "../src/data.h"
#include "../src/eval.h"
#include "../src/search.h"

#define N 598                  /* N_WEIGHTS, as a constant for the arrays */
#define MAX_THREADS 64
#define BUCKETS 4
static const char *const BUCKET[BUCKETS] = {
    "countdown 24-13", "countdown 12-7", "countdown 6-2", "after the drop"};

typedef struct { uint16_t idx; int16_t coef; } Term;
typedef struct {
    size_t first;              /* into terms[] */
    double target;             /* White's view, 0..1 */
    float result;
    int16_t hand;              /* the engine's own eval, hand weights */
    uint8_t nterms, bucket, held_out;
} Sample;

static Term *terms;
static Sample *samples;
static size_t nsamples, cap_samples, nterms, cap_terms;
static int nthreads;

static double now_s(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

static void die(const char *what, const char *arg)
{
    fprintf(stderr, "texel: %s %s\n", what, arg);
    exit(1);
}

static void *grow(void *p, size_t *cap, size_t need, size_t size)
{
    if (need <= *cap)
        return p;
    while (*cap < need)
        *cap = *cap ? *cap * 2 : 1 << 16;
    p = realloc(p, *cap * size);
    if (!p)
        die("out of memory", "");
    return p;
}

static double score_of(const Sample *s, const double *w)
{
    double v = 0;
    for (int i = 0; i < s->nterms; i++)
        v += terms[s->first + i].coef * w[terms[s->first + i].idx];
    return v / START_COUNTDOWN;
}

static double sigmoid(double x) { return 1 / (1 + exp(-x)); }

/* ---- loading ---------------------------------------------------------- */

static uint64_t hash2(uint64_t a, uint64_t b)
{
    uint64_t z = a * 0x9E3779B97F4A7C15ULL + b + 1;
    z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ z >> 27) * 0x94D049BB133111EBULL;
    return z ^ z >> 31;
}

typedef struct { size_t records, opening, check, noisy, cd1, mate, doomed; } Skips;

static void load(const char *path, Skips *sk)
{
    FILE *f = fopen(path, "rb");
    char magic[8], err[128], where[256];
    uint32_t head[2];
    if (!f)
        die("cannot open", path);
    if (fread(magic, 8, 1, f) != 1 || memcmp(magic, DATA_MAGIC, 8) ||
        fread(head, sizeof head, 1, f) != 1 || head[0] != sizeof(Record))
        die("not a version 1 data file:", path);
    Record r, back;
    size_t got;
    static int coef[N];
    uint32_t game = UINT32_MAX;
    uint64_t opening = 0;
    while ((got = fread(&r, 1, sizeof r, f)) == sizeof r) {
        Pos p;
        snprintf(where, sizeof where, "%s game %u move %u", path, r.game, r.fullmove);
        if (!rec_unpack(&r, &p, err, sizeof err)) {
            fprintf(stderr, "texel: %s\n", err);
            die("bad record in", where);
        }
        rec_pack(&p, &back);
        if (back.occ != r.occ || memcmp(back.pieces, r.pieces, 16) || back.ep != r.ep ||
            (back.flags ^ r.flags) & ~6)
            die("a record does not survive a round trip:", where);
        if (REC_RESULT(&r) == 3 || r.score > MATE || r.score < -MATE)
            die("bad result or score in", where);
        if (r.game != game)
            game = r.game, opening = 0;
        int random = r.depth == 0 || r.extra & REC_RANDOM;
        if (random)
            opening = hash2(opening, rec_move(&r));
        sk->records++;
        int to = MOVE_TO(r.move);
        if (random) { sk->opening++; continue; }
        if (p.checkers) { sk->check++; continue; }
        if (p.board[to] != EMPTY || MOVE_PROMO(r.move) || REC_IN_PLACE(&r) ||
            (to == p.ep && p.board[MOVE_FROM(r.move)] % 6 == PAWN)) { sk->noisy++; continue; }
        if (p.countdown == 1) { sk->cd1++; continue; }
        if (r.score > MATE_BOUND || r.score < -MATE_BOUND) { sk->mate++; continue; }
        int fixed, e = eval_trace(&p, &EVAL_HAND, coef, &fixed);
        if (fixed) { sk->doomed++; continue; }

        samples = grow(samples, &cap_samples, nsamples + 1, sizeof *samples);
        terms = grow(terms, &cap_terms, nterms + N, sizeof *terms);
        Sample *s = &samples[nsamples++];
        s->first = nterms;
        s->hand = (int16_t)e;
        int n = 0;
        double v = 0;
        const int16_t *hand = (const int16_t *)&EVAL_HAND;
        for (int i = 0; i < N; i++)
            if (coef[i]) {
                terms[nterms++] = (Term){(uint16_t)i, (int16_t)coef[i]};
                v += (double)coef[i] * hand[i];
                n++;
            }
        if (n > 255)
            die("too many terms in", where);
        s->nterms = (uint8_t)n;
        /* three truncated divisions in eval.c: under 3 cp in total */
        if (fabs(v / START_COUNTDOWN - e) >= 3)
            die("the trace disagrees with the eval at", where);
        int res = REC_RESULT(&r), white = !REC_SIDE(&r);
        s->result = (float)((white ? res : 2 - res) / 2.0);
        s->target = white ? r.score : -r.score;   /* a score until the scale is known */
        s->bucket = p.countdown == 0 ? 3 : p.countdown > 12 ? 0 : p.countdown > 6 ? 1 : 2;
        s->held_out = opening % 10 == 0;
    }
    if (got)
        die("truncated file:", path);
    fclose(f);
}

/* ---- the loss, its gradient and its Hessian ---------------------------- */

typedef struct {
    size_t from, to;
    const double *w;
    double k;
    int second;                /* also gradient and Hessian */
    double loss;
    double *g, *h;             /* N, N * N (upper triangle) */
} Job;

static double entropy(double p, double y)
{
    p = p < 1e-12 ? 1e-12 : p > 1 - 1e-12 ? 1 - 1e-12 : p;
    return -(y * log(p) + (1 - y) * log(1 - p));
}

static void *work(void *arg)
{
    Job *j = arg;
    for (size_t i = j->from; i < j->to; i++) {
        const Sample *s = &samples[i];
        if (s->held_out)
            continue;
        double p = sigmoid(j->k * score_of(s, j->w));
        j->loss += entropy(p, s->target);
        if (!j->second)
            continue;
        double g = (p - s->target) * j->k / START_COUNTDOWN;
        double h = p * (1 - p) * j->k * j->k / (START_COUNTDOWN * START_COUNTDOWN);
        const Term *t = &terms[s->first];
        for (int a = 0; a < s->nterms; a++) {
            j->g[t[a].idx] += g * t[a].coef;
            double *row = &j->h[t[a].idx * N], ha = h * t[a].coef;
            for (int b = a; b < s->nterms; b++)
                row[t[b].idx] += ha * t[b].coef;
        }
    }
    return 0;
}

/* Summed training loss plus the prior; g and h (or 0) get the derivatives. */
static double loss(const double *w, const double *w0, double k, double sigma, double *g, double *h)
{
    static Job job[MAX_THREADS];
    pthread_t th[MAX_THREADS];
    for (int t = 0; t < nthreads; t++) {
        Job *j = &job[t];
        if (!j->g && (!(j->g = malloc(sizeof(double) * N)) || !(j->h = malloc(sizeof(double) * N * N))))
            die("out of memory", "");
        j->from = nsamples * (size_t)t / (size_t)nthreads;
        j->to = nsamples * (size_t)(t + 1) / (size_t)nthreads;
        j->w = w;
        j->k = k;
        j->loss = 0;
        j->second = g != 0;
        if (g) {
            memset(j->g, 0, sizeof(double) * N);
            memset(j->h, 0, sizeof(double) * N * N);
        }
        if (pthread_create(&th[t], 0, work, j))
            die("cannot start a thread", "");
    }
    double sum = 0;
    if (g) {
        memset(g, 0, sizeof(double) * N);
        memset(h, 0, sizeof(double) * N * N);
    }
    for (int t = 0; t < nthreads; t++) {
        pthread_join(th[t], 0);
        sum += job[t].loss;
        if (g) {
            for (int i = 0; i < N; i++)
                g[i] += job[t].g[i];
            for (int i = 0; i < N * N; i++)
                h[i] += job[t].h[i];
        }
    }
    for (int i = 0; i < N; i++) {
        double d = w[i] - w0[i];
        sum += d * d / (2 * sigma * sigma);
        if (g) {
            g[i] += d / (sigma * sigma);
            h[i * N + i] += 1 / (sigma * sigma);
        }
    }
    return sum;
}

/* Solves h x = g in place (Cholesky on the upper triangle), x in g. */
static void solve(double *h, double *g)
{
    for (int i = 0; i < N; i++) {
        double *ri = &h[i * N];
        if (ri[i] <= 0)
            die("the Hessian is not positive definite", "");
        double d = sqrt(ri[i]);
        for (int j = i; j < N; j++)
            ri[j] /= d;
        for (int r = i + 1; r < N; r++) {
            double f = ri[r], *rr = &h[r * N];
            if (f != 0)
                for (int j = r; j < N; j++)
                    rr[j] -= f * ri[j];
        }
    }
    for (int i = 0; i < N; i++) {          /* U^T y = g */
        g[i] /= h[i * N + i];
        for (int j = i + 1; j < N; j++)
            g[j] -= h[i * N + j] * g[i];
    }
    for (int i = N - 1; i >= 0; i--) {     /* U x = y */
        for (int j = i + 1; j < N; j++)
            g[i] -= h[i * N + j] * g[j];
        g[i] /= h[i * N + i];
    }
}

static void fit(double *w, const double *w0, double k, double sigma)
{
    double *g = malloc(sizeof(double) * N), *h = malloc(sizeof(double) * N * N), next[N];
    if (!g || !h)
        die("out of memory", "");
    double t0 = now_s();
    for (int it = 1; it <= 30; it++) {
        double l = loss(w, w0, k, sigma, g, h), step = 1, l2;
        solve(h, g);
        for (;;) {
            for (int i = 0; i < N; i++)
                next[i] = w[i] - step * g[i];
            l2 = loss(next, w0, k, sigma, 0, 0);
            if (l2 <= l || step < 1e-4)
                break;
            step /= 2;
        }
        double big = 0;
        for (int i = 0; i < N; i++)
            big = fmax(big, fabs(next[i] - w[i]));
        if (l2 <= l)
            memcpy(w, next, sizeof next);
        printf("  newton step %d: loss %.3f -> %.3f, largest change %.3f cp, %.1f s\n", it, l, l2,
               big, now_s() - t0);
        fflush(stdout);
        if (big < 0.01 || l2 > l)
            break;
    }
    free(g);
    free(h);
}

/* Mean loss against the game result per bucket, [BUCKETS] = all. */
static void report_loss(const double *w, double k, int held_out, double *out, size_t *count)
{
    memset(out, 0, sizeof(double) * (BUCKETS + 1));
    memset(count, 0, sizeof(size_t) * (BUCKETS + 1));
    for (size_t i = 0; i < nsamples; i++) {
        const Sample *s = &samples[i];
        if (s->held_out != held_out)
            continue;
        double e = entropy(sigmoid(k * score_of(s, w)), s->result);
        out[s->bucket] += e, count[s->bucket]++;
        out[BUCKETS] += e, count[BUCKETS]++;
    }
    for (int b = 0; b <= BUCKETS; b++)
        out[b] /= count[b] ? (double)count[b] : 1;
}

/* The scale with the least result loss for the hand weights: golden section
 * over 1/k from 50 to 2,000 cp. */
static double fit_scale(void)
{
    double a = 50, b = 2000, phi = (sqrt(5) - 1) / 2;
    for (int it = 0; it < 40; it++) {
        double x[2] = {b - phi * (b - a), a + phi * (b - a)}, l[2] = {0, 0};
        for (size_t i = 0; i < nsamples; i += 1 + nsamples / 500000)
            if (!samples[i].held_out)
                for (int j = 0; j < 2; j++)
                    l[j] += entropy(sigmoid(samples[i].hand / x[j]), samples[i].result);
        if (l[0] < l[1])
            b = x[1];
        else
            a = x[0];
    }
    return 2 / (a + b);
}

/* ---- output ------------------------------------------------------------ */

static void write_table(const char *path, const EvalWeights *w, const char *note)
{
    static const char *const PHASE[3] = {"countdown 24", "countdown 0", "after the drop"};
    static const char *const PIECE[6] = {"pawn", "knight", "bishop", "rook", "queen", "king"};
    FILE *f = fopen(path, "w");
    if (!f)
        die("cannot write", path);
    fprintf(f, "/* %s */\n#define EVAL_WEIGHTS_TUNED { \\\n    .psq = { \\\n", note);
    for (int ph = 0; ph < 3; ph++) {
        fprintf(f, "        { /* %s */ \\\n", PHASE[ph]);
        for (int pt = 0; pt < 6; pt++) {
            fprintf(f, "            { /* %s */ \\\n", PIECE[pt]);
            for (int r = 0; r < 8; r++) {
                fprintf(f, "               ");
                for (int c = 0; c < 4; c++)
                    fprintf(f, " %d,", w->psq[ph][pt][r * 4 + c]);
                fprintf(f, " \\\n");
            }
            fprintf(f, "            }, \\\n");
        }
        fprintf(f, "        }, \\\n");
    }
    fprintf(f, "    }, \\\n    .lost = {");
    for (int e = 0; e < 2; e++)
        fprintf(f, "%s{%d, %d, %d, %d, %d}", e ? ", " : "", w->lost[e][0], w->lost[e][1],
                w->lost[e][2], w->lost[e][3], w->lost[e][4]);
    fprintf(f, "}, \\\n    .slack = {%d, %d, %d}, \\\n", w->slack[0], w->slack[1], w->slack[2]);
    fprintf(f, "    .passed = {%d, %d, %d, %d, %d, %d}, \\\n", w->passed[0], w->passed[1],
            w->passed[2], w->passed[3], w->passed[4], w->passed[5]);
    fprintf(f, "    .tempo = {%d, %d, %d}, \\\n}\n", w->tempo[0], w->tempo[1], w->tempo[2]);
    if (fclose(f))
        die("cannot write", path);
}

/* Known weights in, soft targets made from them, and the fit has to find the
 * same scores again from the hand weights. Every position also checks the
 * trace against eval.c with these weights (load() did it with the hand ones). */
static int selftest(char **files, int nfiles)
{
    EvalWeights hidden = EVAL_HAND;
    int16_t *hw = (int16_t *)&hidden;
    double w0[N], w[N], want[N], k = 1 / 300.0, worst = 0;
    for (int i = 0; i < N; i++) {
        w0[i] = w[i] = ((const int16_t *)&EVAL_HAND)[i];
        hw[i] = (int16_t)(hw[i] + (int)(hash2(7, (uint64_t)i) % 81) - 40);
        want[i] = hw[i];
    }
    size_t checked = 0;
    for (int n = 0; n < nfiles; n++) {
        FILE *f = fopen(files[n], "rb");
        Record r;
        char err[128];
        static int coef[N];
        if (!f || fseek(f, 16, SEEK_SET))
            die("cannot open", files[n]);
        while (fread(&r, sizeof r, 1, f) == 1) {
            Pos p;
            int fixed;
            double v = 0;
            if (!rec_unpack(&r, &p, err, sizeof err))
                die("bad record in", files[n]);
            int e = eval_trace(&p, &hidden, coef, &fixed);
            if (fixed)
                continue;
            for (int i = 0; i < N; i++)
                v += coef[i] * want[i];
            if (fabs(v / START_COUNTDOWN - e) >= 3)
                die("selftest: the trace disagrees with the eval in", files[n]);
            checked++;
        }
        fclose(f);
    }
    for (size_t i = 0; i < nsamples; i++)
        samples[i].target = sigmoid(k * score_of(&samples[i], want));
    fit(w, w0, k, 1e6);   /* no prior to speak of: it would pull rare weights back */
    double start = 0;
    for (size_t i = 0; i < nsamples; i++) {
        start = fmax(start, fabs(score_of(&samples[i], w0) - score_of(&samples[i], want)));
        if (!samples[i].held_out)
            worst = fmax(worst, fabs(score_of(&samples[i], w) - score_of(&samples[i], want)));
    }
    printf("selftest: %zu positions agree with the trace; largest score error %.1f cp before "
           "the fit, %.3f cp after\n", checked, start, worst);
    return !(start > 20 && worst < 1);
}

static double number(const char *s)
{
    char *end;
    double v = strtod(s, &end);
    if (end == s || *end || !isfinite(v))
        die("not a number:", s);
    return v;
}

int main(int argc, char **argv)
{
    const char *out = 0;
    double lambda = 1, sigma = 50;
    int test = 0, nfiles = 0;
    char **files = argv;       /* the file names move to the front */
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--selftest"))
            test = 1;
        else if (!strcmp(argv[i], "--out") && i + 1 < argc)
            out = argv[++i];
        else if (!strcmp(argv[i], "--lambda") && i + 1 < argc)
            lambda = number(argv[++i]);
        else if (!strcmp(argv[i], "--sigma") && i + 1 < argc)
            sigma = number(argv[++i]);
        else if (!strncmp(argv[i], "--", 2))
            die("unknown option or missing value:", argv[i]);
        else
            files[nfiles++] = argv[i];
    }
    if (!nfiles)
        die("no data files", "");
    if (lambda < 0 || lambda > 1 || sigma <= 0)
        die("--lambda is 0..1 and --sigma above 0", "");
    if (N_WEIGHTS != N)
        die("N does not match EvalWeights in src/eval.h", "");
    long cores = sysconf(_SC_NPROCESSORS_ONLN);
    nthreads = cores > 1 ? (int)(cores - 1) : 1;
    if (nthreads > MAX_THREADS)
        nthreads = MAX_THREADS;

    pos_init();
    Skips sk = {0};
    double t0 = now_s(), last = t0;
    for (int i = 0; i < nfiles; i++) {
        load(files[i], &sk);
        if (now_s() - last > 2 || i == nfiles - 1) {
            last = now_s();
            printf("  loaded %d/%d files, %zu records, %.0f s\n", i + 1, nfiles, sk.records,
                   last - t0);
            fflush(stdout);
        }
    }
    printf("%zu positions used; skipped: opening %zu, in check %zu, capture or promotion %zu, "
           "countdown 1 %zu, mate score %zu, doomed king %zu\n", nsamples, sk.opening, sk.check,
           sk.noisy, sk.cd1, sk.mate, sk.doomed);
    if (nsamples < 1000)
        die("not enough positions", "");
    if (test)
        return selftest(files, nfiles);

    double k = fit_scale(), w0[N], w[N], before[2][BUCKETS + 1], after[2][BUCKETS + 1];
    size_t count[2][BUCKETS + 1];
    printf("scale: win rate = 1 / (1 + exp(-eval / %.1f cp)), from the hand weights\n", 1 / k);
    for (size_t i = 0; i < nsamples; i++)
        samples[i].target = lambda * samples[i].result +
                            (1 - lambda) * sigmoid(k * samples[i].target);
    for (int i = 0; i < N; i++)
        w0[i] = w[i] = ((const int16_t *)&EVAL_HAND)[i];
    for (int h = 0; h < 2; h++)
        report_loss(w0, k, h, before[h], count[h]);
    fit(w, w0, k, sigma);

    for (int i = 0; i < N; i++)
        if (!isfinite(w[i]))
            die("the fit did not converge", "");
    EvalWeights tuned;
    int16_t *tw = (int16_t *)&tuned;
    for (int i = 0; i < N; i++)
        w[i] = tw[i] = (int16_t)lround(fmax(-30000, fmin(30000, w[i])));
    for (int h = 0; h < 2; h++)
        report_loss(w, k, h, after[h], count[h]);
    printf("\nloss against the game result (cross-entropy), rounded weights\n");
    printf("%-16s %10s %9s %9s %10s %9s %9s\n", "", "train n", "hand", "tuned", "held-out n",
           "hand", "tuned");
    for (int b = 0; b <= BUCKETS; b++)
        printf("%-16s %10zu %9.5f %9.5f %10zu %9.5f %9.5f\n", b < BUCKETS ? BUCKET[b] : "all",
               count[0][b], before[0][b], after[0][b], count[1][b], before[1][b], after[1][b]);
    double s0 = 0, s1 = 0;
    for (size_t i = 0; i < nsamples; i++) {
        double a = score_of(&samples[i], w0), b = score_of(&samples[i], w);
        s0 += a * a;
        s1 += b * b;
    }
    printf("spread of the eval: hand %.1f cp, tuned %.1f cp (root mean square)\n",
           sqrt(s0 / (double)nsamples), sqrt(s1 / (double)nsamples));
    if (out) {
        char note[256];
        snprintf(note, sizeof note, "written by tools/texel.c: %zu positions, lambda %g, sigma %g, "
                 "held-out loss %.5f (hand %.5f)", nsamples, lambda, sigma, after[1][BUCKETS],
                 before[1][BUCKETS]);
        write_table(out, &tuned, note);
        printf("wrote %s\n", out);
    }
    return 0;
}
