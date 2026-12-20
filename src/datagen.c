/* datagen.c -- the datagen command: self-play games into one data file.
 *
 *   datagen PATH GAMES SEED NODES [decided] [openings]
 *
 * Every game starts from the start position with 6-10 random legal moves and
 * then both sides search NODES nodes per move. Only the rules end a game,
 * plus one referee call that tools/match.py makes too: bare kings, or king
 * and one minor piece against a bare king, is a draw after the drop.
 *
 * decided: a game stops when both sides have seen DECIDED_CP or more for the
 * same side over DECIDED_PLIES plies in a row after the drop, and that side
 * gets the win. One game in FULL_GAMES goes on to its end, so the data still
 * shows how a won game is won.
 * openings: in one game in SCORED_OPENINGS the random opening positions are
 * searched too. The move stays random; the record gets the score. Without
 * this no search ever starts with a countdown above 18. It makes real data for
 * 19 and 20; above that too few different positions exist for a net.
 * Neither option changes the moves or scores of the rest of a game.
 *
 * A game depends only on SEED and its number, counting the games an opening
 * ended early (the hash and the histories are cleared before each), so the
 * same arguments and Hash give the same file.
 * Lines: "datagen game G positions P" after every game, and "datagen done G
 * games P positions" at the end; a run without the last line is incomplete.
 * tools/datagen.py runs this on many cores. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "data.h"
#include "datagen.h"
#include "movegen.h"
#include "search.h"

#define MAX_PLIES 2048
/* PROMPT 6 says 4-8. With 4, 77 % of 285,679 games at 20,000 nodes were copies
 * of another game, with 5 22 %, with 6 3 %, with 7 0.4 % (19.12.2026). */
#define MIN_RANDOM 6
#define MAX_RANDOM 10

/* In 30,000 games at 10,000 nodes 78 % got that far, 20 % of all searches came
 * after it, and the result was another one in 0.05 % (19.12.2026). */
#define DECIDED_CP 1000
#define DECIDED_PLIES 6
#define FULL_GAMES 5
#define SCORED_OPENINGS 4

static uint64_t next_random(uint64_t *state)   /* splitmix64 */
{
    uint64_t z = *state += 0x9E3779B97F4A7C15ULL;
    z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ z >> 27) * 0x94D049BB133111EBULL;
    return z ^ z >> 31;
}

static int insufficient(const Pos *p)
{
    if (p->countdown)
        return 0;
    for (int c = WHITE; c <= BLACK; c++)
        if (p->pcs[c][PAWN] | p->pcs[c][ROOK] | p->pcs[c][QUEEN])
            return 0;
    return popcount(p->all) <= 3;   /* two kings and at most one minor */
}

static int noisy(const Pos *p, Move m)
{
    return p->board[MOVE_TO(m)] != EMPTY || MOVE_PROMO(m) ||
           (MOVE_TO(m) == p->ep && p->board[MOVE_FROM(m)] % 6 == PAWN);
}

/* One game into pos[] and rec[]. Returns the number of records, or 0 when
 * the random opening already ended the game (or it ran out of plies). */
