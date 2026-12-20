/* movegen.h -- fully legal move generation for Trap Door Chess. */
#pragma once
#include "position.h"

/* Every legal move of p into ml (MAX_MOVES), returns the count. A position
 * whose result is already set (a king fell) has none. */
int gen_legal(const Pos *p, Move *ml);
/* the captures, e.p. captures and promotions among them */
int gen_noisy(const Pos *p, Move *ml);
/* the legal moves gen_noisy leaves out, in no promised order */
int gen_quiet(const Pos *p, Move *ml);
/* gen_legal(p) != 0, without the list in most positions */
int has_legal(const Pos *p);
