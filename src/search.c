/* search.c -- the M3 search core.
 *
 * Iterative deepening, PVS alpha-beta, quiescence, a TT keyed with the
 * countdown, mate-distance pruning, move ordering by TT move, MVV-LVA,
 * killers, history and a rescue bonus. Pruning and reductions come in M4,
 * one toggle at a time, each measured.
 *
 * Drop awareness:
 *   - A king that fell is terminal at that ply (pos->result), checked
 *     before mate and stalemate, the same order as the rules.
 *   - Quiescence searches every move, not only captures, when the next move
 *     triggers the drop (countdown 1): any move crosses it, and the rim
 *     pieces and kings it removes decide the line.
 *   - Before the drop a quiet move from a rim square to an inner square
 *     gets an ordering bonus that grows as the countdown shrinks.
 *   - Repetition uses rkey, which ignores the countdown (rule: threefold
 *     ignores it); the TT key includes it.
 * Repetition draws: the usual twofold shortcut (one earlier occurrence is
 * a draw) assumes the side can repeat again, so the repeated position has
 * the same value. Before the drop it does not: the same position at
 * countdown 6 and at countdown 2 are different games, and a defender who
 * needs the drop to arrive would be scored a draw too early (review of
 * 17.12.2026). So one earlier occurrence counts only at the same countdown,
 * which only happens after the drop; otherwise it takes two earlier ones,
 * a real threefold.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "eval.h"
#include "movegen.h"
#include "search.h"

#define INF (MATE + 1)
#define DEFAULT_MOVETIME 1000   /* ms, for a go with no limit at all */
#define MAX_KEYS (4096 + MAX_PLY + 8)

enum { BOUND_UPPER = 1, BOUND_LOWER = 2, BOUND_EXACT = 3 };

typedef struct {
    uint64_t key;
    int16_t score;
    Move move;
    int8_t depth;
    uint8_t bound;
    uint8_t pad[2];
} TTEntry;

static TTEntry *tt;
static size_t tt_mask;

typedef struct {
    uint64_t nodes, node_limit;
    double t0, soft, hard;
    int use_time, stop;
    uint64_t keys[MAX_KEYS];
    uint8_t cds[MAX_KEYS];   /* countdown of each keys[] entry */
    int nkeys;
    Move killers[MAX_PLY][2];
    int history[2][64][64];
    Move pv[MAX_PLY][MAX_PLY];
    int pvlen[MAX_PLY];
} Search;

static Search S;