static int play(uint64_t *rng, uint64_t nodes, int decided, int openings, Pos *pos, Record *rec,
                int *result)
{
    char err[128];
    int run = 0;                     /* plies in a row; the sign is the side */
    uint64_t own = *rng ^ 0x5851F42D4C957F2DULL;   /* the options leave *rng alone */
    if (next_random(&own) % FULL_GAMES == 0)
        decided = 0;
    if (next_random(&own) % SCORED_OPENINGS)
        openings = 0;
    int term, n = 0, opening = MIN_RANDOM + (int)(next_random(rng) % (MAX_RANDOM - MIN_RANDOM + 1));
    Limits lim = {.nodes = nodes, .wtime = -1, .btime = -1};
    pos_set_fen(&pos[0], START_FEN, err, sizeof err);
    search_clear();
    for (;;) {
        *result = pos_game_status(pos, n, &term);
        if (*result == RES_NONE && insufficient(&pos[n]))
            *result = RES_DRAW;
        if (*result != RES_NONE)
            return n > opening ? n : 0;
        if (n == MAX_PLIES)
            return 0;
        Record *r = &rec[n];
        rec_pack(&pos[n], r);
        if (n < opening) {
            Move ml[MAX_MOVES];
            int nm = gen_legal(&pos[n], ml);
            r->move = ml[next_random(rng) % (uint64_t)nm];
            if (openings) {
                SearchResult s = search_run(pos, n, &lim, 0);
                r->score = (int16_t)s.score;
                r->depth = (uint8_t)(s.depth < 1 ? 1 : s.depth);
                r->extra = (uint8_t)(REC_RANDOM | (noisy(&pos[n], s.best) ? REC_NOISY : 0));
            }
        } else {
            if (n == opening && openings)
                search_clear();   /* the game goes on as without the option */
            SearchResult s = search_run(pos, n, &lim, 0);
            r->move = s.best;
            r->score = (int16_t)s.score;
            r->depth = (uint8_t)(s.depth < 1 ? 1 : s.depth);
        }
        if (decided && n >= opening && !pos[n].countdown) {
            int white = pos[n].side == WHITE ? r->score : -r->score;
            int sign = white >= DECIDED_CP ? 1 : white <= -DECIDED_CP ? -1 : 0;
            run = sign && run * sign > 0 ? run + sign : sign;
            if (abs(run) == DECIDED_PLIES) {
                *result = run > 0 ? RES_WHITE : RES_BLACK;
                return n + 1;
            }
        }
        pos_make(&pos[n], r->move, &pos[n + 1]);
        n++;
    }
}

void cmd_datagen(char *args)
{
    char path[1024];
    long long games, nodes;
    unsigned long long seed;
    int used = 0, decided = 0, openings = 0;
    int ok = sscanf(args, "%1023s %lld %llu %lld%n", path, &games, &seed, &nodes, &used) == 4 &&
             games >= 1 && games <= 0xFFFFFFFFLL && nodes >= 1;
    char *save = 0;
    for (char *w = ok ? strtok_r(args + used, " \t\r\n", &save) : 0; w;
         w = strtok_r(0, " \t\r\n", &save)) {
        if (!strcmp(w, "decided"))
            decided = 1;
        else if (!strcmp(w, "openings"))
            openings = 1;
        else
            ok = 0;
    }
    if (!ok) {
        printf("info string error datagen needs PATH GAMES SEED NODES [decided] [openings]\n");
        return;
    }
    FILE *f = fopen(path, "wbx");   /* never overwrite data */
    Pos *pos = malloc(sizeof *pos * (MAX_PLIES + 1));
    Record *rec = malloc(sizeof *rec * MAX_PLIES);
    uint32_t head[2] = {sizeof(Record), 0};
    if (!f || !pos || !rec || fwrite(DATA_MAGIC, 8, 1, f) != 1 ||
        fwrite(head, sizeof head, 1, f) != 1) {
        printf("info string error datagen cannot create %s\n", path);
        if (f)
            fclose(f);
        free(pos);
        free(rec);
        return;
    }
    unsigned long long total = 0;
    long long g = 0;
    uint64_t base = seed;
    base = next_random(&base);
    for (long long k = 0; g < games; k++) {
        uint64_t rng = base + (uint64_t)k * 0xD1342543DE82EF95ULL;
        int result, n = play(&rng, (uint64_t)nodes, decided, openings, pos, rec, &result);
        if (!n)
            continue;   /* decided inside the random opening */
        for (int i = 0; i < n; i++) {
            int side = REC_SIDE(&rec[i]);
            int res = result == RES_DRAW ? 1 : (result == RES_WHITE) == (side == WHITE) ? 2 : 0;
            rec[i].game = (uint32_t)g;
            rec[i].flags |= (uint8_t)(res << 1);
        }
        if (fwrite(rec, sizeof *rec, (size_t)n, f) != (size_t)n || fflush(f)) {
            printf("info string error datagen write failed (disk full?)\n");
            g = -1;
            break;
        }
        g++;
        total += (unsigned long long)n;
        printf("datagen game %lld positions %llu\n", g, total);
        fflush(stdout);
    }
    int closed = fclose(f) == 0;
    free(pos);
    free(rec);
    search_clear();
    if (g == games && closed)
        printf("datagen done %lld games %llu positions\n", g, total);
    else if (!closed)
        printf("info string error datagen close failed (disk full?)\n");
}
