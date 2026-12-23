/* eval.c -- hand-written evaluation, linear in its weights (EvalWeights).
 * Two sets of weights: EVAL_HAND and the Texel-tuned EVAL_TUNED (TunedEval).
 *
 * Terms (white's view, negated for Black at the end):
 *   psq           material and square value in one table per phase, files
 *                 mirrored. Before the drop it is tapered between its two
 *                 ends by the countdown; after the drop the third table.
 *                 A pawn that can promote in place counts as a queen
 *                 (with_queens), for the net too
 *   passed        after the drop: passed pawns by steps to rank 7 (2)
 *   lost          before the drop (countdown > 0): each side has
 *                 ceil(countdown/2) moves left if it is to move, else
 *                 floor(countdown/2). Rim pieces cost 1 move to rescue if
 *                 they can step onto a free inner square now, else 2
 *                 (for the king, a free inner square not attacked);
 *                 a pawn on file a/h only escapes by a capture inward.
 *                 The king is rescued first, then the most valuable
 *                 pieces. What is left over counts as lost, at a value per
 *                 piece tapered by the countdown.
 *   king lost     a king that cannot be rescued in time is a lost game:
 *                 +-KING_LOST_SCORE, and 0 if both kings are doomed (both
 *                 kings falling is a draw). Exact at countdown 1; earlier the
 *                 doomed side sometimes still forces that draw.
 *   slack         a king on the rim that can still escape, by the moves
 *                 left to spare (0, 1, 2)
 *   tempo         the side to move, one value per phase
 *
 * eval_core is the only copy of these rules. With a trace it also writes
 * the coefficient of every weight, which the Texel tuner (tools/texel.c)
 * needs; eval() passes none and the compiler drops that code. */
#include "eval.h"

#include <assert.h>
#include "eval_weights.h"
#include "nnue.h"

/* ordering and pruning values of the search, not eval weights */
const int PIECE_VALUE[6] = {100, 300, 320, 480, 900, 0};

const EvalWeights EVAL_HAND = EVAL_WEIGHTS_HAND;
const EvalWeights EVAL_TUNED = EVAL_WEIGHTS_TUNED;
int opt_tuned_eval = 1;   /* CONFIRMED 19.12.2026: +128.95 +/- 12.25 Elo over hand at 50k nodes */

#define TAPER START_COUNTDOWN
#define INLINE static inline __attribute__((always_inline))

/* psq index: the rank from the piece's own side, files mirrored onto a-d */
INLINE int psq_index(int c, int sq)
{
    int f = sq & 7, r = c == WHITE ? sq >> 3 : 7 - (sq >> 3);
    return r * 4 + (f > 3 ? 7 - f : f);
}

/* trace: add n / TAPER to the coefficient of one weight */
#define TRACE(field, n) \
    do { \
        if (tr) \
            tr[&(field) - (const int16_t *)w] += (n); \
    } while (0)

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

/* Colour c's material that falls at the drop, plus its king's risk penalty,
 * and whether its king falls.
 *
 * Slack: with none, one check or block costs the tempo that loses the game.
 * The first M3 matches lost 4 of 1,000 games to the greedy player that way,
 * all with the king left on e1 (17.12.2026). */