static double now_s(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

void tt_resize(int mb)
{
    size_t n = 1;
    while (n * 2 * sizeof(TTEntry) <= (size_t)mb << 20)
        n *= 2;
    free(tt);
    tt = calloc(n, sizeof(TTEntry));
    if (!tt) {
        fprintf(stderr, "no memory for the hash table\n");
        exit(1);
    }
    tt_mask = n - 1;
}

void search_clear(void)
{
    memset(tt, 0, (tt_mask + 1) * sizeof(TTEntry));
    memset(S.killers, 0, sizeof S.killers);
    memset(S.history, 0, sizeof S.history);
}

void search_init(void)
{
    tt_resize(64);
    search_clear();
}

/* mate scores are stored relative to the node, not the root */
static int score_to_tt(int s, int ply)
{
    return s > MATE_BOUND ? s + ply : s < -MATE_BOUND ? s - ply : s;
}

static int score_from_tt(int s, int ply)
{
    return s > MATE_BOUND ? s - ply : s < -MATE_BOUND ? s + ply : s;
}

static void tt_store(uint64_t key, int score, Move m, int depth, int bound, int ply)
{
    TTEntry *e = &tt[key & tt_mask];
    if (e->key != key || depth >= e->depth || bound == BOUND_EXACT) {
        if (!m && e->key == key)
            m = e->move;
        e->key = key;
        e->score = (int16_t)score_to_tt(score, ply);
        e->move = m;
        e->depth = (int8_t)depth;
        e->bound = (uint8_t)bound;
    }
}

static void check_stop(void)
{
    if (S.node_limit && S.nodes >= S.node_limit)
        S.stop = 1;
    if (S.use_time && (S.nodes & 1023) == 0 && now_s() - S.t0 >= S.hard)
        S.stop = 1;
}

/* the side whose king fell lost; both kings falling is a draw */
static int terminal_score(const Pos *p, int ply)
{
    if (p->result == RES_DRAW)
        return 0;
    int winner = p->result == RES_WHITE ? WHITE : BLACK;
    return winner == p->side ? MATE - ply : -MATE + ply;
}

static int is_repetition(const Pos *p)
{
    /* keys[nkeys - 1] is p itself; only the same side to move can match */
    int stop = S.nkeys - 1 - p->halfmove;
    if (stop < 0)
        stop = 0;
    int seen = 0;
    for (int i = S.nkeys - 3; i >= stop; i -= 2)
        if (S.keys[i] == p->rkey) {
            if (S.cds[i] == p->countdown || ++seen >= 2)
                return 1;
        }
    return 0;
}

static int is_capture(const Pos *p, Move m)
{
    int from = MOVE_FROM(m), to = MOVE_TO(m);
    if (p->board[to] != EMPTY)
        return 1;
    return to == p->ep && p->board[from] % 6 == PAWN && (from & 7) != (to & 7);
}

static void score_moves(const Pos *p, const Move *ml, int *sc, int n, Move ttm, int ply)
{
    for (int i = 0; i < n; i++) {
        Move m = ml[i];
        int from = MOVE_FROM(m), to = MOVE_TO(m);
        int attacker = p->board[from] % 6;
        if (m == ttm) {
            sc[i] = 1 << 30;
        } else if (is_capture(p, m)) {
            int victim = p->board[to] == EMPTY ? PAWN : p->board[to] % 6;
            sc[i] = 10000000 + PIECE_VALUE[victim] * 16 - attacker + (MOVE_PROMO(m) == QUEEN) * 9000000;
        } else if (MOVE_PROMO(m) == QUEEN) {
            sc[i] = 9000000;
        } else if (m == S.killers[ply][0]) {
            sc[i] = 8000000;
        } else if (m == S.killers[ply][1]) {
            sc[i] = 7900000;
        } else {
            sc[i] = S.history[p->side][from][to];
            if (MOVE_PROMO(m))
                sc[i] -= 1000000;   /* underpromotions last */
            /* rescue: rim square to inner square, more urgent near the drop */
            if (p->countdown && ((RIM >> from) & 1) && ((INNER >> to) & 1))
                sc[i] += (START_COUNTDOWN + 1 - p->countdown) * 1000;
        }
    }
}

/* Ties in the ordering score break on the move's squares seen from the
 * mover's side (Black's mirrored), not on generation order. Once pruning
 * comes in, the result depends on move order, so a position and its colour
 * flip must order alike for the symmetry gate (4.4); generation order is
 * not symmetric. */
static int tiebreak(Move m, int side)
{
    int f = MOVE_FROM(m), t = MOVE_TO(m);
    if (side == BLACK) {
        f ^= 56;
        t ^= 56;
    }
    return (f * 64 + t) * 8 + MOVE_PROMO(m);
}

static Move pick(Move *ml, int *sc, int n, int i, int side)
{
    int b = i;
    for (int j = i + 1; j < n; j++)
        if (sc[j] > sc[b] ||
            (sc[j] == sc[b] && tiebreak(ml[j], side) > tiebreak(ml[b], side)))
            b = j;
    Move m = ml[b];
    int s = sc[b];
    ml[b] = ml[i];
    sc[b] = sc[i];
    ml[i] = m;
    sc[i] = s;
    return m;
}

static int qsearch(const Pos *p, int alpha, int beta, int ply)
{
    S.nodes++;
    check_stop();
    if (p->result != RES_NONE)
        return terminal_score(p, ply);
    if (ply >= MAX_PLY - 1)
        return eval(p);
    Move ml[MAX_MOVES];
    int sc[MAX_MOVES];
    int n = gen_legal(p, ml);
    if (!n)
        return p->checkers ? -MATE + ply : 0;
    /* in check, or the next move drops the floor: every move counts */
    int all = p->checkers || p->countdown == 1;
    int best = -INF;
    if (!all) {
        best = eval(p);
        if (best >= beta)
            return best;
        if (best > alpha)
            alpha = best;
    }
    score_moves(p, ml, sc, n, 0, ply);
    for (int i = 0; i < n; i++) {
        Move m = pick(ml, sc, n, i, p->side);
        if (!all && !is_capture(p, m) && !MOVE_PROMO(m))
            continue;
        Pos c;
        pos_make(p, m, &c);
        int s = -qsearch(&c, -beta, -alpha, ply + 1);
        if (S.stop)
            return 0;
        if (s > best) {
            best = s;
            if (s > alpha) {
                alpha = s;
                if (s >= beta)
                    break;
            }
        }
    }
    return best;
}

static int search(const Pos *p, int alpha, int beta, int depth, int ply)
{
    S.pvlen[ply] = ply;
    if (p->result != RES_NONE)
        return terminal_score(p, ply);
    if (ply && is_repetition(p))
        return 0;
    if (ply >= MAX_PLY - 1)
        return eval(p);
    if (ply) {   /* mate-distance pruning */
        if (alpha < -MATE + ply)
            alpha = -MATE + ply;
        if (beta > MATE - ply - 1)
            beta = MATE - ply - 1;
        if (alpha >= beta)
            return alpha;
    }
    if (depth <= 0)
        return qsearch(p, alpha, beta, ply);
    /* before the TT: its key has no halfmove clock. Mate beats the 50-move
     * rule, so a position in check waits for the move count below. */
    if (p->halfmove >= 100 && !p->checkers)
        return 0;
    S.nodes++;
    check_stop();
    if (S.stop)
        return 0;

    int pv_node = beta - alpha > 1;
    uint64_t key = pos_tt_key(p);
    TTEntry *e = &tt[key & tt_mask];
    Move ttm = 0;
    if (e->key == key) {
        ttm = e->move;
        int ts = score_from_tt(e->score, ply);
        if (!pv_node && ply && e->depth >= depth &&
            (e->bound == BOUND_EXACT ||
             (e->bound == BOUND_LOWER && ts >= beta) ||
             (e->bound == BOUND_UPPER && ts <= alpha)))
            return ts;
    }

    Move ml[MAX_MOVES];
    int sc[MAX_MOVES];
    int n = gen_legal(p, ml);
    if (!n)
        return p->checkers ? -MATE + ply : 0;
    if (p->halfmove >= 100)
        return 0;

    score_moves(p, ml, sc, n, ttm, ply);
    int best = -INF, old_alpha = alpha;
    Move best_move = 0;
    for (int i = 0; i < n; i++) {
        Move m = pick(ml, sc, n, i, p->side);
        Pos c;
        pos_make(p, m, &c);
        S.cds[S.nkeys] = c.countdown;
        S.keys[S.nkeys++] = c.rkey;
        int s;
        if (i == 0) {
            s = -search(&c, -beta, -alpha, depth - 1, ply + 1);
        } else {
            s = -search(&c, -alpha - 1, -alpha, depth - 1, ply + 1);
            if (s > alpha && s < beta)
                s = -search(&c, -beta, -alpha, depth - 1, ply + 1);
        }
        S.nkeys--;
        if (S.stop)
            return 0;
        if (s > best) {
            best = s;
            best_move = m;
            if (s > alpha) {
                alpha = s;
                S.pv[ply][ply] = m;
                memcpy(&S.pv[ply][ply + 1], &S.pv[ply + 1][ply + 1],
                       (S.pvlen[ply + 1] - ply - 1) * sizeof(Move));
                S.pvlen[ply] = S.pvlen[ply + 1] > ply + 1 ? S.pvlen[ply + 1] : ply + 1;
                if (s >= beta) {
                    if (!is_capture(p, m) && !MOVE_PROMO(m)) {
                        if (S.killers[ply][0] != m) {
                            S.killers[ply][1] = S.killers[ply][0];
                            S.killers[ply][0] = m;
                        }
                        int *h = &S.history[p->side][MOVE_FROM(m)][MOVE_TO(m)];
                        *h += depth * depth;
                        if (*h > 1000000)
                            for (int a = 0; a < 2 * 64 * 64; a++)
                                (&S.history[0][0][0])[a] /= 2;
                    }
                    break;
                }
            }
        }
    }
    tt_store(key, best, best_move, depth,
             best >= beta ? BOUND_LOWER : alpha > old_alpha ? BOUND_EXACT : BOUND_UPPER, ply);
    return best;
}

static void print_info(int depth, int score, double dt)
{
    printf("info depth %d score ", depth);
    if (score > MATE_BOUND)
        printf("mate %d", (MATE - score + 1) / 2);
    else if (score < -MATE_BOUND)
        printf("mate %d", -(MATE + score) / 2);
    else
        printf("cp %d", score);
    printf(" nodes %llu nps %llu time %d pv", (unsigned long long)S.nodes,
           (unsigned long long)(dt > 0 ? S.nodes / dt : 0), (int)(dt * 1000));
    char u[6];
    for (int i = 0; i < S.pvlen[0]; i++) {
        move_uci(S.pv[0][i], u);
        printf(" %s", u);
    }
    printf("\n");
    fflush(stdout);
}

SearchResult search_run(const Pos *hist, int n, const Limits *lim, int print)
{
    const Pos *root = &hist[n];
    SearchResult r = {0, 0, 0, 0};
    S.nodes = 0;
    S.stop = 0;
    S.node_limit = lim->nodes;
    S.t0 = now_s();
    S.use_time = 0;
    int t = root->side == WHITE ? lim->wtime : lim->btime;
    int inc = root->side == WHITE ? lim->winc : lim->binc;
    if (t < 0) {   /* only the other side's clock was sent: use it */
        t = root->side == WHITE ? lim->btime : lim->wtime;
        inc = root->side == WHITE ? lim->binc : lim->winc;
    }
    if (lim->movetime > 0) {
        S.use_time = 1;
        S.soft = S.hard = lim->movetime / 1000.0;
    } else if (t >= 0 || (!lim->depth && !lim->nodes)) {
        /* no limit at all: there is no stop command before the input
         * thread (M7), so an endless search could never be ended */
        if (t < 0)
            t = 30 * DEFAULT_MOVETIME;
        /* a first time plan; M7 spends more around moves 8-13 */
        int mtg = lim->movestogo > 0 ? lim->movestogo : 30;
        double soft = (t / (double)mtg + inc * 0.75) / 1000.0;
        double hard = soft * 4;
        double cap = (t - 50) / 1000.0 * 0.5;
        if (hard > cap)
            hard = cap;
        if (hard < 0.005)
            hard = 0.005;
        if (soft > hard)
            soft = hard;
        S.use_time = 1;
        S.soft = soft;
        S.hard = hard;
    }

    /* repetition history: the game since the last irreversible move */
    int first = n - root->halfmove;
    if (first < 0)
        first = 0;
    S.nkeys = 0;
    for (int i = first; i <= n; i++) {
        S.cds[S.nkeys] = hist[i].countdown;
        S.keys[S.nkeys++] = hist[i].rkey;
    }

    Move ml[MAX_MOVES];
    int nm = gen_legal(root, ml);
    if (!nm || root->result != RES_NONE)
        return r;
    r.best = ml[0];
    int max_depth = lim->depth > 0 && lim->depth < MAX_PLY - 1 ? lim->depth : MAX_PLY - 2;
    for (int d = 1; d <= max_depth; d++) {
        int s = search(root, -INF, INF, d, 0);
        if (S.stop && d > 1)
            break;
        if (S.pvlen[0] > 0)
            r.best = S.pv[0][0];
        r.score = s;
        r.depth = d;
        double dt = now_s() - S.t0;
        if (print && !S.stop)   /* a depth 1 cut short has no real score */
            print_info(d, s, dt);
        if (S.stop)
            break;
        if (S.use_time && dt >= S.soft * 0.6)
            break;
        if (nm == 1 && S.use_time)
            break;
    }
    r.nodes = S.nodes;
    return r;
}
