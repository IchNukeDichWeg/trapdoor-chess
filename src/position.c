/* position.c -- FEN, copy-make, the drop, keys and the debug consistency check.
 * The rules follow oracle/trapdoor.py; every behaviour here is checked
 * against it by tests/ (perft, divide parity, fuzzing). */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "position.h"
#include "movegen.h"

uint64_t Z_PSQ[12][64], Z_SIDE;
static uint64_t Z_CASTLE[16], Z_EP[64];
uint64_t Z_COUNT[START_COUNTDOWN + 1];

/* rights cleared when a move starts or ends on the square */
static uint8_t CASTLE_CLEAR[64];

static uint64_t splitmix64(uint64_t *x)
{
    uint64_t z = (*x += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

void pos_init(void)
{
    bb_init();
    uint64_t seed = 0x54524150444F4F52ULL;   /* fixed: keys are reproducible */
    for (int pc = 0; pc < 12; pc++)
        for (int sq = 0; sq < 64; sq++)
            Z_PSQ[pc][sq] = splitmix64(&seed);
    Z_SIDE = splitmix64(&seed);
    for (int i = 0; i < 16; i++)
        Z_CASTLE[i] = splitmix64(&seed);
    for (int i = 0; i < 64; i++)
        Z_EP[i] = splitmix64(&seed);
    for (int i = 0; i <= START_COUNTDOWN; i++)
        Z_COUNT[i] = splitmix64(&seed);
    memset(CASTLE_CLEAR, 0, sizeof CASTLE_CLEAR);
    CASTLE_CLEAR[4] = CASTLE_WK | CASTLE_WQ;
    CASTLE_CLEAR[7] = CASTLE_WK;
    CASTLE_CLEAR[0] = CASTLE_WQ;
    CASTLE_CLEAR[60] = CASTLE_BK | CASTLE_BQ;
    CASTLE_CLEAR[63] = CASTLE_BK;
    CASTLE_CLEAR[56] = CASTLE_BQ;
}

/* ---- piece helpers ------------------------------------------------------ */
static inline void put_piece(Pos *p, int pc, int sq)
{
    Bitboard b = 1ULL << sq;
    p->pcs[pc / 6][pc % 6] |= b;
    p->occ[pc / 6] |= b;
    p->all |= b;
    p->board[sq] = (uint8_t)pc;
}

static inline void remove_piece(Pos *p, int sq)
{
    int pc = p->board[sq];
    Bitboard b = 1ULL << sq;
    p->pcs[pc / 6][pc % 6] ^= b;
    p->occ[pc / 6] ^= b;
    p->all ^= b;
    p->board[sq] = EMPTY;
}

Bitboard pos_attackers(const Pos *p, int sq, int by, Bitboard occ)
{
    const Bitboard *b = p->pcs[by];
    return (KNIGHT_ATT[sq] & b[KNIGHT]) | (KING_ATT[sq] & b[KING]) |
           (PAWN_ATT[by ^ 1][sq] & b[PAWN]) |
           (bishop_att(sq, occ) & (b[BISHOP] | b[QUEEN])) |
           (rook_att(sq, occ) & (b[ROOK] | b[QUEEN]));
}

static Bitboard compute_checkers(const Pos *p)
{
    Bitboard k = p->pcs[p->side][KING];
    if (!k)
        return 0;
    return pos_attackers(p, lsb(k), p->side ^ 1, p->all);
}

/* Is there a legal e.p. capture onto e for the side to move? The pawn that
 * just double-stepped stands one rank beyond e, seen from the side to move. */
static int ep_capture_legal(const Pos *p, int e)
{
    if (p->result != RES_NONE || e < 0)
        return 0;
    if (!((pos_board_mask(p) >> e) & 1))
        return 0;   /* a rim e.p. square after the drop: that pawn fell */
    int us = p->side, them = us ^ 1;
    int capsq = us == WHITE ? e - 8 : e + 8;
    if (capsq < 0 || capsq > 63 || p->board[capsq] != them * 6 + PAWN ||
        p->board[e] != EMPTY)
        return 0;
    Bitboard cand = PAWN_ATT[them][e] & p->pcs[us][PAWN];
    Bitboard kbb = p->pcs[us][KING];
    while (cand) {
        int s = pop_lsb(&cand);
        if (!kbb)
            return 1;   /* kingless side (test FENs): nothing to expose */
        Bitboard occ = (p->all ^ (1ULL << s) ^ (1ULL << capsq)) | (1ULL << e);
        Pos q = *p;     /* attackers without the captured pawn */
        q.pcs[them][PAWN] ^= 1ULL << capsq;
        if (!pos_attackers(&q, lsb(kbb), them, occ))
            return 1;
    }
    return 0;
}

uint64_t pos_rkey_scratch(const Pos *p)
{
    uint64_t k = 0;
    for (int sq = 0; sq < 64; sq++)
        if (p->board[sq] != EMPTY)
            k ^= Z_PSQ[p->board[sq]][sq];
    if (p->side == BLACK)
        k ^= Z_SIDE;
    k ^= Z_CASTLE[p->castling];
    if (p->ep >= 0)
        k ^= Z_EP[p->ep];
    return k;
}

/* The floor drops: every rim piece goes, castling ends, a fallen king
 * decides the game. Right after Black's 12th move. Returns what that changes in
 * the repetition key. */
static uint64_t apply_drop(Pos *p)
{
    uint64_t k = Z_CASTLE[p->castling] ^ Z_CASTLE[0];
    Bitboard rim = p->all & RIM;
    while (rim) {
        int sq = pop_lsb(&rim);
        k ^= Z_PSQ[p->board[sq]][sq];
        p->board[sq] = EMPTY;
    }
    for (int c = 0; c < 2; c++) {
        for (int pt = 0; pt < 6; pt++)
            p->pcs[c][pt] &= INNER;
        p->occ[c] &= INNER;
    }
    p->all &= INNER;
    p->castling = 0;
    int w = p->pcs[WHITE][KING] != 0, b = p->pcs[BLACK][KING] != 0;
    if (!w || !b) {
        p->result = (!w && !b) ? RES_DRAW : (w ? RES_WHITE : RES_BLACK);
        p->termination = (!w && !b) ? TERM_KINGS_EXPLODED : TERM_KING_EXPLODED;
    }
    /* 50-move clock left unchanged: chess.com behaviour unverified */
    return k;
}

void pos_promote_in_place(const Pos *p, Move m, Pos *n)
{
    int us = p->side, sq = IN_PLACE_SQ(m), pt = IN_PLACE_PT(m);
    assert(pos_in_place(p, us) >> sq & 1);
    *n = *p;
    n->pcs[us][PAWN] ^= 1ULL << sq;
    n->pcs[us][pt] ^= 1ULL << sq;
    n->board[sq] = (uint8_t)(us * 6 + pt);
    n->rkey ^= Z_PSQ[us * 6 + PAWN][sq] ^ Z_PSQ[us * 6 + pt][sq];
    n->halfmove = 0;
}

void pos_make(const Pos *p, Move m, Pos *n)
{
    if (IN_PLACE(m)) {
        Pos q;
        pos_promote_in_place(p, m, &q);
        pos_make(&q, m & 0xFFFF, n);
        return;
    }
    int from = MOVE_FROM(m), to = MOVE_TO(m), promo = MOVE_PROMO(m);
    int us = p->side, them = us ^ 1;
    int pc = p->board[from], pt = pc - us * 6, taken = p->board[to];
    assert(pc / 6 == us && (taken == EMPTY || taken / 6 == them));
    uint64_t k = p->rkey;
    Bitboard fb = 1ULL << from, tb = 1ULL << to;

    *n = *p;
    if (p->ep >= 0)
        k ^= Z_EP[p->ep];
    k ^= Z_CASTLE[p->castling];
    n->halfmove = p->halfmove + 1;

    /* the colours are known here, so nothing is divided by 6 */
    if (taken != EMPTY) {
        k ^= Z_PSQ[taken][to];
        n->pcs[them][taken - them * 6] ^= tb;
        n->occ[them] ^= tb;
        n->halfmove = 0;
        if (taken == them * 6 + KING) {   /* by a piece that promoted in place */
            n->result = us == WHITE ? RES_WHITE : RES_BLACK;
            n->termination = TERM_KING_CAPTURED;
        }
    }
    int npt = promo ? promo : pt, npc = us * 6 + npt;
    n->pcs[us][pt] ^= fb;
    n->pcs[us][npt] ^= tb;
    n->occ[us] ^= fb | tb;
    n->all = n->occ[0] | n->occ[1];
    n->board[from] = EMPTY;
    n->board[to] = (uint8_t)npc;
    k ^= Z_PSQ[pc][from] ^ Z_PSQ[npc][to];
    if (pt == PAWN) {
        n->halfmove = 0;
        if (to == p->ep) {
            int capsq = us == WHITE ? to - 8 : to + 8;
            k ^= Z_PSQ[them * 6 + PAWN][capsq];
            remove_piece(n, capsq);
        }
    }
    if (pt == KING && (to - from == 2 || from - to == 2)) {
        int rf = to > from ? from + 3 : from - 4;
        int rt = to > from ? from + 1 : from - 1;
        remove_piece(n, rf);
        put_piece(n, us * 6 + ROOK, rt);
        k ^= Z_PSQ[us * 6 + ROOK][rf] ^ Z_PSQ[us * 6 + ROOK][rt];
    }
    n->castling &= (uint8_t)~(CASTLE_CLEAR[from] | CASTLE_CLEAR[to]);
    k ^= Z_CASTLE[n->castling];
    n->side = (int8_t)them;
    k ^= Z_SIDE;
    if (us == BLACK)
        n->fullmove++;

    if (n->countdown) {
        n->countdown--;
        if (!n->countdown)
            k ^= apply_drop(n);
    }

    /* e.p. square only when the capture is legal, judged after any drop */
    n->ep = -1;
    if (pt == PAWN && (to - from == 16 || from - to == 16) &&
        ep_capture_legal(n, (from + to) / 2))
        n->ep = (int8_t)((from + to) / 2);

    n->rkey = k ^ (n->ep >= 0 ? Z_EP[n->ep] : 0);
    n->checkers = compute_checkers(n);
    assert(pos_verify(n));
}

/* ---- FEN ---------------------------------------------------------------- */
/* A FEN number field: digits only, within [lo, hi]. */
static int parse_num(const char *s, long lo, long hi, long *out)
{
    char *end;
    if (!*s || *s < '0' || *s > '9')
        return 0;
    long v = strtol(s, &end, 10);
    if (*end || v < lo || v > hi)
        return 0;
    *out = v;
    return 1;
}

#define FEN_FAIL(msg) do { snprintf(err, errlen, "%s", msg); return 0; } while (0)

/* Reads a FEN and rejects what no game can reach: the engine's invariants
 * (one king per side, a bounded move list, the side not to move out of
 * check, a countdown of 0..24) hold for every position it accepts. The
 * referee is the oracle, which is more lenient; the engine never has to
 * agree with it on positions it refuses. */
int pos_set_fen(Pos *p, const char *fen, char *err, int errlen)
{
    char buf[512];
    char *f[6] = {0};
    int nf = 0;
    if (strlen(fen) >= sizeof buf)
        FEN_FAIL("FEN too long");
    snprintf(buf, sizeof buf, "%s", fen);
    for (char *t = strtok(buf, " \t\r\n"); t && nf < 6; t = strtok(NULL, " \t\r\n"))
        f[nf++] = t;   /* chess.com's rule suffix after field 6 is ignored */
    if (nf < 2)
        FEN_FAIL("FEN needs at least placement and side");
    memset(p, 0, sizeof *p);
    memset(p->board, EMPTY, sizeof p->board);

    int r = 7, c = 0;
    for (const unsigned char *s = (const unsigned char *)f[0]; *s; s++) {
        if (*s == '/') {
            if (c != 8 || r == 0)
                FEN_FAIL("FEN needs 8 ranks of 8 squares");
            r--;
            c = 0;
        } else if (*s >= '1' && *s <= '8') {
            c += *s - '0';
            if (c > 8)
                FEN_FAIL("FEN rank longer than 8 squares");
        } else {
            static const char pcs[] = "pnbrqk";
            int lower = *s >= 'a' && *s <= 'z';
            int ch = lower ? *s : (*s >= 'A' && *s <= 'Z') ? *s + 32 : 0;
            const char *q = ch ? strchr(pcs, ch) : NULL;
            if (!q || c > 7)
                FEN_FAIL("bad FEN placement");
            put_piece(p, (lower ? BLACK : WHITE) * 6 + (int)(q - pcs), r * 8 + c);
            c++;
        }
    }
    if (r != 0 || c != 8)
        FEN_FAIL("FEN needs 8 ranks of 8 squares");

    if (strcmp(f[1], "w") && strcmp(f[1], "b"))
        FEN_FAIL("FEN side must be w or b");
    p->side = f[1][0] == 'b' ? BLACK : WHITE;

    p->castling = 0;
    if (nf > 2 && strcmp(f[2], "-"))
        for (const char *s = f[2]; *s; s++) {
            int bit = *s == 'K' ? CASTLE_WK : *s == 'Q' ? CASTLE_WQ
                    : *s == 'k' ? CASTLE_BK : *s == 'q' ? CASTLE_BQ : 0;
            if (!bit)
                FEN_FAIL("bad FEN castling field");
            p->castling |= (uint8_t)bit;
        }

    /* rights without the king and rook at home can never be used; dropping
     * them keeps the repetition key the same for the same board */
    static const struct { int bit, king, rook; } HOME[4] = {
        {CASTLE_WK, 4, 7}, {CASTLE_WQ, 4, 0}, {CASTLE_BK, 60, 63}, {CASTLE_BQ, 60, 56}};
    for (int i = 0; i < 4; i++) {
        int col = HOME[i].king == 4 ? WHITE : BLACK;
        if (p->board[HOME[i].king] != col * 6 + KING ||
            p->board[HOME[i].rook] != col * 6 + ROOK)
            p->castling &= (uint8_t)~HOME[i].bit;
    }

    long hm = 0, fm = 1;
    if (nf > 4 && !parse_num(f[4], 0, 9999, &hm))
        FEN_FAIL("FEN halfmove clock must be 0..9999");
    if (nf > 5 && !parse_num(f[5], 1, 9999, &fm))
        FEN_FAIL("FEN fullmove number must be 1..9999");
    p->halfmove = (uint16_t)hm;
    p->fullmove = (uint16_t)fm;

    int ep = -1;
    if (nf > 3 && strcmp(f[3], "-")) {
        if (strlen(f[3]) != 2 || f[3][0] < 'a' || f[3][0] > 'h' ||
            f[3][1] < '1' || f[3][1] > '8')
            FEN_FAIL("bad FEN e.p. field");
        ep = (f[3][0] - 'a') + 8 * (f[3][1] - '1');
        /* White to move: e.p. on rank 6, the black pawn one rank below it
         * and both squares it crossed empty (mirrored for Black). */
        int up = p->side == WHITE ? 8 : -8;
        int them = p->side ^ 1;
        if (fm > DROP_MOVE && (RIM >> ep & 1) && (ep >> 3) == (p->side == WHITE ? 5 : 2))
            ep = -1;    /* 12...a7-a5: the pawn fell with the floor */
        else if ((ep >> 3) != (p->side == WHITE ? 5 : 2) ||
            p->board[ep] != EMPTY || p->board[ep + up] != EMPTY ||
            p->board[ep - up] != them * 6 + PAWN)
            FEN_FAIL("FEN e.p. square does not follow a double step");
    }

    /* material: one king per side before the drop (at most one after it,
     * where a missing king is a decided game), pawns off the back ranks,
     * and no more pieces than promotions can make. This also bounds the
     * move list under MAX_MOVES (the known maximum is 218), and the captures
     * under 128: at most 16 pieces with 8 each. */
    for (int col = 0; col < 2; col++) {
        const Bitboard *b = p->pcs[col];
        int kings = popcount(b[KING]);
        if (kings > 1 || (kings == 0 && fm <= DROP_MOVE))
            FEN_FAIL("FEN needs exactly one king per side");
        int extra = popcount(b[PAWN]);
        extra += popcount(b[QUEEN]) > 1 ? popcount(b[QUEEN]) - 1 : 0;
        extra += popcount(b[ROOK]) > 2 ? popcount(b[ROOK]) - 2 : 0;
        extra += popcount(b[BISHOP]) > 2 ? popcount(b[BISHOP]) - 2 : 0;
        extra += popcount(b[KNIGHT]) > 2 ? popcount(b[KNIGHT]) - 2 : 0;
        if (extra > 8)
            FEN_FAIL("FEN has more pieces than promotions can make");
        if (b[PAWN] & (RANK_BB(0) | RANK_BB(7)))
            FEN_FAIL("FEN has a pawn on rank 1 or 8");
    }

    if (fm > DROP_MOVE) {
        if (p->all & RIM)
            FEN_FAIL("fullmove > 12 means the floor has dropped, "
                     "but there are pieces on the rim");
        p->countdown = 0;
        apply_drop(p);   /* clears castling, scores missing kings */
    } else {
        p->countdown = (uint8_t)((DROP_MOVE - fm) * 2 + (p->side == WHITE ? 2 : 1));
    }

    Bitboard ok = p->pcs[p->side ^ 1][KING];
    if (ok && pos_attackers(p, lsb(ok), p->side, p->all))
        FEN_FAIL("FEN side not to move is in check");

    p->ep = -1;
    if (ep_capture_legal(p, ep))
        p->ep = (int8_t)ep;
    p->rkey = pos_rkey_scratch(p);
    p->checkers = compute_checkers(p);
    return 1;
}

void pos_fen(const Pos *p, char *out)
{
    char *o = out;
    for (int r = 7; r >= 0; r--) {
        int empty = 0;
        for (int c = 0; c < 8; c++) {
            int pc = p->board[r * 8 + c];
            if (pc == EMPTY) {
                empty++;
                continue;
            }
            if (empty)
                *o++ = (char)('0' + empty);
            empty = 0;
            char ch = "pnbrqk"[pc % 6];
            *o++ = pc / 6 == WHITE ? (char)(ch - 32) : ch;
        }
        if (empty)
            *o++ = (char)('0' + empty);
        if (r)
            *o++ = '/';
    }
    *o++ = ' ';
    *o++ = p->side == WHITE ? 'w' : 'b';
    *o++ = ' ';
    if (!p->castling)
        *o++ = '-';
    if (p->castling & CASTLE_WK) *o++ = 'K';
    if (p->castling & CASTLE_WQ) *o++ = 'Q';
    if (p->castling & CASTLE_BK) *o++ = 'k';
    if (p->castling & CASTLE_BQ) *o++ = 'q';
    *o++ = ' ';
    if (p->ep >= 0) {
        *o++ = (char)('a' + (p->ep & 7));
        *o++ = (char)('1' + (p->ep >> 3));
    } else {
        *o++ = '-';
    }
    snprintf(o, 16, " %d %d", p->halfmove, p->fullmove);
}

/* ---- null move ---------------------------------------------------------- */
void pos_make_null(const Pos *p, Pos *n)
{
    assert(p->countdown != 1 && !p->checkers && p->result == RES_NONE);
    *n = *p;
    n->side = (int8_t)!p->side;
    n->rkey ^= Z_SIDE;
    if (n->ep >= 0) {
        n->rkey ^= Z_EP[n->ep];
        n->ep = -1;
    }
    if (n->countdown)
        n->countdown--;
    n->halfmove = 0;
    if (p->side == BLACK)
        n->fullmove++;
    n->checkers = 0;   /* the side not to move is never in check */
    assert(pos_verify(n));
}

/* ---- debug consistency check (the incremental-vs-scratch gate) ---------- */
void pos_flip(const Pos *p, Pos *f)
{
    memset(f, 0, sizeof *f);
    for (int sq = 0; sq < 64; sq++)
        f->board[sq] = EMPTY;
    for (int sq = 0; sq < 64; sq++)
        if (p->board[sq] != EMPTY)
            put_piece(f, (1 - p->board[sq] / 6) * 6 + p->board[sq] % 6, sq ^ 56);
    f->side = (int8_t)!p->side;
    f->ep = (int8_t)(p->ep >= 0 ? p->ep ^ 56 : -1);
    f->castling = (uint8_t)(((p->castling & 3) << 2) | ((p->castling >> 2) & 3));
    f->countdown = p->countdown;
    f->result = p->result == RES_WHITE ? RES_BLACK : p->result == RES_BLACK ? RES_WHITE : p->result;
    f->termination = p->termination;
    f->halfmove = p->halfmove;
    f->fullmove = p->fullmove;
    f->rkey = pos_rkey_scratch(f);
    f->checkers = compute_checkers(f);
}

int pos_verify(const Pos *p)
{
    Bitboard occ[2] = {0, 0};
    for (int c = 0; c < 2; c++)
        for (int pt = 0; pt < 6; pt++) {
            Bitboard b = p->pcs[c][pt];
            if (b & occ[c])
                return 0;
            occ[c] |= b;
            while (b)
                if (p->board[pop_lsb(&b)] != c * 6 + pt)
                    return 0;
        }
    if (occ[0] != p->occ[0] || occ[1] != p->occ[1] || (occ[0] & occ[1]) ||
        p->all != (occ[0] | occ[1]))
        return 0;
    for (int sq = 0; sq < 64; sq++)
        if ((p->board[sq] == EMPTY) != !((p->all >> sq) & 1))
            return 0;
    if (p->countdown > START_COUNTDOWN)
        return 0;
    if (!p->countdown && ((p->all & RIM) || p->castling))
        return 0;
    if (p->ep >= 0 && !ep_capture_legal(p, p->ep))
        return 0;
    if (p->rkey != pos_rkey_scratch(p))
        return 0;
    if (p->checkers != compute_checkers(p))
        return 0;
    if (!p->countdown) {
        int w = p->pcs[WHITE][KING] != 0, b = p->pcs[BLACK][KING] != 0;
        int want = (w && b) ? RES_NONE : (!w && !b) ? RES_DRAW : w ? RES_WHITE : RES_BLACK;
        if (p->result != want)
            return 0;
    } else if (p->result != RES_NONE) {
        return 0;
    }
    return 1;
}

int pos_status(const Pos *p, int *term)
{
    if (p->result != RES_NONE) {
        *term = p->termination;
        return p->result;
    }
    if (has_legal(p)) {
        *term = TERM_NONE;
        return RES_NONE;
    }
    if (p->checkers) {
        *term = TERM_CHECKMATE;
        return p->side == WHITE ? RES_BLACK : RES_WHITE;
    }
    *term = TERM_STALEMATE;
    return RES_DRAW;
}

void move_uci(Move m, char *out)
{
    if (IN_PLACE(m)) {
        int s = IN_PLACE_SQ(m);
        out[0] = out[2] = (char)('a' + (s & 7));
        out[1] = out[3] = (char)('1' + (s >> 3));
        out[4] = "pnbrqk"[IN_PLACE_PT(m)];
        out += 5;
    }
    int f = MOVE_FROM(m), t = MOVE_TO(m), pr = MOVE_PROMO(m);
    out[0] = (char)('a' + (f & 7));
    out[1] = (char)('1' + (f >> 3));
    out[2] = (char)('a' + (t & 7));
    out[3] = (char)('1' + (t >> 3));
    out[4] = pr ? "pnbrqk"[pr] : 0;
    out[5] = 0;
}

const char *result_str(int res)
{
    return res == RES_WHITE ? "1-0" : res == RES_BLACK ? "0-1"
         : res == RES_DRAW ? "1/2-1/2" : "*";
}

const char *termination_str(int term)
{
    static const char *names[] = {"-", "King exploded", "Kings exploded",
                                  "Checkmate", "Stalemate",
                                  "Threefold repetition", "50-move rule",
                                  "King captured"};
    return names[term];
}

/* The oracle's Game.status order: the drop and mate/stalemate first, then
 * threefold repetition, then the 50-move rule. */
int pos_game_status(const Pos *hist, int n, int *term)
{
    const Pos *p = &hist[n];
    int res = pos_status(p, term);
    if (res != RES_NONE)
        return res;
    int reps = 0;
    for (int i = 0; i <= n; i++)
        reps += hist[i].rkey == p->rkey;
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
