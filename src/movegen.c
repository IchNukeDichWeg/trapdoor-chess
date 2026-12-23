/* movegen.c -- legal move generation with check and pin masks.
 *
 * Trap Door differences from standard chess, all in this file:
 *   - every target set is ANDed with the board mask (INNER after the drop),
 *     so nothing moves onto a dropped square;
 *   - promotion is to the last rank of the current board: rank 8 / rank 1
 *     before the drop, rank 7 / rank 2 after it, and it is mandatory. A pawn
 *     already on that rank at the drop has no target left. It can promote in
 *     place, and the new piece makes the move of that turn (add_in_place);
 *   - castling only while countdown > 0 (the drop also clears the rights).
 * Legality of the move that triggers the drop is judged here, on the 8x8
 * board before the drop; pos_make applies the drop afterwards. */
#include "movegen.h"

static inline Bitboard promo_mask(int us, int dropped)
{
    if (!dropped)
        return us == WHITE ? RANK_BB(7) : RANK_BB(0);
    return (us == WHITE ? RANK_BB(6) : RANK_BB(1)) & INNER;
}

/* writes four at a time, so up to three slots behind the end are written too;
 * a list has room for them */
static inline int add_targets(Move *ml, int n, int from, Bitboard t)
{
    if (!t)
        return n;
    Move *o = ml + n;
    int end = n + popcount(t);
    do {
        for (int i = 0; i < 4; i++) {
            o[i] = MAKE_MOVE(from, __builtin_ctzll(t | 1ULL << 63), 0);
            t &= t - 1;
        }
        o += 4;
    } while (t);
    return end;
}

/* NOISY is every capture, e.p. and every promotion, QUIET is the rest. One
 * copy of the rules, compiled three times. */
