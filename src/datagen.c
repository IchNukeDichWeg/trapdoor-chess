/* datagen.c -- the datagen command: self-play games into one data file.
 *
 *   datagen PATH GAMES SEED NODES
 *
 * Every game starts from the start position with 6-10 random legal moves and
 * then both sides search NODES nodes per move. Only the rules end a game,
 * plus one referee call that tools/match.py makes too: bare kings, or king
 * and one minor piece against a bare king, is a draw after the drop.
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

/* One game into pos[] and rec[]. Returns the number of records, or 0 when
 * the random opening already ended the game (or it ran out of plies). */
static int play(uint64_t *rng, uint64_t nodes, Pos *pos, Record *rec, int *result)
{
    char err[128];
    int term, n = 0, opening = MIN_RANDOM + (int)(next_random(rng) % (MAX_RANDOM - MIN_RANDOM + 1));
    Limits lim = {0, nodes, 0, -1, -1, 0, 0, 0};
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
        } else {
            SearchResult s = search_run(pos, n, &lim, 0);
            r->move = s.best;
            r->score = (int16_t)s.score;
            r->depth = (uint8_t)(s.depth < 1 ? 1 : s.depth);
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
    if (sscanf(args, "%1023s %lld %llu %lld", path, &games, &seed, &nodes) != 4 ||
        games < 1 || games > 0xFFFFFFFFLL || nodes < 1) {
        printf("info string error datagen needs PATH GAMES SEED NODES\n");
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
        int result, n = play(&rng, (uint64_t)nodes, pos, rec, &result);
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
