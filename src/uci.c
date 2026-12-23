/* uci.c -- the UCI loop plus the debug commands the test suites drive.
 *
 * Standard: uci, isready, ucinewgame, setoption, position, go, stop, quit.
 * Debug and test commands (not UCI):
 *   perft N      leaf count to depth N
 *   divide N     leaf count per root move, then the total
 *   moves        legal moves of the current position
 *   push MOVE    play one move on the current game (the fuzz driver's step)
 *   state        one line for the fuzz driver: countdown, game status, both
 *                keys, legal moves, FEN
 *   d            board, FEN, keys
 *   bench        fixed search set to a fixed depth: node signature (4.6)
 *   perftbench   fixed perft set: node signature and move generator speed
 *   eval         static evaluation, side to move's view
 *   symtest N S  N seeded random games; at every ply the colour-flipped
 *                position must give the same eval and the mirrored moves,
 *                and every 389th ply the same depth-4 search score
 *   datagen PATH GAMES SEED NODES [decided] [openings] [balanced] [forced]
 *                self-play records into a new file
 *                (datagen.c); tools/datagen.py runs many of these
 * go takes depth, nodes, movetime, wtime/btime/winc/binc/movestogo and
 * infinite. With no limit at all it thinks about 1 s. searchmoves is not
 * supported and ends the parsing.
 * During a search stop, isready and quit act at once; any other command waits
 * for the search to end, and ends it first if it is an infinite one. The end of
 * the input does the same, so a script may send go as its last line, without
 * quit. On the command line (trapdoor go infinite) infinite means 1 s.
 * Option Player: "search" (default); "random", a reproducible random legal
 * move (seed RandomSeed); "greedy", the move with the best material one
 * ply ahead (ties by RandomSeed). The last two are opponents for the M3
 * gate and test players for the match runner. */
#include <ctype.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include "datagen.h"
#include "eval.h"
#include "movegen.h"
#include "nnue.h"
#include "search.h"
#include "uci.h"

#define MAX_GAME 4096

typedef struct {
    Pos pos[MAX_GAME];   /* pos[0] the root, pos[n] the current position */
    int n;
} Game;

static Game game;
static NNState nn;                 /* for evaluations outside a search */
static uint64_t random_seed = 0;   /* UCI option RandomSeed */
enum { PLAYER_SEARCH, PLAYER_RANDOM, PLAYER_GREEDY };
static int player = PLAYER_SEARCH;  /* UCI option Player */