enum { ALL, NOISY, QUIET };
static inline __attribute__((always_inline)) int gen_side(const Pos *p, Move *ml, int kind,
                                                          const int us)
{
    if (p->result != RES_NONE)
        return 0;
    int n = 0, them = us ^ 1;
    const Bitboard *b = p->pcs[us];
    Bitboard own = p->occ[us], opp = p->occ[them], all = p->all;
    Bitboard bmask = pos_board_mask(p);
    Bitboard wanted = kind == NOISY ? opp : kind == QUIET ? ~all : ~own;
    Bitboard kbb = b[KING];
    int ksq = kbb ? lsb(kbb) : -1;
    Bitboard checkmask = ~0ULL, pinned = 0;

    if (ksq >= 0) {
        Bitboard t = KING_ATT[ksq] & wanted & bmask;
        Bitboard occ = all ^ kbb;   /* the king does not shield itself */
        while (t) {
            int s = pop_lsb(&t);
            if (!pos_attackers(p, s, them, occ))
                ml[n++] = MAKE_MOVE(ksq, s, 0);
        }
        if (more_than_one(p->checkers))
            return n;
        if (p->checkers)
            checkmask = BETWEEN[ksq][lsb(p->checkers)] | p->checkers;
        const Bitboard *o = p->pcs[them];
        Bitboard snipers = (ROOK_RAYS[ksq] & (o[ROOK] | o[QUEEN])) |
                           (BISHOP_RAYS[ksq] & (o[BISHOP] | o[QUEEN]));
        while (snipers) {
            Bitboard between = BETWEEN[ksq][pop_lsb(&snipers)] & all;
            if (between && !more_than_one(between))
                pinned |= between & own;
        }
    }
    Bitboard target = wanted & bmask & checkmask;

    /* knights: a pinned knight never has a move along the pin line */
    Bitboard pcs = b[KNIGHT] & ~pinned;
    while (pcs) {
        int s = pop_lsb(&pcs);
        n = add_targets(ml, n, s, KNIGHT_ATT[s] & target);
    }
    pcs = b[BISHOP] | b[QUEEN];
    while (pcs) {
        int s = pop_lsb(&pcs);
        Bitboard t = bishop_att(s, all) & target;
        if (pinned >> s & 1)
            t &= LINE[ksq][s];
        n = add_targets(ml, n, s, t);
    }
    pcs = b[ROOK] | b[QUEEN];
    while (pcs) {
        int s = pop_lsb(&pcs);
        Bitboard t = rook_att(s, all) & target;
        if (pinned >> s & 1)
            t &= LINE[ksq][s];
        n = add_targets(ml, n, s, t);
    }

    /* pawns */
    Bitboard pmask = promo_mask(us, p->countdown == 0);
    Bitboard start = us == WHITE ? RANK_BB(1) : RANK_BB(6);
    int up = us == WHITE ? 8 : -8;
    pcs = b[PAWN];
    if (kind == NOISY) {   /* only pawns that can take or promote */
        Bitboard can = us == WHITE ? pmask >> 8 | (opp & ~FILE_A_BB) >> 9 | (opp & ~(FILE_A_BB << 7)) >> 7
                                   : pmask << 8 | (opp & ~FILE_A_BB) << 7 | (opp & ~(FILE_A_BB << 7)) << 9;
        if (p->ep >= 0)
            can |= PAWN_ATT[them][p->ep];
        pcs &= can;
    }
    while (pcs) {
        int s = pop_lsb(&pcs);
        Bitboard t = PAWN_ATT[us][s] & opp & bmask;
        int one = s + up;
        if (one >= 0 && one < 64 && (bmask >> one & 1) && !(all >> one & 1)) {
            t |= 1ULL << one;
            int two = one + up;
            if ((start >> s & 1) && (bmask >> two & 1) && !(all >> two & 1))
                t |= 1ULL << two;
        }
        if (kind == NOISY)
            t &= opp | pmask;
        else if (kind == QUIET)
            t &= ~(opp | pmask);
        t &= checkmask;
        if (pinned >> s & 1)
            t &= LINE[ksq][s];
        while (t) {
            int to = pop_lsb(&t);
            if (pmask >> to & 1) {
                ml[n++] = MAKE_MOVE(s, to, QUEEN);
                ml[n++] = MAKE_MOVE(s, to, ROOK);
                ml[n++] = MAKE_MOVE(s, to, BISHOP);
                ml[n++] = MAKE_MOVE(s, to, KNIGHT);
            } else {
                ml[n++] = MAKE_MOVE(s, to, 0);
            }
        }
        /* e.p.: p->ep is set only when a legal capture exists, but there may
         * be two capturers and only one of them legal, so test each one */
        if (kind != QUIET && p->ep >= 0 && (PAWN_ATT[us][s] >> p->ep & 1)) {
            int capsq = p->ep - up;
            int ok = 1;
            if (ksq >= 0) {
                Bitboard occ = (all ^ (1ULL << s) ^ (1ULL << capsq)) | (1ULL << p->ep);
                ok = !(pos_attackers(p, ksq, them, occ) & ~(1ULL << capsq));
            }
            if (ok)
                ml[n++] = MAKE_MOVE(s, p->ep, 0);
        }
    }

    /* castling: before the drop only, king on its home square, not in check */
    if (kind != NOISY && p->castling && p->countdown && !p->checkers) {
        int home = us == WHITE ? 4 : 60;
        int ks = us == WHITE ? CASTLE_WK : CASTLE_BK;
        int qs = us == WHITE ? CASTLE_WQ : CASTLE_BQ;
        if (kbb == 1ULL << home) {
            if ((p->castling & ks) && (b[ROOK] >> (home + 3) & 1) &&
                !(all & (3ULL << (home + 1))) &&
                !pos_attackers(p, home + 1, them, all) &&
                !pos_attackers(p, home + 2, them, all))
                ml[n++] = MAKE_MOVE(home, home + 2, 0);
            if ((p->castling & qs) && (b[ROOK] >> (home - 4) & 1) &&
                !(all & (7ULL << (home - 3))) &&
                !pos_attackers(p, home - 1, them, all) &&
                !pos_attackers(p, home - 2, them, all))
                ml[n++] = MAKE_MOVE(home, home - 2, 0);
        }
    }
    return n;
}

static inline __attribute__((always_inline)) int gen(const Pos *p, Move *ml, int kind)
{
    return p->side == WHITE ? gen_side(p, ml, kind, WHITE) : gen_side(p, ml, kind, BLACK);
}

/* The moves of the piece pt that the pawn on s has just become. The enemy king is a
 * target like any other piece. */
