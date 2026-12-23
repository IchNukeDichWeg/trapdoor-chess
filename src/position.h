/* position.h -- one Trap Door position, copy-make.
 *
 * State beyond standard chess:
 *   countdown  plies until the floor drops: 24 at the start, 1 before
 *              Black's 12th move, 0 after the drop. Set from the FEN
 *              fullmove number; the authority from then on.
 *   result     set by the drop when a king falls ("King exploded" /
 *              "Kings exploded"), or after it when a pawn promoted in place
 *              and the new piece took the king ("King captured"); such a
 *              position has no legal moves.
 *
 * Two keys. rkey is the repetition key: pieces, side, castling and the e.p.
 * square only when an e.p. capture is legal (ep is kept canonical, so it is
 * -1 otherwise). chess.com ignores the countdown for repetition, so rkey
 * leaves it out. The TT key adds Z_COUNT[countdown]: a rook on a4 is safe at
 * countdown 9 and lost at countdown 1.
 *
 * Unmake is free: pos_make writes the child into a separate Pos and the
 * caller keeps the parent. */
#pragma once
#include <stdint.h>
#include "bitboard.h"

/* One turn: from | to << 6 | promo << 12, promo = KNIGHT..QUEEN. After the drop
 * a pawn on its own last rank (rank 7 for White, rank 2 for Black) may promote in
 * place before the move of the same turn. The 7 bits from bit 16 on say so: file |
 * piece << 3 | black << 6, else 0. from and to are always the move after it, and
 * from is the pawn's square when the new piece is what moves. */
typedef uint32_t Move;
#define MOVE_FROM(m) ((m) & 63)
#define MOVE_TO(m) (((m) >> 6) & 63)
#define MOVE_PROMO(m) (((m) >> 12) & 15)
#define MAKE_MOVE(f, t, p) ((Move)((f) | ((t) << 6) | ((p) << 12)))
#define IN_PLACE(m) ((m) >> 16)
#define IN_PLACE_SQ(m) (((m) >> 16 & 7) | ((m) >> 22 ? 8 : 48))
#define IN_PLACE_PT(m) ((m) >> 19 & 7)
#define MAKE_IN_PLACE(sq, pt) ((Move)(((sq) & 7) | (pt) << 3 | ((sq) < 32) << 6) << 16)

/* A legal chess position has at most 218 moves. With a pawn on the last rank each
 * of them exists again for every pawn and piece, up to 6 x 4 more times on the
 * 36 squares; two such pawns are already rare. */
#define BASE_MOVES 256
#define MAX_MOVES 4096
#define MOVE_TEXT 12      /* b2b2qc3c2q and the 0 byte, rounded up */
#define EMPTY 12          /* board[] code for an empty square; else c * 6 + pt */
#define DROP_MOVE 12      /* the floor drops after Black's move with this number */
#define START_COUNTDOWN 24

enum { RES_NONE, RES_WHITE, RES_BLACK, RES_DRAW };   /* RES_WHITE = 1-0 */
enum {
    TERM_NONE, TERM_KING_EXPLODED, TERM_KINGS_EXPLODED, TERM_CHECKMATE,
    TERM_STALEMATE, TERM_THREEFOLD, TERM_FIFTY, TERM_KING_CAPTURED
};

enum { CASTLE_WK = 1, CASTLE_WQ = 2, CASTLE_BK = 4, CASTLE_BQ = 8 };

typedef struct {
    Bitboard pcs[2][6];
    Bitboard occ[2];
    Bitboard all;
    Bitboard checkers;      /* enemy pieces giving check to the side to move */
    uint64_t rkey;          /* repetition key, no countdown */
    uint8_t board[64];
    int8_t side;
    int8_t ep;              /* -1, or a square with a legal e.p. capture */
    uint8_t castling;
    uint8_t countdown;
    uint8_t result;         /* RES_*, set only when a king is gone */
    uint8_t termination;    /* TERM_KING(S)_EXPLODED or _CAPTURED with result */
    uint16_t halfmove;
    uint16_t fullmove;
} Pos;

extern uint64_t Z_COUNT[START_COUNTDOWN + 1];

#define START_FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

void pos_init(void);                               /* tables + Zobrist */
int pos_set_fen(Pos *p, const char *fen, char *err, int errlen);
void pos_fen(const Pos *p, char *out);             /* out >= 100 bytes */
void pos_make(const Pos *p, Move m, Pos *child);
/* p after the promotion in place of m, the same side still to move */
void pos_promote_in_place(const Pos *p, Move m, Pos *n);
uint64_t pos_rkey_scratch(const Pos *p);
int pos_verify(const Pos *p);                      /* 1 = consistent */
/* colours swapped and the board mirrored top to bottom, same countdown.
 * Builds positions no FEN can give (Black to move at an even countdown),
 * for the colour-symmetry gate (4.4). */
void pos_flip(const Pos *p, Pos *f);
/* the null move: the other side to move, no e.p., one ply off the
 * countdown. Never at countdown 1 (a null move cannot drop the floor). The
 * halfmove clock restarts, so no repetition reaches across a null move. */
void pos_make_null(const Pos *p, Pos *n);
Bitboard pos_attackers(const Pos *p, int sq, int by, Bitboard occ);
int pos_status(const Pos *p, int *termination);    /* RES_*, mate/stalemate/drop */
/* the same for hist[n] with the game hist[0..n] before it: adds threefold
 * repetition and the 50-move rule */
int pos_game_status(const Pos *hist, int n, int *termination);

static inline uint64_t pos_tt_key(const Pos *p)
{
    return p->rkey ^ Z_COUNT[p->countdown];
}

/* the child's TT key for a plain move or capture: wrong when e.p., castling
 * rights, a promotion or the drop change it, so good for a prefetch only */
extern uint64_t Z_PSQ[12][64], Z_SIDE;
static inline uint64_t pos_key_after(const Pos *p, Move m)
{
    int from = MOVE_FROM(m), to = MOVE_TO(m), pc = p->board[from];
    uint64_t k = p->rkey ^ Z_SIDE ^ Z_PSQ[pc][from] ^ Z_PSQ[pc][to];
    if (p->board[to] != EMPTY)
        k ^= Z_PSQ[p->board[to]][to];
    return k ^ Z_COUNT[p->countdown ? p->countdown - 1 : 0];
}

/* colour c's pawns that can promote in place: on the last rank of the 6x6 board */
static inline Bitboard pos_in_place(const Pos *p, int c)
{
    return p->countdown ? 0 : p->pcs[c][PAWN] & (c == WHITE ? RANK_BB(6) : RANK_BB(1));
}

/* What the piece pc on sq is worth after the drop: a pawn that can promote in place
 * costs its owner no move, so it counts as the queen it will be. */
static inline int pos_worth(int pc, int sq)
{
    return pc == PAWN && sq >> 3 == 6 ? QUEEN : pc == 6 + PAWN && sq >> 3 == 1 ? 6 + QUEEN : pc;
}

static inline Bitboard pos_board_mask(const Pos *p)
{
    return p->countdown ? ~0ULL : INNER;
}

void move_uci(Move m, char *out);                  /* out >= MOVE_TEXT bytes */
const char *result_str(int res);
const char *termination_str(int term);