INLINE int doomed(const Pos *p, int c, const EvalWeights *w, int *king_lost, int *tr)
{
    int cd = p->countdown, sign = c == WHITE ? -1 : 1;
    int moves = c == p->side ? (cd + 1) / 2 : cd / 2;
    int risk = 0;
    *king_lost = 0;
    Bitboard k = p->pcs[c][KING] & RIM;
    if (k) {
        int cost = rescue_cost(p, c, KING, lsb(k));
        if (cost > moves) {
            *king_lost = 1;
        } else {
            if (moves - cost < 3) {
                risk = w->slack[moves - cost];
                TRACE(w->slack[moves - cost], sign * TAPER);
            }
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
        int n = by_cost[2];
        for (int cost = 1; cost <= 2; cost++)
            for (int i = 0; i < by_cost[cost - 1]; i++) {
                if (cost <= moves)
                    moves -= cost;
                else
                    n++;
            }
        lost += n * (w->lost[0][pt] * cd + w->lost[1][pt] * (TAPER - cd));
        TRACE(w->lost[0][pt], sign * n * cd);
        TRACE(w->lost[1][pt], sign * n * (TAPER - cd));
    }
    return lost / TAPER + risk;
}

/* White's view. *fixed is set when a doomed king decides the score, which
 * then depends on no weight. */
INLINE int eval_core(const Pos *p, const EvalWeights *w, int *tr, int *fixed)
{
    int cd = p->countdown, s;
    *fixed = 0;
    if (cd == 0) {
        s = 0;
        for (int c = WHITE; c <= BLACK; c++) {
            int sign = c == WHITE ? 1 : -1;
            for (int pt = PAWN; pt <= KING; pt++) {
                Bitboard b = p->pcs[c][pt];
                while (b) {
                    int i = psq_index(c, pop_lsb(&b));
                    s += sign * w->psq[2][pt][i];
                    TRACE(w->psq[2][pt][i], sign * TAPER);
                }
            }
            Bitboard b = p->pcs[c][PAWN], enemy = p->pcs[!c][PAWN];
            while (b) {
                int sq = pop_lsb(&b), f = sq & 7, r = sq >> 3;
                int steps = c == WHITE ? 6 - r : r - 1;     /* to rank 7 / rank 2 */
                if (steps == 0)                             /* with_queens leaves none */
                    continue;
                Bitboard files = (FILE_A_BB << f) | (f ? FILE_A_BB << (f - 1) : 0) |
                                 (f < 7 ? FILE_A_BB << (f + 1) : 0);
                Bitboard ahead = c == WHITE ? ~0ULL << (8 * (r + 1)) : ~0ULL >> (8 * (8 - r));
                if (!(enemy & files & ahead) && steps < 6) {
                    s += sign * w->passed[steps];
                    TRACE(w->passed[steps], sign * TAPER);
                }
            }
        }
        int t = p->side == WHITE ? 1 : -1;
        TRACE(w->tempo[2], t * TAPER);
        return s + t * w->tempo[2];
    }

    int early = 0, late = 0;
    for (int c = WHITE; c <= BLACK; c++) {
        int sign = c == WHITE ? 1 : -1;
        for (int pt = PAWN; pt <= KING; pt++) {
            Bitboard b = p->pcs[c][pt];
            while (b) {
                int i = psq_index(c, pop_lsb(&b));
                early += sign * w->psq[0][pt][i];
                late += sign * w->psq[1][pt][i];
                TRACE(w->psq[0][pt][i], sign * cd);
                TRACE(w->psq[1][pt][i], sign * (TAPER - cd));
            }
        }
    }
    int t = p->side == WHITE ? 1 : -1;
    early += t * w->tempo[0];
    late += t * w->tempo[1];
    TRACE(w->tempo[0], t * cd);
    TRACE(w->tempo[1], t * (TAPER - cd));
    s = (early * cd + late * (TAPER - cd)) / TAPER;

    int kw, kb;
    s -= doomed(p, WHITE, w, &kw, tr);
    s += doomed(p, BLACK, w, &kb, tr);
    if (kw || kb) {
        *fixed = 1;
        return kw && kb ? 0 : kw ? -KING_LOST_SCORE : KING_LOST_SCORE;
    }
    return s;
}

/* A pawn on its last rank after the drop can move like a queen on its owner's turn and
 * is one from then on, so both evals see the queen. If it can be taken first, the search
 * sees that, as with any other piece. Returns p, or *q with those queens; its key
 * is another one, because nnue_kept must not mix the two. */
static inline const Pos *with_queens(const Pos *p, Pos *q)
{
    if (__builtin_expect(!(pos_in_place(p, WHITE) | pos_in_place(p, BLACK)), 1))
        return p;
    *q = *p;
    for (int c = WHITE; c <= BLACK; c++)
        for (Bitboard b = pos_in_place(p, c); b;) {
            int sq = pop_lsb(&b);
            q->pcs[c][PAWN] ^= 1ULL << sq;
            q->pcs[c][QUEEN] ^= 1ULL << sq;
            q->board[sq] = (uint8_t)pos_worth(p->board[sq], sq);
            q->rkey ^= Z_PSQ[c * 6 + PAWN][sq] ^ Z_PSQ[c * 6 + QUEEN][sq];
        }
    return q;
}

int eval_hand(const Pos *p, int *fixed)
{
    Pos q;
    p = with_queens(p, &q);
    int s = eval_core(p, opt_tuned_eval ? &EVAL_TUNED : &EVAL_HAND, 0, fixed);
    return p->side == WHITE ? s : -s;
}

/* 1 if colour c's king cannot leave the rim before the drop: the king test of
 * doomed() alone, for the net. A rescue costs 1 or 2 moves. */
static int king_doomed(const Pos *p, int c)
{
    Bitboard k = p->pcs[c][KING] & RIM;
    int moves = (p->countdown + (c == p->side)) / 2;
    return k && moves < 2 && (!moves || rescue_cost(p, c, KING, lsb(k)) > moves);
}

int eval(const Pos *p, NNState *st, int ply)
{
    int fixed;
    Pos q;
    p = with_queens(p, &q);
    if (!nnue_loaded || p->result != RES_NONE)   /* a fallen king: no net input */
        return eval_hand(p, &fixed);
    /* A king that cannot leave the rim in time is lost by rule, so the net
     * is not asked. A rescue costs at most two moves, hence the countdown. */
    if (p->countdown && p->countdown <= 3 && (p->pcs[0][KING] | p->pcs[1][KING]) & RIM) {
        int mine = king_doomed(p, p->side), other = king_doomed(p, !p->side);
        assert((eval_hand(p, &fixed), fixed) == (mine || other));   /* the same rule as doomed() */
        if (mine || other)
            return mine && other ? 0 : mine ? -KING_LOST_SCORE : KING_LOST_SCORE;
    }
    return nnue_eval_kept(p, st, ply);
}

int eval_trace(const Pos *p, const EvalWeights *w, int *coef, int *fixed)
{
    for (int i = 0; i < N_WEIGHTS; i++)
        coef[i] = 0;
    Pos q;
    p = with_queens(p, &q);
    return eval_core(p, w, coef, fixed);
}