static double now_s(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

uint64_t perft(const Pos *p, int depth)
{
    if (depth == 0)
        return 1;
    Move ml[MAX_MOVES];
    int n = gen_legal(p, ml);
#ifdef NDEBUG
    if (depth == 1)
        return (uint64_t)n;   /* bulk count; the debug build makes every leaf */
#endif
    uint64_t sum = 0;
    Pos child;
    for (int i = 0; i < n; i++) {
        pos_make(p, ml[i], &child);
        sum += perft(&child, depth - 1);
    }
    return sum;
}

static int parse_move(const Pos *p, const char *s, Move *out)
{
    Move ml[MAX_MOVES];
    int n = gen_legal(p, ml);
    char u[MOVE_TEXT];
    for (int i = 0; i < n; i++) {
        move_uci(ml[i], u);
        if (!strcmp(u, s)) {
            *out = ml[i];
            return 1;
        }
    }
    return 0;
}

static int game_full(const Game *g) { return g->n + 1 >= MAX_GAME; }

/* the caller asks game_full() first */
static int push_move(Game *g, const char *s)
{
    Move m;
    if (!parse_move(&g->pos[g->n], s, &m))
        return 0;
    pos_make(&g->pos[g->n], m, &g->pos[g->n + 1]);
    g->n++;
    return 1;
}

/* All or nothing: a bad FEN or an illegal move leaves the previous game in
 * place and says so, so a later command never runs on a half-set position. */
static void cmd_position(char *args)
{
    static Game next;
    char err[128];
    for (char *c = args; *c; c++)
        if (*c == '\t')
            *c = ' ';
    char *mv = strstr(args, " moves");
    if (mv && !strchr(" \r\n", mv[6]))     /* "movese2e4"; strchr finds the end too */
        mv = NULL;
    if (mv)
        *mv = 0;
    while (*args == ' ')
        args++;
    /* whole tokens only: "position startpos e2e4" (no "moves") is refused */
    if (!strncmp(args, "startpos", 8) && !args[8 + strspn(args + 8, " \t\r\n")]) {
        pos_set_fen(&next.pos[0], START_FEN, err, sizeof err);
    } else if (!strncmp(args, "fen", 3) && (args[3] == ' ' || args[3] == '\t')) {
        if (!pos_set_fen(&next.pos[0], args + 3, err, sizeof err)) {
            printf("info string error %s\n", err);
            return;
        }
        /* a move list without the word "moves"; chess.com's rule suffix is fine */
        const char *w = args + 3;
        for (int i = 0; *(w += strspn(w, " \r\n")); i++, w += strcspn(w, " \r\n"))
            if (i >= 6 && (!strncmp(w, "moves", 5) ||
                           (w[0] >= 'a' && w[0] <= 'h' && w[1] >= '1' && w[1] <= '8' &&
                            w[2] >= 'a' && w[2] <= 'h' && w[3] >= '1' && w[3] <= '8'))) {
                printf("info string error position fen needs the word moves before the moves\n");
                return;
            }
    } else {
        printf("info string error position needs startpos or fen\n");
        return;
    }
    next.n = 0;
    if (mv) {
        for (char *t = strtok(mv + 6, " \t\r\n"); t; t = strtok(NULL, " \t\r\n"))
            if (game_full(&next)) {
                printf("info string error more than %d moves\n", MAX_GAME - 1);
                return;
            } else if (!push_move(&next, t)) {
                printf("info string error illegal move %s\n", t);
                return;
            }
    }
    memcpy(game.pos, next.pos, sizeof(Pos) * (size_t)(next.n + 1));
    game.n = next.n;
}

static int cmp_str(const void *a, const void *b)
{
    return strcmp((const char *)a, (const char *)b);
}

static void cmd_state(void)
{
    const Pos *p = &game.pos[game.n];
    Move ml[MAX_MOVES];
    char ucis[MAX_MOVES][MOVE_TEXT], fen[128];
    int n = gen_legal(p, ml), term;
    for (int i = 0; i < n; i++) {
        move_uci(ml[i], ucis[i]);
#ifndef NDEBUG
        Pos child;   /* the fuzz drives this: assert every child, not only the played one */
        pos_make(p, ml[i], &child);
#endif
    }
    qsort(ucis, (size_t)n, sizeof ucis[0], cmp_str);
    int res = pos_game_status(game.pos, game.n, &term);
    pos_fen(p, fen);
    printf("state %d %s %s %016llx %016llx ", p->countdown, result_str(res),
           term == TERM_NONE ? "-" : termination_str(term),
           (unsigned long long)p->rkey, (unsigned long long)pos_tt_key(p));
    /* termination names contain spaces, so the moves come after a marker */
    printf("| ");
    if (!n)
        printf("-");
    for (int i = 0; i < n; i++)
        printf(i ? ",%s" : "%s", ucis[i]);
    printf(" | %s\n", fen);
}

static void cmd_divide(int depth)
{
    const Pos *p = &game.pos[game.n];
    Move ml[MAX_MOVES];
    int n = gen_legal(p, ml);
    uint64_t total = 0;
    Pos child;
    char u[MOVE_TEXT];
    for (int i = 0; i < n; i++) {
        pos_make(p, ml[i], &child);
        uint64_t c = depth > 1 ? perft(&child, depth - 1) : 1;
        move_uci(ml[i], u);
        printf("%s: %llu\n", u, (unsigned long long)c);
        total += c;
    }
    printf("\nNodes searched: %llu\n", (unsigned long long)total);
}

static void cmd_d(void)
{
    const Pos *p = &game.pos[game.n];
    char fen[128];
    for (int r = 7; r >= 0; r--) {
        printf(" %d ", r + 1);
        for (int c = 0; c < 8; c++) {
            int pc = p->board[r * 8 + c];
            int rim = (RIM >> (r * 8 + c)) & 1;
            char ch = pc == EMPTY ? (rim && !p->countdown ? ' ' : '.')
                    : (char)(pc / 6 == WHITE ? "PNBRQK"[pc % 6] : "pnbrqk"[pc % 6]);
            printf(" %c", ch);
        }
        printf("\n");
    }
    printf("    a b c d e f g h\n");
    pos_fen(p, fen);
    int term, res = pos_game_status(game.pos, game.n, &term);
    printf("fen: %s\ncountdown: %d\nrkey: %016llx\nttkey: %016llx\nstatus: %s %s\n",
           fen, p->countdown, (unsigned long long)p->rkey,
           (unsigned long long)pos_tt_key(p), result_str(res),
           term == TERM_NONE ? "" : termination_str(term));
}

/* Bench set: standard positions (the drop is out of reach) and positions
 * whose search crosses the drop. Changing this list changes the signature. */
static const struct { const char *fen; int depth; } BENCH[] = {
    {START_FEN, 5},
    {"r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 4},
    {"8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 5},
    {"r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 4},
    {"rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 4},
    {"r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 11", 4},
    {"r2q1rk1/pb1nbppp/1p2pn2/2pp4/3P4/1PNBPN2/PBQ2PPP/R4RK1 b - - 0 11", 4},
    {"r3r1k1/1b1nbppp/pq2pn2/1ppp4/3P4/1PNBPN2/PBQ1KPPP/R6R w - - 0 12", 5},
    {"4k3/2p5/3p4/1PP1P3/4K3/8/8/8 b - - 0 12", 7},
};

static void cmd_perftbench(void)
{
    char err[128];
    uint64_t total = 0;
    double t0 = now_s();
    for (size_t i = 0; i < sizeof BENCH / sizeof BENCH[0]; i++) {
        Pos p;
        pos_set_fen(&p, BENCH[i].fen, err, sizeof err);
        total += perft(&p, BENCH[i].depth);
    }
    double dt = now_s() - t0;
    printf("Nodes searched: %llu\n", (unsigned long long)total);
    printf("nps: %.0f\n", dt > 0 ? total / dt : 0.0);
    printf("time: %.3f s\n", dt);
}

/* positions for the search bench: the perft set plus middlegames before
 * the drop and endgames after it */
static const char *SEARCH_BENCH[] = {
    START_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
    "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 11",
    "r2q1rk1/pb1nbppp/1p2pn2/2pp4/3P4/1PNBPN2/PBQ2PPP/R4RK1 b - - 0 11",
    "r3r1k1/1b1nbppp/pq2pn2/1ppp4/3P4/1PNBPN2/PBQ1KPPP/R6R w - - 0 12",
    "4k3/2p5/3p4/1PP1P3/4K3/8/8/8 b - - 0 12",
    "8/2k5/2p1n3/3p4/3P4/2N1B3/3K4/8 w - - 0 20",
    "8/3k4/2q5/8/5Q2/4K3/8/8 w - - 0 25",
    "8/2kr4/2p5/8/4P3/3R4/3K4/8 b - - 0 30",
};
#define SEARCH_BENCH_DEPTH 7

static void cmd_bench(char *args)
{
    char err[128];
    uint64_t total = 0;
    double t0 = now_s();
    Limits lim = {.depth = SEARCH_BENCH_DEPTH, .wtime = -1, .btime = -1};
    for (size_t i = 0; i < sizeof SEARCH_BENCH / sizeof SEARCH_BENCH[0]; i++) {
        static Pos hist[1];
        if (!pos_set_fen(&hist[0], SEARCH_BENCH[i], err, sizeof err)) {
            printf("info string error bench position %zu: %s\n", i, err);
            exit(1);
        }
        search_clear();
        total += search_run(hist, 0, &lim, 0).nodes;
    }
    search_clear();
    double dt = now_s() - t0;
    printf("Nodes searched: %llu\n", (unsigned long long)total);
    printf("nps: %.0f\n", dt > 0 ? total / dt : 0.0);
    printf("time: %.3f s\n", dt);
}

/* A depth of 0..MAX_DEPTH, or -1 after an error line. perft recurses once
 * per ply, so an unbounded depth would overflow the stack. */
#define MAX_DEPTH 64
static int parse_depth(const char *s)
{
    char *end;
    long d = strtol(s, &end, 10);
    while (*end == ' ' || *end == '\t')
        end++;
    if (end == s || *end || d < 0 || d > MAX_DEPTH) {
        printf("info string error depth must be 0..%d\n", MAX_DEPTH);
        return -1;
    }
    return (int)d;
}

/* Player random: a reproducible random legal move, chosen from the position's TT key, the game length and RandomSeed,
 * so the match runner has two engines to play. */
static uint64_t mix(uint64_t x)
{
    x ^= x >> 33;
    x *= 0xFF51AFD7ED558CCDULL;
    x ^= x >> 33;
    return x;
}

static int material(const Pos *p, int c)
{
    int s = 0;
    for (int pt = PAWN; pt <= QUEEN; pt++)
        s += PIECE_VALUE[pt] * popcount(p->pcs[c][pt]);
    return s;
}

/* Player random and greedy: reproducible from the position, the game
 * length and RandomSeed */
static Move pick_simple(const Pos *p, const Move *ml, int n)
{
    uint64_t x = pos_tt_key(p) ^ (random_seed * 0x9E3779B97F4A7C15ULL) ^ (uint64_t)game.n;
    if (player == PLAYER_RANDOM)
        return ml[mix(x) % (uint64_t)n];
    int best = -1000000000, nbest = 0;
    Move ties[MAX_MOVES];
    for (int i = 0; i < n; i++) {
        Pos c;
        pos_make(p, ml[i], &c);
        int term, res = pos_status(&c, &term), s;
        if (res == RES_DRAW)
            s = 0;
        else if (res != RES_NONE)
            s = (res == RES_WHITE) == (p->side == WHITE) ? 1000000 : -1000000;
        else
            s = material(&c, p->side) - material(&c, !p->side);
        if (s > best) {
            best = s;
            nbest = 0;
        }
        if (s == best)
            ties[nbest++] = ml[i];
    }
    return ties[mix(x) % (uint64_t)nbest];
}

/* While the main thread searches, a second thread reads the input (uci_loop).
 * It passes stop on at once and keeps every other line in a queue for the main
 * thread. The search stays in the main thread, because the search in a thread
 * of its own made 2-3 % fewer nodes per CPU second on a busy machine (Apple M5
 * Pro, load 30), with the same instructions per node.
 *
 * Each go has a number. stop raises `stopped` to the number of the last go
 * read so far, which ends the running search and any go still in the queue,
 * never one read later. isready is answered once every command before it
 * except go is done, so also during a search. */
typedef struct {
    char *data;
    size_t elem, head, tail, size;
} Ring;

static void ring_push(Ring *r, const void *x)
{
    if (r->tail - r->head == r->size) {
        size_t size = r->size ? 2 * r->size : 64;
        char *data = malloc(size * r->elem);
        if (!data) {
            fprintf(stderr, "out of memory\n");
            exit(1);
        }
        for (size_t i = r->head; i < r->tail; i++)
            memcpy(data + (i - r->head) * r->elem, r->data + i % r->size * r->elem, r->elem);
        free(r->data);
        r->data = data;
        r->tail -= r->head;
        r->head = 0;
        r->size = size;
    }
    memcpy(r->data + r->tail++ % r->size * r->elem, x, r->elem);
}

static const void *ring_front(const Ring *r)
{
    return r->head < r->tail ? r->data + r->head % r->size * r->elem : NULL;
}

static struct {
    pthread_mutex_t lock;
    pthread_cond_t ready;
    Ring lines;            /* char *, the commands for the main thread */
    Ring owed;             /* uint64_t: a readyok once others_done reaches it */
    int eof;
    uint64_t gos;          /* go lines read */
    uint64_t done;         /* go lines answered */
    uint64_t infinite;     /* the number of the last go infinite read, 0 = none */
    uint64_t others_read, others_done;   /* the other lines in the queue */
    _Atomic uint64_t stopped;   /* written by the reader only */
} in = {.lock = PTHREAD_MUTEX_INITIALIZER, .ready = PTHREAD_COND_INITIALIZER,
        .lines = {.elem = sizeof(char *)}, .owed = {.elem = sizeof(uint64_t)}};

#define TOO_LONG "\001"   /* the queued line for an input line that was too long */

static uint64_t go_id;   /* of the go the main thread runs; 0 = from the command line */

static void cmd_go(char *args)
{
    Limits lim = {.wtime = -1, .btime = -1, .stopped = go_id ? &in.stopped : NULL, .id = go_id};
    static const char *VALUED[] = {"depth", "nodes", "movetime", "wtime", "btime",
                                   "winc", "binc", "movestogo", "mate"};
    for (char *t = strtok(args, " \t"); t; t = strtok(NULL, " \t")) {
        int valued = 0;
        for (size_t k = 0; k < sizeof VALUED / sizeof VALUED[0]; k++)
            valued |= !strcmp(t, VALUED[k]);
        if (!valued) {
            if (!strcmp(t, "searchmoves"))
                break;
            if (!strcmp(t, "infinite"))
                lim.infinite = go_id != 0;   /* no stop can come on the command line */
            continue;
        }
        char *v = strtok(NULL, " \t");
        if (!v)
            break;
        long long x = atoll(v);
        if (x < 0)
            x = 0;
        if (!strcmp(t, "depth")) lim.depth = x > MAX_PLY ? MAX_PLY : (int)x;
        else if (!strcmp(t, "nodes")) lim.nodes = (uint64_t)x;
        else if (!strcmp(t, "movetime")) lim.movetime = x > 1 << 30 ? 1 << 30 : (int)x;
        else if (!strcmp(t, "wtime")) lim.wtime = x > 1 << 30 ? 1 << 30 : (int)x;
        else if (!strcmp(t, "btime")) lim.btime = x > 1 << 30 ? 1 << 30 : (int)x;
        else if (!strcmp(t, "winc")) lim.winc = x > 1 << 30 ? 1 << 30 : (int)x;
        else if (!strcmp(t, "binc")) lim.binc = x > 1 << 30 ? 1 << 30 : (int)x;
        else if (!strcmp(t, "movestogo")) lim.movestogo = x > 1000 ? 1000 : (int)x;
    }
    const Pos *p = &game.pos[game.n];
    Move ml[MAX_MOVES];
    int n = pos_game_status(game.pos, game.n, &(int){0}) == RES_NONE ? gen_legal(p, ml) : 0;
    Move m = 0;
    if (n && player != PLAYER_SEARCH)
        m = pick_simple(p, ml, n);
    else if (n)
        m = search_run(game.pos, game.n, &lim, 1).best;
    /* UCI: the answer to go infinite comes after stop, not before */
    while (lim.infinite && lim.stopped && atomic_load(lim.stopped) < lim.id)
        nanosleep(&(struct timespec){0, 1000000}, NULL);
    char u[MOVE_TEXT] = "0000";
    if (m)
        move_uci(m, u);
    flockfile(stdout);
    printf("bestmove %s\n", u);
    fflush(stdout);
    funlockfile(stdout);
}

/* gen_noisy must give the captures and promotions of gen_legal, gen_quiet the
 * rest, and has_legal whether there is anything. Returns 0 if consistent. */
static int has_move(const Move *ml, int n, Move m)
{
    for (int i = 0; i < n; i++)
        if (ml[i] == m)
            return 1;
    return 0;
}

static int gen_check(const Pos *p, const Move *a, int na, char *why, int whylen)
{
    Move q[LIST_MOVES], r[LIST_MOVES];
    int nq = gen_noisy(p, q), nr = gen_quiet(p, r), want = 0;
    /* What the search leaves out: a rook or a bishop, and a knight that does not move
     * at once. With two pawns that can promote in place the list may also be full. */
    int in_place = popcount(pos_in_place(p, p->side)), left_out = 0;
    for (int i = 0; i < na; i++) {
        int from = MOVE_FROM(a[i]), to = MOVE_TO(a[i]), found = 0, pt = IN_PLACE_PT(a[i]);
        int moves_new = IN_PLACE(a[i]) && IN_PLACE_SQ(a[i]) == from;
        if (pt && (pt == ROOK || pt == BISHOP || (pt == KNIGHT && !moves_new) ||
                   (in_place > 1 && !has_move(q, nq, a[i]) && !has_move(r, nr, a[i])))) {
            left_out++;
            continue;
        }
        if (p->board[to] == EMPTY && !MOVE_PROMO(a[i]) &&
            !(to == p->ep && p->board[from] % 6 == PAWN && !moves_new)) {
            for (int j = 0; j < nr && !found; j++)
                found = r[j] == a[i];
            if (!found)
                return snprintf(why, whylen, "gen_quiet misses a move"), 1;
            continue;
        }
        want++;
        for (int j = 0; j < nq && !found; j++)
            found = q[j] == a[i];
        if (!found)
            return snprintf(why, whylen, "gen_noisy misses a move"), 1;
    }
    if (nq != want)
        return snprintf(why, whylen, "gen_noisy gives %d moves, not %d", nq, want), 1;
    if (nr != na - want - left_out)
        return snprintf(why, whylen, "gen_quiet gives %d moves, not %d", nr, na - want - left_out), 1;
    Move all[LIST_MOVES];
    int n = gen_search(p, all);
    for (int i = 0; i < n; i++)
        if (!has_move(q, nq, all[i]) && !has_move(r, nr, all[i]))
            return snprintf(why, whylen, "gen_search gives another move"), 1;
    if (n != nq + nr)
        return snprintf(why, whylen, "gen_search gives %d moves, not %d", n, nq + nr), 1;
    const char *bad = search_check(p, r, nr);
    if (bad)
        return snprintf(why, whylen, "%s", bad), 1;
    if (has_legal(p) != (na > 0))
        return snprintf(why, whylen, "has_legal is wrong with %d moves", na), 1;
    return 0;
}

/* gate 4.4: the flipped position must have the same eval (side to move's
 * view) and the mirrored move list. Returns 0 if consistent. */
static int sym_check(const Pos *p, int ply, char *why, int whylen)
{
    Pos f, ff;
    pos_flip(p, &f);
    pos_flip(&f, &ff);
    if (!pos_verify(&f) || ff.rkey != p->rkey || memcmp(ff.board, p->board, 64))
        return snprintf(why, whylen, "flip is not consistent"), 1;
    int e1 = eval(p, &nn, ply), e2 = eval(&f, &nn, 0);
    if (e1 != e2)
        return snprintf(why, whylen, "eval %d, flipped %d", e1, e2), 1;
    if (nnue_loaded && p->result == RES_NONE) {   /* vector code and kept sums */
        int got = nnue_eval_kept(p, &nn, ply), want = nnue_eval_ref(p);
        if (got == want)
            got = nnue_eval(p, &nn, ply);
        if (got != want)
            return snprintf(why, whylen, "net %d, from scratch %d", got, want), 1;
    }
    Move a[MAX_MOVES], b[MAX_MOVES];
    int na = gen_legal(p, a), nb = gen_legal(&f, b);
    if (na != nb)
        return snprintf(why, whylen, "%d moves, flipped %d", na, nb), 1;
    for (int i = 0; i < na; i++) {
        Move m = MAKE_MOVE(MOVE_FROM(a[i]) ^ 56, MOVE_TO(a[i]) ^ 56, MOVE_PROMO(a[i]));
        if (IN_PLACE(a[i]))
            m |= MAKE_IN_PLACE(IN_PLACE_SQ(a[i]) ^ 56, IN_PLACE_PT(a[i]));
        int found = 0;
        for (int j = 0; j < nb && !found; j++)
            found = b[j] == m;
        if (!found)
            return snprintf(why, whylen, "mirrored move missing"), 1;
    }
    return gen_check(p, a, na, why, whylen) || gen_check(&f, b, nb, why, whylen);
}

/* what random games never reach: stalemate with a pinned pawn that has an
 * empty square in front of it, before and after the drop */
static const char *SYM_FENS[] = {
    "8/k7/8/2bb4/8/8/6P1/5n1K w - - 0 5",
    "8/1k6/8/2bb4/8/5P2/4n1K1/8 w - - 0 20",
};

/* where every eighth random game starts: pawns that can promote in place, which games
 * from the start position almost never have */
static const char *SYM_IN_PLACE[] = {
    "8/2pk2P1/3p4/8/4P3/2N5/1p2K3/8 b - - 0 15",
    "8/1P2P3/3k4/3p4/4P3/2n1K3/2p2p2/8 w - - 0 14",
    "8/2ppkpp1/2nb1n2/3P4/1P2q1b1/1R1Q1N2/1p1PKPP1/8 w - - 0 13",
};

static void cmd_symtest(char *args)
{
    int games = 0;
    unsigned long long seed = 1;
    sscanf(args, "%d %llu", &games, &seed);
    if (games < 0 || games > 1000000)
        games = 0;
    uint64_t x = seed, plies = 0, fails = 0, searched = 0;
    char err[128], why[96], fen[128];
    for (size_t i = 0; i < sizeof SYM_FENS / sizeof SYM_FENS[0]; i++) {
        Pos p;
        int term;
        int bad = !pos_set_fen(&p, SYM_FENS[i], err, sizeof err);
        if (bad)
            snprintf(why, sizeof why, "bad FEN");
        else if (pos_status(&p, &term) != RES_DRAW)
            bad = snprintf(why, sizeof why, "not a stalemate");
        else
            bad = sym_check(&p, 0, why, sizeof why);
        if (bad) {
            fails++;
            printf("info string symtest FAIL %s: %s\n", SYM_FENS[i], why);
        }
    }
    for (int g = 0; g < games; g++) {
        Pos p;
        pos_set_fen(&p, g % 8 == 7 ? SYM_IN_PLACE[g / 8 % 3] : START_FEN, err, sizeof err);
        for (int ply = 0; ply < 300; ply++) {
            plies++;
            int bad = sym_check(&p, ply % NN_MAX_PLY, why, sizeof why);
            if (!bad && (plies % 389 == 0 || (g % 8 == 7 && ply < 2)) && p.result == RES_NONE) {
                /* the search too: same score at a fixed depth from a clean
                 * state (killers, history, TT), on the flipped position */
                Limits lim = {.depth = 4, .wtime = -1, .btime = -1};
                Pos f;
                pos_flip(&p, &f);
                search_clear();
                int s1 = search_run(&p, 0, &lim, 0).score;
                search_clear();
                int s2 = search_run(&f, 0, &lim, 0).score;
                if (s1 != s2)
                    bad = snprintf(why, sizeof why, "depth 4 score %d, flipped %d", s1, s2);
                searched++;
            }
            if (bad) {
                if (fails++ < 5) {
                    pos_fen(&p, fen);
                    printf("info string symtest FAIL %s: %s\n", fen, why);
                }
            }
            Move ml[MAX_MOVES];
            int n = p.result == RES_NONE ? gen_legal(&p, ml) : 0;
            if (!n || p.halfmove >= 100)
                break;
            x = mix(x + 0x9E3779B97F4A7C15ULL);
            /* 80 % toward the centre, so games survive the drop */
            Move m = ml[x % (uint64_t)n];
            if ((x >> 40) % 10 < 8) {
                int best = -1;
                for (int i = 0; i < n; i++) {
                    int to = MOVE_TO(ml[i]);
                    int c = ((INNER >> to) & 1) * 4 + (int)((x >> (i % 32)) & 3);
                    if (c > best) {
                        best = c;
                        m = ml[i];
                    }
                }
            }
            Pos c;
            pos_make(&p, m, &c);
            p = c;
        }
    }
    search_clear();
    printf("symtest %d games %llu positions (%llu searched) %llu failures\n", games,
           (unsigned long long)plies, (unsigned long long)searched, (unsigned long long)fails);
}

/* name NAME [value VALUE]; names match without regard to case, as UCI asks.
 * An unknown name or a refused value is an error line: an A/B of two engines
 * that silently play the same would read as a NULL verdict. */
static void set_option(char *args)
{
    char name[64] = "", val[1024] = "", why[1280];
    char *nm = strstr(args, "name "), *v = nm ? strstr(nm + 5, " value") : NULL;
    if (v && v[6] && v[6] != ' ' && v[6] != '\t')
        v = NULL;   /* a name that goes on after "value" */
    if (!nm) {
        printf("info string error setoption needs name NAME value VALUE\n");
        return;
    }
    snprintf(name, sizeof name, "%.*s", v ? (int)(v - nm - 5) : (int)strlen(nm + 5), nm + 5);
    if (v)
        snprintf(val, sizeof val, "%s", v + 6 + strspn(v + 6, " \t"));
    for (char *t = name, *end = t + strlen(t); end > t && strchr(" \t", end[-1]);)
        *--end = 0;
    for (char *t = val, *end = t + strlen(t); end > t && strchr(" \t\r\n", end[-1]);)
        *--end = 0;

    if (!strcasecmp(name, "UCI_Variant")) {
        if (strcmp(val, "trapdoor"))
            printf("info string error only UCI_Variant trapdoor is supported\n");
    } else if (!strcasecmp(name, "RandomSeed")) {
        char *end;
        unsigned long long seed = strtoull(val, &end, 10);
        if (!isdigit((unsigned char)*val) || *end)
            printf("info string error RandomSeed takes a number\n");
        else
            random_seed = seed;
    } else if (!strcasecmp(name, "Hash")) {
        char *end;
        long mb = strtol(val, &end, 10);
        if (end == val || *end || mb < 1 || mb > 4096)
            printf("info string error Hash takes 1 to 4096\n");
        else
            tt_resize((int)mb);
    } else if (!strcasecmp(name, "Threads")) {
        char *end;
        long n = strtol(val, &end, 10);
        if (end == val || *end || n < 1 || n > SEARCH_MAX_THREADS)
            printf("info string error Threads takes 1 to %d\n", SEARCH_MAX_THREADS);
        else if (!search_threads((int)n))
            printf("info string error no memory for %ld threads\n", n);
    } else if (!strcasecmp(name, "Player")) {
        if (!strcmp(val, "search")) player = PLAYER_SEARCH;
        else if (!strcmp(val, "random")) player = PLAYER_RANDOM;
        else if (!strcmp(val, "greedy")) player = PLAYER_GREEDY;
        else printf("info string error Player is search, random or greedy\n");
    } else if (!strcasecmp(name, "EvalFile")) {
        /* the path of a net, or <builtin>; nothing or <empty> = the hand-written eval */
        if (!*val || !strcmp(val, "<empty>"))
            nnue_unload();
        else if (!(strcmp(val, NN_BUILTIN) ? nnue_load(val, why, sizeof why)
                                           : nnue_load_builtin(why, sizeof why)))
            printf("info string error EvalFile %s\n", why);
        search_clear();   /* what it stored came from the other eval */
    } else if (!search_set_option(name, val)) {
        printf("info string error unknown option %s\n", name);
    }
}

void uci_init(void)
{
    char err[128];
    pos_set_fen(&game.pos[0], START_FEN, err, sizeof err);
    game.n = 0;
}

/* for the commands whose result must be the same every time */
static void with_one_thread(void (*cmd)(char *), char *args)
{
    int n = search_thread_count();
    search_threads(1);
    cmd(args);
    if (!search_threads(n))
        printf("info string error no memory for %d threads, 1 is left\n", n);
}

static int is_cmd(const char *line, const char *cmd)
{
    line += strspn(line, " \t");
    size_t n = strlen(cmd);
    return !strncmp(line, cmd, n) && (!line[n] || strchr(" \t\r\n", line[n]));
}

/* the word w among the words of line, as cmd_go splits them */
static int has_word(const char *line, const char *w)
{
    size_t n = strlen(w);
    for (const char *s = line; *(s += strspn(s, " \t\r\n"));) {
        size_t k = strcspn(s, " \t\r\n");
        if (k == n && !strncmp(s, w, n))
            return 1;
        s += k;
    }
    return 0;
}

static void stop_upto(uint64_t go)
{
    if (atomic_load(&in.stopped) < go)
        atomic_store(&in.stopped, go);
}

static void ready_ok(void)
{
    flockfile(stdout);
    printf("readyok\n");
    fflush(stdout);
    funlockfile(stdout);
}

/* a line for the main thread, under in.lock */
static void queue(const char *line)
{
    char *copy = strdup(line);
    if (!copy) {
        fprintf(stderr, "out of memory\n");
        exit(1);
    }
    if (is_cmd(line, "go")) {
        in.gos++;
        if (has_word(line, "infinite"))
            in.infinite = in.gos;
    } else {
        in.others_read++;
    }
    ring_push(&in.lines, &copy);
    pthread_cond_signal(&in.ready);
}

static void *reader(void *unused)
{
    (void)unused;
    static char line[1 << 16];
    int quit = 0;
    while (!quit && fgets(line, sizeof line, stdin)) {
        size_t n = strlen(line);
        if (strspn(line, " \t\r\n") == n)
            continue;
        pthread_mutex_lock(&in.lock);
        if (n == sizeof line - 1 && line[n - 1] != '\n') {
            /* longer than the buffer: drop the rest of the line, one error in
             * its turn, so its tail never runs as a second command */
            int c;
            while ((c = getchar()) != EOF && c != '\n')
                ;
            queue(TOO_LONG);
        } else if (is_cmd(line, "stop")) {
            stop_upto(in.gos);
        } else if (is_cmd(line, "isready")) {
            if (in.others_done == in.others_read)
                ready_ok();
            else
                ring_push(&in.owed, &in.others_read);
        } else {
            quit = is_cmd(line, "quit");
            if (quit)
                stop_upto(in.gos);
            else if (in.infinite > in.done)   /* a command after go infinite ends it */
                stop_upto(in.infinite);
            queue(line);
        }
        pthread_mutex_unlock(&in.lock);
        /* the loop ends with quit: on Linux exit() waits for the lock of stdin, and a read holds
         * it until the other side closes the pipe, so the engine would not end */
    }
    pthread_mutex_lock(&in.lock);
    if (in.infinite > in.done)   /* nobody is left to send stop */
        stop_upto(in.infinite);
    in.eof = 1;
    pthread_cond_signal(&in.ready);
    pthread_mutex_unlock(&in.lock);
    return NULL;
}

void uci_loop(void)
{
    pthread_t th;
    if (pthread_create(&th, NULL, reader, NULL)) {
        fprintf(stderr, "no thread to read the input\n");
        exit(1);
    }
    pthread_detach(th);
    for (;;) {
        pthread_mutex_lock(&in.lock);
        while (!ring_front(&in.lines) && !in.eof)
            pthread_cond_wait(&in.ready, &in.lock);
        char *line = NULL;
        if (ring_front(&in.lines)) {
            line = *(char *const *)ring_front(&in.lines);
            in.lines.head++;
        }
        int go = line && is_cmd(line, "go");
        if (go)
            go_id++;
        pthread_mutex_unlock(&in.lock);
        if (!line)
            return;
        int more = 1;
        if (!strcmp(line, TOO_LONG)) {
            printf("info string error input line longer than %d bytes\n", (1 << 16) - 2);
            fflush(stdout);
        } else {
            more = uci_command(line);
        }
        free(line);
        pthread_mutex_lock(&in.lock);
        if (go) {
            in.done = go_id;
        } else {
            in.others_done++;
            const uint64_t *at;
            while ((at = ring_front(&in.owed)) && *at <= in.others_done) {
                ready_ok();
                in.owed.head++;
            }
        }
        pthread_mutex_unlock(&in.lock);
        if (!more)
            return;
    }
}

#define VERSION "1.0"   /* the released version; docs/releasing.md */

/* Returns 0 on quit. */
int uci_command(char *line)
{
    line[strcspn(line, "\r\n")] = 0;
    char *cmd = line;
    while (*cmd == ' ' || *cmd == '\t')
        cmd++;
    char *args = cmd + strcspn(cmd, " \t");
    if (*args)
        *args++ = 0;

    if (!strcmp(cmd, "quit")) {
        return 0;
    } else if (!strcmp(cmd, "stop")) {
        /* nothing to stop */
    } else if (!strcmp(cmd, "uci")) {
        printf("id name TrapDoorEngine " VERSION "\nid author IchNukeDichWeg\n");
        printf("option name UCI_Variant type combo default trapdoor var trapdoor\n");
        printf("option name Hash type spin default 64 min 1 max 4096\n");
        printf("option name Threads type spin default 1 min 1 max %d\n", SEARCH_MAX_THREADS);
        printf("option name Player type combo default search var search var random var greedy\n");
        printf("option name RandomSeed type spin default 0 min 0 max 2147483647\n");
        printf("option name EvalFile type string default " NN_BUILTIN "\n");
        search_print_options();
        printf("uciok\n");
    } else if (!strcmp(cmd, "isready")) {
        printf("readyok\n");
    } else if (!strcmp(cmd, "ucinewgame")) {
        uci_init();
        search_clear();
    } else if (!strcmp(cmd, "setoption")) {
        set_option(args);
    } else if (!strcmp(cmd, "position")) {
        cmd_position(args);
    } else if (!strcmp(cmd, "push")) {
        char *t = strtok(args, " \t");
        if (!t || game_full(&game) || !push_move(&game, t))
            printf("info string error illegal move %s\n", t ? t : "");
    } else if (!strcmp(cmd, "perft")) {
        int d = parse_depth(args);
        if (d < 0)
            return fflush(stdout), 1;
        double t0 = now_s();
        uint64_t nodes = perft(&game.pos[game.n], d);
        printf("Nodes searched: %llu\ntime: %.3f s\n", (unsigned long long)nodes,
               now_s() - t0);
    } else if (!strcmp(cmd, "divide")) {
        int d = parse_depth(args);
        if (d >= 0)
            cmd_divide(d < 1 ? 1 : d);
    } else if (!strcmp(cmd, "moves")) {
        Move ml[MAX_MOVES];
        char u[MOVE_TEXT];
        int n = gen_legal(&game.pos[game.n], ml);
        for (int i = 0; i < n; i++) {
            move_uci(ml[i], u);
            printf(i ? " %s" : "%s", u);
        }
        printf("\n");
    } else if (!strcmp(cmd, "go")) {
        cmd_go(args);
    } else if (!strcmp(cmd, "state")) {
        cmd_state();
    } else if (!strcmp(cmd, "d")) {
        cmd_d();
    } else if (!strcmp(cmd, "bench")) {
        with_one_thread(cmd_bench, args);
    } else if (!strcmp(cmd, "perftbench")) {
        cmd_perftbench();
    } else if (!strcmp(cmd, "eval")) {
        printf("eval %d\n", eval(&game.pos[game.n], &nn, 0));
    } else if (!strcmp(cmd, "exact")) {
        int d = parse_depth(args), want = 0;
        if (d > 0) {
            int got = search_exact(&game.pos[game.n], d, &want);
            printf("exact %d %d\n", got, want);
        }
    } else if (!strcmp(cmd, "datagen")) {
        with_one_thread(cmd_datagen, args);
    } else if (!strcmp(cmd, "symtest")) {
        with_one_thread(cmd_symtest, args);
    } else if (*cmd) {
        printf("info string unknown command %s\n", cmd);
    }
    fflush(stdout);
    return 1;
}
