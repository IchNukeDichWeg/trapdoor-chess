/* eval.h -- the hand-written evaluation (PROMPT 5.3), side to move's view. */
#pragma once
#include "position.h"

#define KING_LOST_SCORE 15000   /* a king on the rim that cannot escape in time */

extern const int PIECE_VALUE[6];

int eval(const Pos *p);
