/* data.h -- the training-data format, version 1.
 *
 * A file is a 16-byte header (DATA_MAGIC, then the record size as a 32-bit
 * integer, then 4 zero bytes) and 40-byte records, little-endian. One record
 * per position in which a move was played, whole games in order, so a game
 * can be replayed from its records. The terminal position has no record.
 *
 * score and result are from the side to move's view. */
#pragma once
#include "position.h"

#define DATA_MAGIC "TDDATA1"   /* 7 characters and the 0 byte */

typedef struct {
    uint64_t occ;          /* occupied squares, a1 = bit 0 */
    uint8_t pieces[16];    /* 4 bits per occupied square from a1 up, low
                            * half first: colour * 6 + pawn..king */
    uint32_t game;         /* game number in this file, from 0 */
    int16_t score;         /* search score in cp, mate scores as in search.h */
    uint16_t move;         /* the move played, the low 16 bits of a Move */
    uint16_t fullmove;
    uint8_t countdown;     /* 24..1, 0 after the drop */
    uint8_t flags;         /* bit 0 side to move (1 = Black), bits 1-2 result
                            * (0 loss, 1 draw, 2 win), bits 3-6 castling,
                            * bit 7 in check */
    int8_t ep;             /* e.p. square or -1 */
    uint8_t halfmove;
    uint8_t depth;         /* depth of the search, 0 = not searched, which is
                            * only so for random opening moves */
    uint8_t extra;         /* REC_RANDOM, REC_NOISY, and from bit 2 the pawn
                            * that promoted in place before the move: file |
                            * piece << 3. 0 in files from before 20.12.2026, no
                            * such pawn in those from before 23.12.2026, when the
                            * engine thought it was stuck */
} Record;

_Static_assert(sizeof(Record) == 40, "the record is 40 bytes on disk");

#define REC_SIDE(r) ((r)->flags & 1)
#define REC_RESULT(r) (((r)->flags >> 1) & 3)
#define REC_CASTLING(r) (((r)->flags >> 3) & 15)
#define REC_CHECK(r) ((r)->flags >> 7)

/* extra, only on opening positions that were searched: the move played is
 * random, so the score does not belong to it and the result says little */
#define REC_RANDOM 1
#define REC_NOISY 2        /* the search's own move is a capture or promotion */

#define REC_IN_PLACE(r) ((r)->extra >> 2)
void rec_set_move(Record *r, Move m);   /* keeps REC_RANDOM and REC_NOISY */
Move rec_move(const Record *r);

/* everything but game, score, move, result and depth */
void rec_pack(const Pos *p, Record *r);
/* 1 = ok, 0 = not a legal position (err says why) */
int rec_unpack(const Record *r, Pos *p, char *err, int errlen);
