/* movegen.h -- fully legal move generation for Trap Door Chess. */
#pragma once
#include "position.h"

/* Every legal move of p into ml (MAX_MOVES), returns the count. A position
 * whose result is already set (a king is gone) has none. */
int gen_legal(const Pos *p, Move *ml);

/* The same for the search. It differs only where a pawn can promote in place: there it
 * leaves out the rook and the bishop, whose moves the queen has too. So the search misses
 * one of them taken to avoid a stalemate; the queen wins those positions too, a move or
 * so later. It is empty only when gen_legal is. */
int gen_search(const Pos *p, Move *ml);
/* the moves of gen_search that capture or promote by moving; what a promotion in
 * place is worth is in the eval already */
int gen_noisy(const Pos *p, Move *ml);
/* the moves gen_noisy leaves out, in no promised order */
int gen_quiet(const Pos *p, Move *ml);
/* gen_legal(p) != 0, without the list in most positions */
int has_legal(const Pos *p);
