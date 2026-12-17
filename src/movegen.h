/* movegen.h -- fully legal move generation for Trap Door Chess. */
#pragma once
#include "position.h"

/* Every legal move of p into ml (MAX_MOVES), returns the count. A position
 * whose result is already set (a king fell) has none. */
int gen_legal(const Pos *p, Move *ml);
