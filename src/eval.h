/* eval.h -- the evaluation, side to move's view: a net, or the hand-written
 * one of PROMPT 5.3. */
#pragma once
#include "nnue.h"
#include "position.h"

#define KING_LOST_SCORE 15000   /* a king on the rim that cannot escape in time */

extern const int PIECE_VALUE[6];

/* Every weight of the eval, in centipawns. Only int16_t members, so the
 * tuner can treat the struct as one array. eval.c says what each is. */
typedef struct {
    int16_t psq[3][6][32];
    int16_t lost[2][5];     /* [countdown 24, countdown 0][pawn..queen] */
    int16_t slack[3];
    int16_t passed[6];      /* by steps to the last rank, [0] unused */
    int16_t tempo[3];       /* countdown 24, countdown 0, after the drop */
} EvalWeights;
#define N_WEIGHTS ((int)(sizeof(EvalWeights) / sizeof(int16_t)))

extern const EvalWeights EVAL_HAND, EVAL_TUNED;
extern int opt_tuned_eval;   /* UCI option TunedEval: which of the two eval() uses */

/* the net if one is loaded (nnue.h), else the hand-written eval; ply is the
 * distance from the root, 0 outside a search */
int eval(const Pos *p, NNState *st, int ply);
/* the hand-written eval; *fixed = 1 when a doomed king decides the score */
int eval_hand(const Pos *p, int *fixed);

/* White's view with the given weights, and coef[N_WEIGHTS]: the score is
 * sum(coef * weight) / START_COUNTDOWN up to rounding. *fixed = 1 when a
 * doomed king decides the score and the coefficients say nothing. */
int eval_trace(const Pos *p, const EvalWeights *w, int *coef, int *fixed);
