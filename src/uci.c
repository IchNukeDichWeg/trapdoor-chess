/* uci.c -- the UCI loop plus the debug commands the test suites drive.
 *
 * Standard: uci, isready, ucinewgame, setoption, position, quit.
 * Debug and test commands (not UCI):
 *   perft N      leaf count to depth N
 *   divide N     leaf count per root move, then the total
 *   moves        legal moves of the current position
 *   push MOVE    play one move on the current game (the fuzz driver's step)
 *   state        one line for the fuzz driver: countdown, game status, both
 *                keys, legal moves, FEN
 *   d            board, FEN, keys
 *   bench        fixed perft set, prints the node signature and speed
 *                (a perft bench until the search lands in M3)
 * Until M3, `go` answers with a reproducible random legal move (option
 * RandomSeed), only so the match runner has something to play. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "movegen.h"
#include "uci.h"

#define MAX_GAME 4096

typedef struct {
    Pos pos[MAX_GAME];   /* pos[0] the root, pos[n] the current position */
    int n;
} Game;

static Game game;
static uint64_t random_seed = 0;   /* UCI option RandomSeed */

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

/* Game-level status, the oracle's Game.status order: the drop and
 * mate/stalemate first, then threefold repetition, then the 50-move rule. */
static int game_status(const Game *g, int *term)
{
    const Pos *p = &g->pos[g->n];
    int res = pos_status(p, term);
    if (res != RES_NONE)
        return res;
    int reps = 0;
    for (int i = 0; i <= g->n; i++)
        reps += g->pos[i].rkey == p->rkey;
    if (reps >= 3) {
        *term = TERM_THREEFOLD;
        return RES_DRAW;
    }
    if (p->halfmove >= 100) {
        *term = TERM_FIFTY;
        return RES_DRAW;
    }
    *term = TERM_NONE;
    return RES_NONE;
}

static int parse_move(const Pos *p, const char *s, Move *out)
{
    Move ml[MAX_MOVES];
    int n = gen_legal(p, ml);
    char u[6];
    for (int i = 0; i < n; i++) {
        move_uci(ml[i], u);
        if (!strcmp(u, s)) {
            *out = ml[i];
            return 1;
        }
    }
    return 0;
}

static int push_move(Game *g, const char *s)
{
    Move m;
    if (g->n + 1 >= MAX_GAME || !parse_move(&g->pos[g->n], s, &m))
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
    char *mv = strstr(args, " moves");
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
    } else {
        printf("info string error position needs startpos or fen\n");
        return;
    }
    next.n = 0;
    if (mv) {
        for (char *t = strtok(mv + 6, " \t\r\n"); t; t = strtok(NULL, " \t\r\n"))
            if (!push_move(&next, t)) {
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
    char ucis[MAX_MOVES][6], fen[128];
    int n = gen_legal(p, ml), term;
    for (int i = 0; i < n; i++) {
        move_uci(ml[i], ucis[i]);
#ifndef NDEBUG
        Pos child;   /* the fuzz drives this: assert every child, not only the played one */
        pos_make(p, ml[i], &child);
#endif
    }
    qsort(ucis, (size_t)n, sizeof ucis[0], cmp_str);
    int res = game_status(&game, &term);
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
    char u[6];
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
    int term, res = game_status(&game, &term);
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

static void cmd_bench(void)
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

/* M2 placeholder until the search lands (M3): a reproducible random legal
 * move, chosen from the position's TT key, the game length and RandomSeed,
 * so the match runner has two engines to play. */
static void cmd_go(void)
{
    const Pos *p = &game.pos[game.n];
    Move ml[MAX_MOVES];
    int n = gen_legal(p, ml);
    if (!n) {
        printf("bestmove 0000\n");
        return;
    }
    uint64_t x = pos_tt_key(p) ^ (random_seed * 0x9E3779B97F4A7C15ULL) ^ (uint64_t)game.n;
    x ^= x >> 33;
    x *= 0xFF51AFD7ED558CCDULL;
    x ^= x >> 33;
    char u[6];
    move_uci(ml[x % (uint64_t)n], u);
    printf("bestmove %s\n", u);
}

void uci_init(void)
{
    char err[128];
    pos_set_fen(&game.pos[0], START_FEN, err, sizeof err);
    game.n = 0;
}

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
    } else if (!strcmp(cmd, "uci")) {
        printf("id name TrapDoorEngine\nid author IchNukeDichWeg\n");
        printf("option name UCI_Variant type combo default trapdoor var trapdoor\n");
        printf("option name RandomSeed type spin default 0 min 0 max 2147483647\n");
        printf("uciok\n");
    } else if (!strcmp(cmd, "isready")) {
        printf("readyok\n");
    } else if (!strcmp(cmd, "ucinewgame")) {
        uci_init();
    } else if (!strcmp(cmd, "setoption")) {
        char *v = strstr(args, "value ");
        if (strstr(args, "UCI_Variant") && v && strncmp(v + 6, "trapdoor", 8))
            printf("info string error only UCI_Variant trapdoor is supported\n");
        if (strstr(args, "RandomSeed") && v)
            random_seed = strtoull(v + 6, NULL, 10);
    } else if (!strcmp(cmd, "position")) {
        cmd_position(args);
    } else if (!strcmp(cmd, "push")) {
        char *t = strtok(args, " \t");
        if (!t || !push_move(&game, t))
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
        char u[6];
        int n = gen_legal(&game.pos[game.n], ml);
        for (int i = 0; i < n; i++) {
            move_uci(ml[i], u);
            printf(i ? " %s" : "%s", u);
        }
        printf("\n");
    } else if (!strcmp(cmd, "go")) {
        cmd_go();
    } else if (!strcmp(cmd, "state")) {
        cmd_state();
    } else if (!strcmp(cmd, "d")) {
        cmd_d();
    } else if (!strcmp(cmd, "bench")) {
        cmd_bench();
    } else if (*cmd) {
        printf("info string unknown command %s\n", cmd);
    }
    fflush(stdout);
    return 1;
}
