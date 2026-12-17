/* eval.c -- hand-written evaluation, the bootstrap before Texel tuning (M5).
 *
 * All weights are first guesses, not measured: M5 tunes them on self-play.
 *
 * Terms (white's view, negated for Black at the end):
 *   material      P 100, N 300, B 320, R 480, Q 900
 *   centre        a bonus per step toward d4-e5, which is the centre of
 *                 both the 8x8 and the 6x6 board
 *   pawns         after the drop: passed pawns by steps to rank 7 (2);
 *                 a pawn frozen on its last rank by the drop is worth ~0
 *   doomed        before the drop (countdown > 0): each side has
 *                 ceil(countdown/2) moves left if it is to move, else
 *                 floor(countdown/2). Rim pieces cost 1 move to rescue if
 *                 they can step onto a free inner square now, else 2
 *                 (for the king, a free inner square not attacked);
 *                 a pawn on file a/h only escapes by a capture inward.
 *                 The king is rescued first, then the most valuable
 *                 pieces. What is left over counts as lost, weighted by
 *                 (32 - countdown) / 32, so it nears full value as the
 *                 countdown runs out.
 *   king lost     a king that cannot be rescued in time is a lost game:
 *                 +-KING_LOST_SCORE, and 0 if both kings are doomed (both
 *                 kings falling is a draw).
 *   king slack    a king on the rim that can still escape: 300 / 120 / 40
 *                 when 0 / 1 / 2 moves are left to spare.
 */
#include "eval.h"

const int PIECE_VALUE[6] = {100, 300, 320, 480, 900, 0};

static const int CENTRE_W[6] = {0, 4, 3, 1, 1, 0};   /* per step toward the centre */
static const int PASSED[6] = {0, 120, 70, 40, 20, 10};  /* by steps to the last rank */
#define FROZEN_PAWN 10
#define KING_CENTRE_6X6 3

static int centre(int sq)
{
    int f = sq & 7, r = sq >> 3;
    int df = f > 3 ? f - 4 : 3 - f, dr = r > 3 ? r - 4 : 3 - r;
    return 3 - (df > dr ? df : dr);   /* 3 on d4-e5, 0 on the rim */
}

/* Moves one rim piece needs to reach an inner square: 1, 2, or 99 when it
 * cannot (a pawn on file a/h without an inward capture). */
static int rescue_cost(const Pos *p, int c, int pt, int sq)
{
    Bitboard free_inner = INNER & ~p->occ[c];
    Bitboard t;
    switch (pt) {
    case PAWN:
        return (PAWN_ATT[c][sq] & INNER & p->occ[!c]) ? 1 : 99;
    case KNIGHT: t = KNIGHT_ATT[sq]; break;
    case BISHOP: t = bishop_att(sq, p->all); break;
    case ROOK:   t = rook_att(sq, p->all); break;
    case QUEEN:  t = rook_att(sq, p->all) | bishop_att(sq, p->all); break;
    default: {
        /* the king cannot step onto an attacked square; the board without
         * the king, so it does not shield a square behind it. A loss to the
         * random player came from counting e2 under a bishop as an escape
         * (17.12.2026). */
        Bitboard occ = p->all & ~(1ULL << sq);
        t = KING_ATT[sq] & free_inner;
        Bitboard safe = 0;
        while (t) {
            int to = pop_lsb(&t);
            if (!pos_attackers(p, to, !c, occ))
                safe |= 1ULL << to;
        }
        return safe ? 1 : 2;
    }
    }
    return (t & free_inner) ? 1 : 2;
}

/* A king on the rim that can still escape, by spare moves (slack). With
 * no slack one check or block costs the tempo that loses the game: the
 * first M3 matches lost 4 of 1,000 games to the greedy player that way,
 * all with the king left on e1 (17.12.2026). */
static const int KING_SLACK_PENALTY[3] = {300, 120, 40};

/* Material colour c will lose at the drop plus its king's risk penalty,
 * and whether its king falls. */
static int doomed(const Pos *p, int c, int *king_lost)
{
    int moves = c == p->side ? (p->countdown + 1) / 2 : p->countdown / 2;
    int risk = 0;
    *king_lost = 0;
    Bitboard k = p->pcs[c][KING] & RIM;
    if (k) {
        int cost = rescue_cost(p, c, KING, lsb(k));
        if (cost > moves) {
            *king_lost = 1;
        } else {
            if (moves - cost < 3)
                risk = KING_SLACK_PENALTY[moves - cost];
            moves -= cost;
        }
    }
    /* most valuable type first; within a type the cheapest rescues first,
     * so the count never depends on square order (the colour-symmetry gate
     * caught a version that did) */
    int lost = 0;
    for (int pt = QUEEN; pt >= PAWN; pt--) {
        int by_cost[3] = {0, 0, 0};   /* cost 1, cost 2, cannot */
        Bitboard b = p->pcs[c][pt] & RIM;
        while (b) {
            int cost = rescue_cost(p, c, pt, pop_lsb(&b));
            by_cost[cost == 1 ? 0 : cost == 2 ? 1 : 2]++;
        }
        for (int cost = 1; cost <= 2; cost++)
            for (int i = 0; i < by_cost[cost - 1]; i++) {
                if (cost <= moves)
                    moves -= cost;
                else
                    lost += PIECE_VALUE[pt];
            }
        lost += by_cost[2] * PIECE_VALUE[pt];
    }
    return lost * (32 - p->countdown) / 32 + risk;
}

static int side_score(const Pos *p, int c)
{
    int s = 0;
    for (int pt = PAWN; pt <= QUEEN; pt++)
        s += PIECE_VALUE[pt] * popcount(p->pcs[c][pt]);
    for (int pt = KNIGHT; pt <= QUEEN; pt++) {
        Bitboard b = p->pcs[c][pt];
        while (b)
            s += CENTRE_W[pt] * centre(pop_lsb(&b));
    }
    if (p->countdown == 0) {
        s += KING_CENTRE_6X6 * centre(lsb(p->pcs[c][KING] | (1ULL << 63)) & 63);
        Bitboard b = p->pcs[c][PAWN];
        Bitboard enemy = p->pcs[!c][PAWN];
        while (b) {
            int sq = pop_lsb(&b), f = sq & 7, r = sq >> 3;
            int steps = c == WHITE ? 6 - r : r - 1;     /* to rank 7 / rank 2 */
            if (steps == 0) {                           /* frozen by the drop */
                s += FROZEN_PAWN - PIECE_VALUE[PAWN];
                continue;
            }
            Bitboard files = (FILE_A_BB << f) | (f ? FILE_A_BB << (f - 1) : 0) |
                             (f < 7 ? FILE_A_BB << (f + 1) : 0);
            Bitboard ahead = c == WHITE ? ~0ULL << (8 * (r + 1)) : ~0ULL >> (8 * (8 - r));
            if (!(enemy & files & ahead) && steps < 6)
                s += PASSED[steps];
        }
    } else {
        Bitboard b = p->pcs[c][PAWN];
        while (b) {
            int r = pop_lsb(&b) >> 3;
            s += 3 * (c == WHITE ? r - 1 : 6 - r);
        }
    }
    return s;
}

int eval(const Pos *p)
{
    int s = side_score(p, WHITE) - side_score(p, BLACK);
    if (p->countdown > 0) {
        int kw, kb;
        s -= doomed(p, WHITE, &kw);
        s += doomed(p, BLACK, &kb);
        if (kw && kb)
            return 0;
        if (kw)
            s = -KING_LOST_SCORE;
        else if (kb)
            s = KING_LOST_SCORE;
    }
    return p->side == WHITE ? s : -s;
}
