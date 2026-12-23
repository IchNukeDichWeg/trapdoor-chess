/* data.c -- positions to and from training records (data.h). */
#include <stdio.h>
#include <string.h>
#include "data.h"

void rec_pack(const Pos *p, Record *r)
{
    memset(r, 0, sizeof *r);
    r->occ = p->all;
    Bitboard b = p->all;
    for (int i = 0; b; i++)
        r->pieces[i / 2] |= (uint8_t)(p->board[pop_lsb(&b)] << (i % 2 * 4));
    r->fullmove = p->fullmove;
    r->countdown = p->countdown;
    r->flags = (uint8_t)(p->side | p->castling << 3 | (p->checkers != 0) << 7);
    r->ep = p->ep;
    r->halfmove = p->halfmove > 255 ? 255 : (uint8_t)p->halfmove;
}

void rec_set_move(Record *r, Move m)
{
    r->move = (uint16_t)m;
    r->extra = (uint8_t)((r->extra & 3) | (IN_PLACE(m) & 63) << 2);
}

Move rec_move(const Record *r)
{
    Move m = r->move;
    if (REC_IN_PLACE(r))
        m |= (Move)(REC_IN_PLACE(r) | REC_SIDE(r) << 6) << 16;
    return m;
}

/* Through a FEN: pos_set_fen checks the position and builds every derived
 * field, so a damaged record cannot put the engine in an impossible state. */
int rec_unpack(const Record *r, Pos *p, char *err, int errlen)
{
    static const char PIECES[] = "PNBRQKpnbrqk";
    char board[64], fen[128], *o = fen;
    memset(board, 0, sizeof board);
    Bitboard b = r->occ;
    if (popcount(b) > 32)
        return snprintf(err, errlen, "more than 32 pieces"), 0;
    for (int i = 0; b; i++) {
        int code = r->pieces[i / 2] >> (i % 2 * 4) & 15;
        if (code > 11)
            return snprintf(err, errlen, "bad piece code"), 0;
        board[pop_lsb(&b)] = PIECES[code];
    }
    for (int rank = 7; rank >= 0; rank--) {
        int empty = 0;
        for (int f = 0; f < 8; f++) {
            char c = board[rank * 8 + f];
            if (c && empty)
                *o++ = (char)('0' + empty), empty = 0;
            if (c)
                *o++ = c;
            else
                empty++;
        }
        if (empty)
            *o++ = (char)('0' + empty);
        if (rank)
            *o++ = '/';
    }
    *o++ = ' ';
    *o++ = REC_SIDE(r) ? 'b' : 'w';
    *o++ = ' ';
    int cr = REC_CASTLING(r);
    for (int i = 0; i < 4; i++)
        if (cr & 1 << i)
            *o++ = "KQkq"[i];
    if (!cr)
        *o++ = '-';
    *o++ = ' ';
    if (r->ep >= 0 && r->ep < 64) {
        *o++ = (char)('a' + (r->ep & 7));
        *o++ = (char)('1' + (r->ep >> 3));
    } else {
        *o++ = '-';
    }
    snprintf(o, (size_t)(fen + sizeof fen - o), " %d %d", r->halfmove, r->fullmove);
    if (!pos_set_fen(p, fen, err, errlen))
        return 0;
    if (p->countdown != r->countdown)
        return snprintf(err, errlen, "countdown %d does not fit move %d",
                        r->countdown, r->fullmove), 0;
    return 1;
}
