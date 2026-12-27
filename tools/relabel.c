/* relabel.c -- new training positions from the games of tools/datagen.py.
 *
 * tools/relabel.py runs it on whole directories, with a progress line.
 *
 *   build/relabel games IN.tdd OUT.tdd NODES
 *   build/relabel tree IN.tdd OUT.tdd SEED EVERY ROOT_NODES SAMPLES NODES [before]
 *
 * Both write a data file (src/data.h) that tools/train.py packs like any other. The
 * net built into the engine gives the labels. OUT is never overwritten.
 *
 * games: searches the positions of IN again that the packer uses, NODES nodes
 * each, and writes them with the new score, depth and move. The hash table lives as long as a
 * game, as in datagen: scores from an empty table are worse. The result stays. The
 * file is for training only: the moves are those of the new search, so no game
 * can be replayed from it. Pack it without the old file: the split into training and
 * validation can put the same game on the other side.
 *
 * tree: the positions that the search asks the net about are not those of the games. One
 * position in EVERY of IN is searched with ROOT_NODES nodes, SAMPLES of the
 * positions it evaluated are kept at random, and each is searched from an empty table
 * with NODES nodes. They are records with REC_RANDOM: no result belongs to them. A
 * countdown of 1 to 12 at the root counts double. The records of one root are one game.
 * With `before` only positions before the drop count, as roots and as samples. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/data.h"
#include "../src/nnue.h"
#include "../src/search.h"

#define MAX_GAME 2048
#define MAX_SAMPLES 256

void tree_hook(const Pos *p);      /* src/search.c calls it with -DTREE_HOOK */

static Pos sample[MAX_SAMPLES];
static uint64_t rng, seen;
static int samples, taking, before;

static uint64_t next_random(void)   /* splitmix64 */
{
    uint64_t z = rng += 0x9E3779B97F4A7C15ULL;
    z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ z >> 27) * 0x94D049BB133111EBULL;
    return z ^ z >> 31;
}

/* keeps `samples` of all positions, each with the same chance */
void tree_hook(const Pos *p)
{
    if (!taking || (before && !p->countdown))
        return;
    uint64_t at = seen < (uint64_t)samples ? seen : next_random() % (seen + 1);
    seen++;
    if (at < (uint64_t)samples)
        sample[at] = *p;
}

static int noisy(const Pos *p, Move m)      /* as in src/datagen.c */
{
    return p->board[MOVE_TO(m)] != EMPTY || MOVE_PROMO(m) || IN_PLACE(m) ||
           (MOVE_TO(m) == p->ep && p->board[MOVE_FROM(m)] % 6 == PAWN);
}

static SearchResult label(const Pos *hist, int n, uint64_t nodes, Record *r)
{
    Limits lim = {.nodes = nodes, .wtime = -1, .btime = -1};
    SearchResult s = search_run(hist, n, &lim, 0);
    rec_set_move(r, s.best);
    r->score = (int16_t)s.score;
    r->depth = (uint8_t)(s.depth < 1 ? 1 : s.depth);
    return s;
}

static void put(const Record *r, FILE *out)
{
    if (fwrite(r, sizeof *r, 1, out) != 1) {
        perror("relabel");
        exit(1);
    }
}

int main(int argc, char **argv)
{
    static Pos pos[MAX_GAME];
    char err[128], magic[8];
    uint32_t head[2];
    int tree = (argc == 9 || (argc == 10 && !strcmp(argv[9], "before"))) && !strcmp(argv[1], "tree");
    if (!tree && !(argc == 5 && !strcmp(argv[1], "games"))) {
        fprintf(stderr, "relabel games IN OUT NODES | relabel tree IN OUT SEED EVERY ROOT_NODES SAMPLES NODES [before]\n");
        return 2;
    }
    uint64_t nodes = strtoull(argv[tree ? 8 : 4], 0, 10), root_nodes = 0, every = 1;
    if (tree) {
        rng = strtoull(argv[4], 0, 10);
        every = strtoull(argv[5], 0, 10);
        root_nodes = strtoull(argv[6], 0, 10);
        samples = atoi(argv[7]);
        before = argc == 10;
    }
    if (!nodes || !every || (tree && (!root_nodes || samples < 1 || samples > MAX_SAMPLES))) {
        fprintf(stderr, "relabel: a number is out of range\n");
        return 2;
    }
    pos_init();
    search_init();
    tt_resize(16);          /* as tools/datagen.py */
    if (!nnue_load_builtin(err, sizeof err)) {
        fprintf(stderr, "%s\n", err);
        return 1;
    }
    FILE *in = fopen(argv[2], "rb");
    if (!in || fread(magic, 8, 1, in) != 1 || memcmp(magic, DATA_MAGIC, 8) ||
        fread(head, sizeof head, 1, in) != 1 || head[0] != sizeof(Record)) {
        fprintf(stderr, "relabel: %s is not a version 1 data file\n", argv[2]);
        return 1;
    }
    FILE *out = fopen(argv[3], "wbx");
    if (!out || fwrite(magic, 8, 1, out) != 1 || fwrite(head, sizeof head, 1, out) != 1) {
        perror(argv[3]);
        return 1;
    }
    Record r;
    uint64_t read = 0, wrote = 0;
    uint32_t game = 0, group = 0;
    size_t got_bytes;
    for (int n = -1; (got_bytes = fread(&r, 1, sizeof r, in)) == sizeof r; read++) {
        if (n < 0 || r.game != game || n == MAX_GAME - 1) {
            n = -1;
            game = r.game;
            if (!tree)
                search_clear();
        }
        /* earlier positions of the game, for repetitions */
        if (!rec_unpack(&r, &pos[++n], err, sizeof err)) {
            fprintf(stderr, "relabel: record %llu: %s\n", (unsigned long long)read, err);
            return 1;
        }
        if (!r.depth || pos[n].checkers)
            continue;
        if (!tree) {
            /* a scored opening: its result says little; a capture: seldom of use to the packer */
            if (r.extra & REC_RANDOM || noisy(&pos[n], rec_move(&r)))
                continue;
            label(pos, n, nodes, &r);
            put(&r, out);
            wrote++;
            continue;
        }
        if (before && !r.countdown)
            continue;
        uint64_t one_in = r.countdown && r.countdown <= 12 ? (every + 1) / 2 : every;
        if (next_random() % one_in)
            continue;
        Limits lim = {.nodes = root_nodes, .wtime = -1, .btime = -1};
        search_clear();
        seen = 0;
        taking = 1;
        search_run(pos, n, &lim, 0);
        taking = 0;
        for (int i = 0; i < samples && (uint64_t)i < seen; i++) {
            Record s;
            search_clear();
            rec_pack(&sample[i], &s);
            s.game = group;
            s.flags |= 1 << 1;              /* a draw, which nobody reads */
            SearchResult got = label(&sample[i], 0, nodes, &s);
            if (!got.best)                  /* no legal move: the search does not need the net */
                continue;
            s.extra |= (uint8_t)(REC_RANDOM | (noisy(&sample[i], got.best) ? REC_NOISY : 0));
            put(&s, out);
            wrote++;
        }
        group++;
    }
    if (got_bytes) {
        fprintf(stderr, "relabel: a cut-off record at the end of %s\n", argv[2]);
        return 1;
    }
    if (ferror(in) || fclose(out)) {
        perror("relabel");
        return 1;
    }
    printf("relabel done: %llu records read, %llu written\n", (unsigned long long)read, (unsigned long long)wrote);
    return 0;
}