static int moves_from(const Pos *p, Move *ml, int s, int pt, int kind)
{
    int us = p->side, them = us ^ 1, n = 0;
    Bitboard t = pt == KNIGHT ? KNIGHT_ATT[s] : 0, kbb = p->pcs[us][KING];
    if (pt == BISHOP || pt == QUEEN)
        t |= bishop_att(s, p->all);
    if (pt == ROOK || pt == QUEEN)
        t |= rook_att(s, p->all);
    t &= INNER & (kind == NOISY ? p->occ[them] : kind == QUIET ? ~p->all : ~p->occ[us]);
    while (t) {
        int to = pop_lsb(&t);
        Bitboard tb = 1ULL << to, occ = (p->all ^ 1ULL << s) | tb;
        if (!kbb || !(pos_attackers(p, lsb(kbb), them, occ) & ~tb))
            ml[n++] = MAKE_MOVE(s, to, 0);
    }
    return n;
}

/* Adds to the n moves in ml those that start with a promotion in place. The new piece
 * has to make the move of the turn itself. full: all four pieces, else those of
 * gen_search. */
static __attribute__((noinline)) int add_in_place(const Pos *p, Move *ml, int n, int kind,
                                                  int full)
{
    static const int PIECES[] = {QUEEN, KNIGHT, ROOK, BISHOP};
    for (Bitboard b = pos_in_place(p, p->side); b;) {
        int s = pop_lsb(&b);
        for (int i = 0; i < (full ? 4 : 2); i++) {
            int end = n + moves_from(p, ml + n, s, PIECES[i], kind);
            while (n < end)
                ml[n++] |= MAKE_IN_PLACE(s, PIECES[i]);
        }
    }
    return n;
}

int gen_legal(const Pos *p, Move *ml)
{
    int n = gen(p, ml, ALL);
    if (pos_in_place(p, p->side) && p->result == RES_NONE)
        n = add_in_place(p, ml, n, ALL, 1);
    return n;
}

int gen_noisy(const Pos *p, Move *ml)
{
    int n = gen(p, ml, NOISY);
    if (__builtin_expect(pos_in_place(p, p->side) && p->result == RES_NONE, 0))
        n = add_in_place(p, ml, n, NOISY, 0);
    return n;
}

int gen_quiet(const Pos *p, Move *ml)
{
    int n = gen(p, ml, QUIET);
    if (__builtin_expect(pos_in_place(p, p->side) && p->result == RES_NONE, 0))
        n = add_in_place(p, ml, n, QUIET, 0);
    return n;
}

int gen_search(const Pos *p, Move *ml)
{
    if (__builtin_expect(!pos_in_place(p, p->side), 1))
        return gen(p, ml, ALL);
    int n = gen_noisy(p, ml);
    return n + gen_quiet(p, ml + n);
}

static __attribute__((noinline)) int has_legal_list(const Pos *p)
{
    int us = p->side;
    Move ml[BASE_MOVES];
    if (gen(p, ml, ALL))
        return 1;
    /* only a pawn that promotes in place can still move. The queen has the moves of
     * the rook and the bishop. */
    for (Bitboard b = pos_in_place(p, us); b;) {
        int s = pop_lsb(&b);
        if (moves_from(p, ml, s, QUEEN, ALL) || moves_from(p, ml, s, KNIGHT, ALL))
            return 1;
    }
    return 0;
}

int has_legal(const Pos *p)
{
    if (p->result != RES_NONE)
        return 0;
    int us = p->side, them = us ^ 1;
    Bitboard kbb = p->pcs[us][KING];
    if (!p->checkers && kbb) {
        /* a pawn that shares no line with the king cannot be pinned, and
         * it can nearly always be found and pushed */
        int ksq = lsb(kbb);
        Bitboard free = ~(ROOK_RAYS[ksq] | BISHOP_RAYS[ksq]);
        Bitboard pawns = p->pcs[us][PAWN] & free;
        Bitboard to = us == WHITE ? pawns << 8 : pawns >> 8;
        if (to & ~p->all & pos_board_mask(p))
            return 1;
        /* any step of the king onto a square no enemy attacks */
        Bitboard t = KING_ATT[ksq] & ~p->occ[us] & pos_board_mask(p);
        while (t)
            if (!pos_attackers(p, pop_lsb(&t), them, p->all ^ kbb))
                return 1;
    }
    return has_legal_list(p);
}
