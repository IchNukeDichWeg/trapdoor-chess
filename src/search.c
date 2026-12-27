/* search.c -- the search.
 *
 * M3 core: iterative deepening, PVS alpha-beta, quiescence, a TT keyed with
 * the countdown, mate-distance pruning, move ordering by TT move, MVV-LVA,
 * killers, history and a rescue bonus.
 *
 * M4 features, each behind a UCI option (OPTS below, with its verdict).
 * An option is on only if its SPRT accepted it; with all of them off (and
 * QsDropAll on, TunedEval off, PruneGuardCD 2) the search was node-identical to
 * the M3 core up to m6b (bench 4,231,203); 4,231,923 since the staged move list.
 * Starting values come from Pygin's csearch.c and are not re-tuned here.
 * Drop rules for all of them (PROMPT 5.2):
 *   - no null move at countdown 1-4: a null move also takes a ply off the
 *     countdown, and it must never be the move that drops the floor;
 *     and none after the drop (NullSix);
 *   - no futility-type pruning (RFP, futility, LMP, SEE pruning, ProbCut)
 *     at countdown 1 (PruneGuardCD; PROMPT 5.2 started at 1-2, and 1 won
 *     the SPRT), where the eval cannot price the drop well enough.
 *
 * Drop awareness:
 *   - A king that fell is terminal at that ply (pos->result), checked
 *     before mate and stalemate, the same order as the rules.
 *   - With QsDropAll (off since its SPRT) quiescence searches every move, not
 *     only captures, when the next one triggers the drop (countdown 1).
 *   - Before the drop a quiet move from a rim square to an inner square
 *     gets an ordering bonus that grows as the countdown shrinks.
 *   - Repetition uses rkey, which ignores the countdown (rule: threefold
 *     ignores it); the TT key includes it.
 * Repetition draws: the usual twofold shortcut (one earlier occurrence is
 * a draw) assumes the side can repeat again, so the repeated position has
 * the same value. Before the drop it does not: the same position at
 * countdown 6 and at countdown 2 are different games, and a defender who
 * needs the drop to arrive would be scored a draw too early (review of
 * 17.12.2026). So one earlier occurrence counts only at the same countdown,
 * which only happens after the drop; otherwise it takes two earlier ones,
 * a real threefold. With RepRoot a position from the game before the root needs
 * the real threefold too: a lost side cannot count on it to come back.
 */
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef __linux__
#include <sys/mman.h>
#define HUGE_ALIGN _Alignas(2 << 20)   /* a 2 MB page of its own */
#else
#define HUGE_ALIGN
#endif
#include "eval.h"
#include "nnue.h"
#include "movegen.h"
#include "search.h"

#include <math.h>
#include <strings.h>

_Static_assert(MAX_PLY <= NN_MAX_PLY, "the net keeps sums for every ply");

#define INF (MATE + 1)
#define EVAL_NONE (-INF - 1)

/* ---- options --------------------------------------------------------- */
/* Defaults are the M4 campaign verdicts (campaigns/m4_search.json, go nodes
 * 50000, SPRT [0, 4] normalized, 18.12.2026): CONFIRMED options are on,
 * REJECTED and NULL ones off. */
static int opt_qs_drop_all = 0, opt_aspiration = 1, opt_check_ext, opt_null = 1,
           opt_rfp = 1, opt_futility = 1, opt_lmp = 1, opt_lmr = 1, opt_hist_gravity = 1,
           opt_lmr_hist = 1, opt_see_prune = 1, opt_qs_see = 1, opt_delta = 1, opt_iir = 1,
           opt_improving, opt_capt_hist = 1, opt_cont_hist = 1, opt_corr_hist = 1,
           opt_probcut, opt_singular = 1;
/* > 0: the clock counts nodes, this many per millisecond. Matches with a clock
 * then give the same games on a busy machine (tools/match.py --nodes-time). */
static int opt_nodes_time;
/* time use per move (M7, docs/results.md), measured on the node clock */
static int opt_partial = 1, opt_time_nodes = 1, opt_time_stable = 1, opt_time_score = 1;
static int opt_time_early = 100;   /* percent more time while the countdown is 12 or more: White's
                                    * moves 1 to 7, Black's 1 to 6; at 11 neither this nor TimeDrop acts */
static int opt_time_drop = 30, opt_time_moves = 22, opt_time_hard = 4, opt_time_next = 60;
/* M8 search round (21.12.2026): Stockfish-style ideas the M4 list did not
 * have, screened by tools/campaign.py --campaign m8; FutDepth passed alone,
 * QsTT, SingDouble and HistPrune as a bundle */
static int opt_tt_eval, opt_null_r, opt_lmr_stat, opt_lmp_depth,
           opt_sing_neg, opt_razor, opt_tt_hist;
/* NULL alone (+4.46, +4.75, +3.47 at 3,000 pairs each); together +9.20 +/- 4.17
 * on top of FutDepth, SPRT [0,4] stopped at the bound (2,135 pairs). QsTT costs
 * 11 % NPS, so a real clock checked it: +6.27 +/- 3.00 at 5+0.05 (2,440 pairs) */
static int opt_qs_tt = 1, opt_sing_double = 1, opt_hist_prune = 1;
/* +6.66 +/- 3.46 on the node clock, SPRT [0,4] stopped at the bound (2,946 pairs) */
static int opt_fut_depth = 1;
/* the quiet history split by which squares the other side attacks; Pygin's
 * THREAT_HIST gave +22.48 +/- 3.9 there. Here it passed on the node clock (M9). */
static int opt_threat_hist = 1;
static int opt_dead_draw = 1;   /* material nobody can win with scores 0 after the drop */
static int opt_wrong_bishop;    /* the same for the pawn on the edge with the wrong bishop */
static int opt_qs_corr = 1;     /* the stand-pat score of quiescence uses the correction history too */
static int opt_clock_eval;  /* after the drop the eval fades as the 50-move clock runs */
static int opt_rep_root;    /* one earlier occurrence is a draw only if it came in the search */
static int opt_corr_king;   /* no correction-history update from a king-lost score */
/* captures that lose material (SEE < 0) come after the quiet moves */
static int opt_bad_capt = 1;
/* late captures are reduced too, one ply less than quiet moves */
static int opt_lmr_capt;
/* four hash slots per key, and entries of earlier searches go first */
static int opt_tt_bucket;
/* M10 ideas from other engines; only LMRDeep passed (docs/results.md) */
static int opt_lmr_cut;      /* a node that should fail high is reduced a ply more */
static int opt_lmr_tt_capt;  /* quiet moves are reduced a ply more when the TT move is a capture */
static int opt_lmr_deep = 1; /* a reduced move that beats the best score by far is searched a ply deeper, by little less deep */
static int opt_corr_piece;   /* a correction history of each side's pieces */
static int opt_corr_cont;    /* and one of the last two moves */
/* Move ordering and reductions (26.12.2026). PawnHist had its match in the second audit, a NULL of
 * +2.33 +/- 2.28 at 10,000 pairs; it is here for LMRSum. ContHist4 was rejected and LMRSum a NULL,
 * +2.05 +/- 2.26 at 10,000 pairs (docs/results.md, 27.12.2026). After the drop Trapfish searches 24
 * plies where v1.4 searches 21, with fewer nodes. Pruning more on its own failed before (Razor,
 * ProbCut, LMRCapt), so these order the quiet moves better first. */
static int opt_pawn_hist;    /* a quiet history split by the pawns on the board */
static int opt_cont_hist4;   /* a continuation history of the move four plies back */
static int opt_lmr_sum;      /* LMR follows the sum of all quiet histories, in fractions of a ply */
/* Second audit (docs/hunt2.md): these passed on the node clock, SPRT [0,4] (docs/results.md) */
static int opt_fail_low_move = 1;  /* a node that fails low leaves the old move in the hash table, and
                                    * the correction history learns there also after a capture */
static int opt_fut_lmr = 1;        /* futility for late quiet moves, at the depth LMR would leave them */
static int opt_qs_tt_stand = 1;    /* a score in the hash table replaces the stand-pat score where its bound allows */
/* delta pruning: percent of the victim's hand-written value. The net rates pieces far higher,
 * but not those on the rim before the drop; 200 against 150 was a NULL (+1.72 +/- 2.27) */
static int opt_delta_val = 150;
/* numbers for tools/spsa.py; the defaults are the values from before they were options */
static int opt_lmr_base = 75, opt_lmr_div = 170;   /* in hundredths */
static int opt_see_quiet = 50, opt_see_capt = 100, opt_hist_margin = 1500, opt_sing_margin = 20,
           opt_asp_window = 25, opt_corr_cap = 64;
/* RFP, futility and delta margin in percent; the values were accepted
 * with the hand eval; with the net 80 % beats 100, 125 is rejected and 65 is a NULL against 80 (M9) */
static int opt_margin_pct = 80;
static int opt_null_min_cd = 5;   /* before the drop, null move only at countdown >= this; after it see NullSix */
/* Null move assumes that passing is never better than the best move. On the 6x6 board a side
 * can run out of useful moves, and a free move then hides the loss: on 22 known mistakes after
 * the drop the engine played the bad move 43 times of 88 with null move and 30 without it
 * there (NullSix off). NullVerify gave 44 and NullStrict 43, so no change (26.12.2026,
 * positions picked from lost games). All three act only after the drop. NullSix off then won
 * its match on the node clock: +6.25 +/- 3.56, SPRT [0,4] stopped at the bound (3,863 pairs) */
static int opt_null_six;          /* 1: null move after the drop too, as up to v1.4 */
static int opt_null_verify;       /* a cut needs a second search in which the side has to move */
static int opt_null_strict;       /* only at expected cut nodes with the eval well above beta */
/* The next three act only after the drop too, and came from the same lost games (26.12.2026).
 * None passed its match, so they keep the search as it was. */
static int opt_pawn_push;         /* a pawn move to the rank before promotion is not skipped or reduced */
static int opt_rfp_six = 100;     /* RFP margin after the drop, percent of the one before it */
static int opt_lmp_six = 100;     /* and the number of quiet moves LMP lets through */
static int opt_guard_cd = 1;      /* no futility-type pruning at countdown 1..this */
static int opt_show_wdl;          /* info lines with the chances of a win, draw and loss */
static int opt_multi_pv = 1;      /* go reports this many root moves, each with its line */

/* One UCI option per toggle (PROMPT 5.2), with its campaign verdict;
 * docs/results.md has the numbers. */
static const struct {
    const char *name;
    int *var;
    int min, max;   /* max 1: a check option */
    const char *status;
} OPTS[] = {
    {"QsDropAll", &opt_qs_drop_all, 0, 1, "off CONFIRMED (the M3 behaviour was on)"},
    {"Aspiration", &opt_aspiration, 0, 1, "CONFIRMED"},
    {"CheckExt", &opt_check_ext, 0, 1, "REJECTED, NULL -0.06 again in M8"},
    {"NullMove", &opt_null, 0, 1, "CONFIRMED"},
    {"NullMinCD", &opt_null_min_cd, 2, 25, "5 per PROMPT 5.2; 3 REJECTED"},
    {"NullSix", &opt_null_six, 0, 1, "off CONFIRMED (was on up to v1.4); acts only with NullMove"},
    {"NullVerify", &opt_null_verify, 0, 1, "no match, off; acts only with NullMove and NullSix"},
    {"NullStrict", &opt_null_strict, 0, 1, "no match, off; acts only with NullMove and NullSix"},
    {"PawnPush", &opt_pawn_push, 0, 1, "NULL +1.39 at 10,000 pairs, off"},
    {"RFPSix", &opt_rfp_six, 50, 400, "100 = as before the drop; 150 was NULL +0.36 at 10,000 pairs; acts only with RFP"},
    {"LMPSix", &opt_lmp_six, 50, 400, "100 = as before the drop; 200 REJECTED; acts only with LMP"},
    {"RFP", &opt_rfp, 0, 1, "CONFIRMED"},
    {"Futility", &opt_futility, 0, 1, "CONFIRMED"},
    {"LMP", &opt_lmp, 0, 1, "CONFIRMED"},
    {"LMR", &opt_lmr, 0, 1, "CONFIRMED"},
    {"HistGravity", &opt_hist_gravity, 0, 1, "CONFIRMED"},
    {"LMRHist", &opt_lmr_hist, 0, 1, "CONFIRMED, acts only with LMR"},
    {"SEEPrune", &opt_see_prune, 0, 1, "CONFIRMED"},
    {"QsSEE", &opt_qs_see, 0, 1, "CONFIRMED"},
    {"Delta", &opt_delta, 0, 1, "CONFIRMED"},
    {"IIR", &opt_iir, 0, 1, "CONFIRMED"},
    {"Improving", &opt_improving, 0, 1, "REJECTED, NULL -3.88 again in M8; acts through RFP, futility and LMR"},
    {"CaptHist", &opt_capt_hist, 0, 1, "CONFIRMED"},
    {"ContHist", &opt_cont_hist, 0, 1, "CONFIRMED"},
    {"CorrHist", &opt_corr_hist, 0, 1, "CONFIRMED, acts through the pruning eval"},
    {"ProbCut", &opt_probcut, 0, 1, "NULL at the 20,000-pair cap and -0.41 in M8, off"},
    {"Singular", &opt_singular, 0, 1, "CONFIRMED"},
    {"PruneGuardCD", &opt_guard_cd, 0, 25, "1 CONFIRMED over 2 (PROMPT 5.2's start), 2 REJECTED again in M10"},
    {"QsTT", &opt_qs_tt, 0, 1, "on in the M8 bundle, CONFIRMED together; NULL +4.46 alone"},
    {"TTEval", &opt_tt_eval, 0, 1, "NULL -2.55 at 3,000 pairs, off"},
    {"NullR", &opt_null_r, 0, 1, "NULL -2.32 at 3,000 pairs, off"},
    {"LMRStat", &opt_lmr_stat, 0, 1, "NULL +2.49 at 3,000 pairs and -0.12 in M10, off; replaces LMRHist when on"},
    {"FutDepth", &opt_fut_depth, 0, 1, "CONFIRMED (M8), acts only with Futility"},
    {"LMPDepth", &opt_lmp_depth, 0, 1, "NULL -0.93 at 3,000 pairs, off; acts only with LMP"},
    {"HistPrune", &opt_hist_prune, 0, 1, "on in the M8 bundle, CONFIRMED together; NULL +3.47 alone"},
    {"SingDouble", &opt_sing_double, 0, 1, "on in the M8 bundle, CONFIRMED together; NULL +4.75 alone; acts only with Singular"},
    {"SingNeg", &opt_sing_neg, 0, 1, "NULL +2.32 at 3,000 pairs and +0.19 in M10, off; acts only with Singular"},
    {"Razor", &opt_razor, 0, 1, "REJECTED (M8)"},
    {"TTHist", &opt_tt_hist, 0, 1, "NULL +1.22 at 3,000 pairs and -0.14 in M10, off"},
    {"ThreatHist", &opt_threat_hist, 0, 1, "CONFIRMED (M9)"},
    {"DeadDraw", &opt_dead_draw, 0, 1, "on in the M9 bundle; corrects a wrong score, not measured alone"},
    {"WrongBishop", &opt_wrong_bishop, 0, 1, "not measured, off; corrects a wrong score"},
    {"FailLowMove", &opt_fail_low_move, 0, 1, "CONFIRMED (second audit)"},
    {"FutLMR", &opt_fut_lmr, 0, 1, "CONFIRMED (second audit), acts only with Futility and LMR"},
    {"QsTTStand", &opt_qs_tt_stand, 0, 1, "CONFIRMED (second audit), acts only with QsTT"},
    {"DeltaVal", &opt_delta_val, 50, 400, "150 beat 100, 200 was NULL against 150 (second audit); acts only with Delta"},
    {"QsCorr", &opt_qs_corr, 0, 1, "CONFIRMED (M9), acts only with CorrHist"},
    {"ClockEval", &opt_clock_eval, 0, 1, "NULL +1.27 (M9), off"},
    {"CorrKing", &opt_corr_king, 0, 1, "NULL -0.83 (M10), off; acts only with CorrHist"},
    {"BadCaptLast", &opt_bad_capt, 0, 1, "CONFIRMED (M9)"},
    {"LMRCapt", &opt_lmr_capt, 0, 1, "NULL -0.52 (M9), off; acts only with LMR"},
    {"RepRoot", &opt_rep_root, 0, 1, "REJECTED (M10)"},
    {"TTBucket", &opt_tt_bucket, 0, 1, "CONFIRMED with a 1 MB hash (M10), no gain with 64 MB, off"},
    {"LMRCut", &opt_lmr_cut, 0, 1, "NULL +0.35 (M10), off; acts only with LMR"},
    {"LMRTTCapt", &opt_lmr_tt_capt, 0, 1, "REJECTED (M10), off; acts only with LMR"},
    {"LMRDeep", &opt_lmr_deep, 0, 1, "CONFIRMED (M10), acts only with LMR"},
    {"CorrPiece", &opt_corr_piece, 0, 1, "NULL -0.23 (M10), off; acts only with CorrHist"},
    {"CorrCont", &opt_corr_cont, 0, 1, "NULL -0.35 (M10), off; acts only with CorrHist"},
    {"PawnHist", &opt_pawn_hist, 0, 1, "NULL +2.33 at 10,000 pairs (second audit), off"},
    {"ContHist4", &opt_cont_hist4, 0, 1, "rejected, off; acts only with ContHist"},
    {"LMRSum", &opt_lmr_sum, 0, 1, "NULL, off; acts only with LMR, replaces LMRHist and LMRStat when on"},
    {"LMRBase", &opt_lmr_base, 0, 300, "75; 89 from SPSA was NULL in a match of all nine (M10)"},
    {"LMRDiv", &opt_lmr_div, 80, 400, "170; 180 from SPSA was NULL in a match of all nine (M10)"},
    {"SEEQuiet", &opt_see_quiet, 5, 300, "50; 53 from SPSA was NULL in a match of all nine (M10)"},
    {"SEECapt", &opt_see_capt, 10, 400, "100; 119 from SPSA was NULL in a match of all nine (M10)"},
    {"HistMargin", &opt_hist_margin, 100, 10000, "1500; 1758 from SPSA was NULL in a match of all nine (M10); acts only with HistPrune"},
    {"SingMargin", &opt_sing_margin, 5, 100, "20 tenths of a centipawn per ply; 18 from SPSA was NULL in a match of all nine (M10)"},
    {"AspWindow", &opt_asp_window, 5, 200, "25; 29 from SPSA was NULL in a match of all nine (M10)"},
    {"CorrCap", &opt_corr_cap, 0, 400, "64; 42 from SPSA was NULL in a match of all nine (M10)"},
    {"MarginPct", &opt_margin_pct, 25, 300, "80 CONFIRMED over 100, 125 REJECTED, 65 NULL +2.71 against 80 (M9)"},
    {"PartialIter", &opt_partial, 0, 1, "CONFIRMED at 10,000 nodes; about no effect with a clock"},
    {"TimeNodes", &opt_time_nodes, 0, 1, "on in the time bundle, CONFIRMED together"},
    {"TimeStable", &opt_time_stable, 0, 1, "on in the time bundle, NULL alone"},
    {"TimeScore", &opt_time_score, 0, 1, "on in the time bundle, NULL alone"},
    {"TimeEarly", &opt_time_early, 0, 300, "100 beat 50, and 50 beat 0; 150 was NULL against 100 (second audit)"},
    {"TimeDrop", &opt_time_drop, 0, 200, "30 % in the time bundle, NULL alone"},
    {"TimeMoves", &opt_time_moves, 5, 100, "22 CONFIRMED over 30"},
    {"TimeHard", &opt_time_hard, 2, 10, "4, not tuned"},
    {"TimeNext", &opt_time_next, 10, 200, "60 %, not tuned"},
    {"NodesTime", &opt_nodes_time, 0, 1000000, "a measuring tool: nodes per ms on the clock"},
    {"MultiPV", &opt_multi_pv, 1, BASE_MOVES, "for analysis; above 1 every line costs nodes"},
    {"UCI_ShowWDL", &opt_show_wdl, 0, 1, "the chances of a win, draw and loss in each info line"},
    {"TunedEval", &opt_tuned_eval, 0, 1, "CONFIRMED, the M5 gate; off = the hand weights"},
};
#define NOPTS ((int)(sizeof OPTS / sizeof OPTS[0]))

static int LMR[64][64];
static int LMR_FINE[64][64];   /* the same in 1/128 ply, for LMRSum */

static void lmr_init(void)
{
    for (int d = 1; d < 64; d++)
        for (int m = 1; m < 64; m++) {
            double r = opt_lmr_base / 100.0 + log((double)d) * log((double)m) / (opt_lmr_div / 100.0);
            LMR[d][m] = (int)r;
            LMR_FINE[d][m] = (int)(r * 128);
        }
}

static int opt_default[NOPTS];   /* the compiled values, kept by search_init */

void search_print_options(void)
{
    for (int i = 0; i < NOPTS; i++) {
        if (OPTS[i].max == 1)
            printf("option name %s type check default %s\n", OPTS[i].name,
                   opt_default[i] ? "true" : "false");
        else
            printf("option name %s type spin default %d min %d max %d\n",
                   OPTS[i].name, opt_default[i], OPTS[i].min, OPTS[i].max);
    }
}

/* 1 = a search option (value applied, or an error printed), 0 = not ours */
int search_set_option(const char *name, const char *value)
{
    for (int i = 0; i < NOPTS; i++) {
        if (strcasecmp(name, OPTS[i].name))
            continue;
        int v;
        if (OPTS[i].max == 1 && !strcasecmp(value, "true"))
            v = 1;
        else if (OPTS[i].max == 1 && !strcasecmp(value, "false"))
            v = 0;
        else {
            char *end;
            long l = strtol(value, &end, 10);
            if (end == value || *end || l < OPTS[i].min || l > OPTS[i].max) {
                printf("info string error %s takes %s\n", name,
                       OPTS[i].max == 1 ? "true or false" : "a number in range");
                return 1;
            }
            v = (int)l;
        }
        if (OPTS[i].var == &opt_tuned_eval && v != opt_tuned_eval)
            search_clear();   /* what it stored came from the other eval */
        *OPTS[i].var = v;
        if (OPTS[i].var == &opt_lmr_base || OPTS[i].var == &opt_lmr_div)
            lmr_init();
        return 1;
    }
    return 0;
}

/* Pygin csearch.c P26 values */
#define RFP_MARGIN (80 * opt_margin_pct / 100)
#define RFP_DEPTH 6
#define FUT_MARGIN (150 * opt_margin_pct / 100)
#define DELTA_MARGIN (200 * opt_margin_pct / 100)
static const int LMP_LIMIT[4] = {0, 6, 10, 14};
#define IIR_MIN_DEPTH 4
#define LMR_SUM_PLY 8192   /* LMRSum: so much history is one ply, at most two; a first guess */
#define PROBCUT_MARGIN 200
#define PROBCUT_DEPTH 5
#define SINGULAR_DEPTH 6   /* Pygin uses 7; the 50k-node campaign reaches depth 7-8 */
#define RAZOR_MARGIN 250         /* M8 values: first guesses, not tuned */
#define FUT_STEP (100 * opt_margin_pct / 100)   /* FutDepth: margin per ply above depth 1 */
#define SING_DOUBLE 20           /* SingDouble: fail this far below the singular beta */
#define HIST_MAX 16384           /* gravity bound of the new history tables */
#define CORR_SIZE (1 << 14)
#define CORR_GRAIN 32
#define CORR_MAX (512 * CORR_GRAIN)

/* NullStrict: the idea of Stockfish 17.1's condition, not tuned here */
#define NULL_STRICT(depth) ((depth) < 20 ? 100 - 5 * (depth) : 0)
#define NULL_MARK (-2)   /* pcto[] of a null move */
#define DEFAULT_MOVETIME 1000   /* ms, for a go with no limit at all */
#define MAX_KEYS (4096 + MAX_PLY + 8)

enum { BOUND_UPPER = 1, BOUND_LOWER = 2, BOUND_EXACT = 3 };

typedef struct {
    int16_t score;
    uint16_t move;
    int8_t depth;
    uint8_t bound;
    uint8_t gen;        /* TTBucket: the search that wrote it, else 0 */
    uint8_t in_place;   /* the bits of the move from IN_PLACE on */
} TTEntry;
_Static_assert(sizeof(TTEntry) == 8, "an entry is one word");
#define TT_MOVE(e) ((Move)(e).move | (Move)(e).in_place << 16)

/* The threads share the table without a lock. The key is stored XORed with the
 * entry, so if two threads write a slot at once and the halves do not belong
 * together, the key does not match and the slot counts as empty. */
typedef struct {
    _Atomic uint64_t check, data;
} TTSlot;

static TTSlot *tt;
static size_t tt_mask;
static uint8_t tt_gen;   /* counts the searches, changed only between them */

#define PAWN_HIST_SIZE 1024   /* 1.5 MB per thread */

/* one of the MultiPV lines */
typedef struct {
    int score, depth, len;
    Move pv[MAX_PLY];
} Line;

/* Everything one searching thread writes to, except the two tables all of
 * them share: the hash table here and the net's table of scores. */
typedef struct {
    int id;                    /* 0 = the main thread */
    uint64_t nodes, node_limit;
    uint64_t others;           /* nodes of the other threads, a moment ago */
    double t0, soft, hard;
    int use_time, stop;
    int null_ply;              /* NullVerify: no null move and no RFP above this ply */
    int clock;                 /* the time comes from a clock, not movetime */
    const _Atomic uint64_t *asked;   /* Limits.stopped */
    uint64_t go_id;                  /* Limits.id */
    uint64_t keys[MAX_KEYS];
    uint8_t cds[MAX_KEYS];   /* countdown of each keys[] entry */
    int nkeys, nroot;        /* nroot: nkeys at the root */
    Move killers[MAX_PLY][2];
    /* [side][hist_at()]: four planes, the first is the only one without ThreatHist */
    int history[2][4 * 64 * 64];
    Move pv[MAX_PLY][MAX_PLY];
    int pvlen[MAX_PLY];
    int seval[MAX_PLY + 2];    /* static eval per ply, EVAL_NONE in check */
    int pcto[MAX_PLY + 2];     /* piece * 64 + to of the move into ply, -1 none */
    int root_depth;
    Pos root;
    int max_depth;
    uint64_t root_nodes[64 * 64];   /* of each root move, in this iteration's first line */
    SearchResult found;        /* of the last depth searched to its end */
    Move found_pv[MAX_PLY];
    int found_len;
    int16_t capt_hist[12][64][6];       /* [piece][to][victim type] */
    int16_t cont_hist[2][12 * 64][12 * 64];  /* [1 or 2 plies back][piece,to][piece,to] */
    int16_t cont_hist4[12 * 64][12 * 64];    /* ContHist4: the same, 4 plies back */
    int16_t pawn_hist[PAWN_HIST_SIZE][12 * 64];   /* PawnHist: [pawns][piece,to] */
    int16_t corr_hist[CORR_SIZE];       /* side-to-move relative */
    int16_t corr_piece[2][CORR_SIZE];   /* CorrPiece: [0 own, 1 the other side's] */
    int16_t corr_cont[12 * 64][12 * 64];   /* CorrCont: [piece,to] of the last two moves */
    NNState nn;
    int multi;                 /* lines asked for, at most one per root move */
    int nlines, nskip;         /* lines found; the root leaves out the moves of the first nskip */
    Move hint;                 /* the root move to try first while nskip > 0 */
    Line lines[MAX_MOVES];    /* best first, used only with multi > 1 */
} Search;

static HUGE_ALIGN Search main_thread;
static Search *threads[SEARCH_MAX_THREADS] = {&main_thread};   /* [0, nthreads) are set */
static int nthreads = 1;
/* every thread reads stop at every node, so it has a cache line of its own */
static struct {
    _Alignas(128) _Atomic int stop;
    _Alignas(128) _Atomic uint64_t nodes;   /* of all threads */
} helpers;

static double now_s(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

void tt_resize(int mb)
{
    size_t n = 1;
    while (n * 2 * sizeof(TTSlot) <= (size_t)mb << 20)
        n *= 2;
    free(tt);
#ifdef __linux__
    /* ask for 2 MB pages, for fewer TLB misses; before the first write */
    size_t big = (size_t)2 << 20, size = (n * sizeof(TTSlot) + big - 1) & ~(big - 1);
    tt = aligned_alloc(big, size);
    if (tt)
        madvise(tt, size, MADV_HUGEPAGE);
#else
    tt = aligned_alloc(64, n * sizeof(TTSlot));   /* four slots fill one cache line */
#endif
    if (!tt) {
        fprintf(stderr, "no memory for the hash table\n");
        exit(1);
    }
    memset(tt, 0, n * sizeof(TTSlot));
    tt_mask = n - 1;
}

void search_clear(void)
{
    memset(tt, 0, (tt_mask + 1) * sizeof(TTSlot));
    for (int i = 0; i < nthreads; i++) {
        Search *S = threads[i];
        memset(S->killers, 0, sizeof S->killers);
        memset(S->history, 0, sizeof S->history);
        memset(S->capt_hist, 0, sizeof S->capt_hist);
        memset(S->cont_hist, 0, sizeof S->cont_hist);
        memset(S->cont_hist4, 0, sizeof S->cont_hist4);
        memset(S->pawn_hist, 0, sizeof S->pawn_hist);
        memset(S->corr_hist, 0, sizeof S->corr_hist);
        memset(S->corr_piece, 0, sizeof S->corr_piece);
        memset(S->corr_cont, 0, sizeof S->corr_cont);
    }
}

int search_thread_count(void)
{
    return nthreads;
}

int search_threads(int n)
{
    int had = nthreads;
    while (nthreads < n) {
#ifdef __linux__
        size_t big = (size_t)2 << 20, room = (sizeof(Search) + big - 1) & ~(big - 1);
        Search *S = aligned_alloc(big, room);
        if (S)
            madvise(S, room, MADV_HUGEPAGE);
#else
        Search *S = aligned_alloc(_Alignof(Search), sizeof *S);
#endif
        if (!S) {
            while (nthreads > had)
                free(threads[--nthreads]);
            return 0;
        }
        memset(S, 0, sizeof *S);
        S->id = nthreads;
        threads[nthreads++] = S;
    }
    while (nthreads > n)
        free(threads[--nthreads]);
    return 1;
}

void search_init(void)
{
    for (int i = 0; i < NOPTS; i++)
        opt_default[i] = *OPTS[i].var;
    lmr_init();
#ifdef __linux__
    madvise(&main_thread, sizeof main_thread, MADV_HUGEPAGE);   /* before the histories are written */
#endif
    tt_resize(64);
    search_clear();
}

/* history with gravity: stays inside +-HIST_MAX */
static void gravity(int16_t *h, int bonus)
{
    int v = *h + bonus - *h * (bonus < 0 ? -bonus : bonus) / HIST_MAX;
    *h = (int16_t)(v > HIST_MAX ? HIST_MAX : v < -HIST_MAX ? -HIST_MAX : v);
}

static uint64_t mix64(uint64_t x)
{
    x ^= x >> 33;
    x *= 0xFF51AFD7ED558CCDULL;
    x ^= x >> 33;
    return x;
}

/* correction-history bucket: the pawns and the countdown, since the eval's
 * error before the drop depends on how close the drop is. The pawns are
 * taken from the side to move's view (Black's mirrored), so a position and
 * its colour flip share a bucket and the symmetry gate holds with it on. */
static int corr_index(const Pos *p)
{
    uint64_t own = p->pcs[p->side][PAWN], opp = p->pcs[!p->side][PAWN];
    if (p->side == BLACK) {
        own = __builtin_bswap64(own);
        opp = __builtin_bswap64(opp);
    }
    uint64_t k = mix64(own ^ 0x9E3779B97F4A7C15ULL) ^
                 mix64(opp + 0x632BE59BD9B4E019ULL) ^
                 mix64((uint64_t)p->countdown + 1);
    return (int)(k & (CORR_SIZE - 1));
}

/* PawnHist: the row of the pawns on the board, from the side to move's view like corr_index */
static int16_t *pawn_row(Search *S, const Pos *p)
{
    uint64_t own = p->pcs[p->side][PAWN], opp = p->pcs[!p->side][PAWN];
    if (p->side == BLACK) {
        own = __builtin_bswap64(own);
        opp = __builtin_bswap64(opp);
    }
    uint64_t k = mix64(own ^ 0x9E3779B97F4A7C15ULL) ^ mix64(opp + 0x632BE59BD9B4E019ULL);
    return S->pawn_hist[k & (PAWN_HIST_SIZE - 1)];
}

/* ContHist4: the row of the move four plies back, NULL when there is none */
static inline int16_t *cont4_row(Search *S, int ply)
{
    return opt_cont_hist && opt_cont_hist4 && ply >= 3 && S->pcto[ply - 3] >= 0 ?
           S->cont_hist4[S->pcto[ply - 3]] : NULL;
}

/* the bucket of one side's pieces without the pawns, mirrored like the pawns above */
static int corr_piece_index(const Pos *p, int side)
{
    uint64_t k = (uint64_t)(p->countdown != 0);
    for (int t = KNIGHT; t <= KING; t++) {
        uint64_t b = p->pcs[side][t];
        k = mix64((k ^ (p->side == BLACK ? __builtin_bswap64(b) : b)) + 0x9E3779B97F4A7C15ULL);
    }
    return (int)(k & (CORR_SIZE - 1));
}

/* the entries that belong to the position; returns how many */
static inline int corr_entries(Search *S, const Pos *p, int ply, int16_t **e)
{
    int n = 0;
    e[n++] = &S->corr_hist[corr_index(p)];
    if (opt_corr_piece) {
        e[n++] = &S->corr_piece[0][corr_piece_index(p, p->side)];
        e[n++] = &S->corr_piece[1][corr_piece_index(p, !p->side)];
    }
    if (opt_corr_cont && ply && S->pcto[ply] >= 0 && S->pcto[ply - 1] >= 0)
        e[n++] = &S->corr_cont[S->pcto[ply - 1]][S->pcto[ply]];
    return n;
}

/* the eval moved by what the correction history has learnt: the sum of the entries */
static inline int corrected(Search *S, const Pos *p, int e, int ply)
{
    int16_t *en[4];
    int n = corr_entries(S, p, ply, en), cv = 0;
    for (int i = 0; i < n; i++)
        cv += *en[i];
    cv /= CORR_GRAIN;
    return e + (cv > opt_corr_cap ? opt_corr_cap : cv < -opt_corr_cap ? -opt_corr_cap : cv);
}

static int is_capture(const Pos *p, Move m)
{
    int from = MOVE_FROM(m), to = MOVE_TO(m);
    if (p->board[to] != EMPTY)
        return 1;
    return to == p->ep && p->board[from] % 6 == PAWN && (from & 7) != (to & 7) &&
           !IN_PLACE(m);   /* a new piece on its way past */
}

/* the type of the piece on sq as a victim, a pawn on an e.p. square's empty one: a
 * pawn that can promote in place is a queen (pos_worth) */
static inline int victim_type(const Pos *p, int sq)
{
    int pc = p->board[sq];
    if (pc == EMPTY)
        return PAWN;
    return (p->countdown ? pc : pos_worth(pc, sq)) % 6;
}

/* Can the other side take the king of the side to move with a pawn that promotes in
 * place first? By rule that is no check, but it has to be met like one. */
static int king_hit(const Pos *p)
{
    int them = !p->side;
    Bitboard b = pos_in_place(p, them);
    if (__builtin_expect(!b, 1))
        return 0;
    int ksq = lsb(p->pcs[p->side][KING]);
    return (b & (KNIGHT_ATT[ksq] | bishop_att(ksq, p->all) | rook_att(ksq, p->all))) != 0;
}

/* Piece values of the static exchange evaluation, see_ge. A quiet move
 * scores what it loses on its target square. Before the drop it
 * ignores that a piece on the rim dies anyway, one reason SEE pruning stays
 * off near the drop (PruneGuardCD). */
static const int SEE_V[6] = {100, 300, 320, 480, 900, 20000};

/* 1 if the exchange the move starts is worth at least thr. Both sides take
 * with their least valuable piece first and stop when that is better; a king
 * never takes a defended piece. */
static int see_ge(const Pos *p, Move m, int thr)
{
    int from = MOVE_FROM(m), to = MOVE_TO(m);
    Bitboard occ = p->all ^ (1ULL << from);
    int gain = 0, cur = IN_PLACE(m) ? (int)IN_PLACE_PT(m) : p->board[from] % 6;
    if (p->board[to] != EMPTY) {
        gain = SEE_V[victim_type(p, to)];
    } else if (is_capture(p, m)) {   /* e.p.: the captured pawn leaves too */
        gain = SEE_V[PAWN];
        occ ^= 1ULL << (to + (p->side == WHITE ? -8 : 8));
    }
    if (MOVE_PROMO(m)) {
        gain += SEE_V[MOVE_PROMO(m)] - SEE_V[PAWN];
        cur = MOVE_PROMO(m);
    }
    /* bal: what the side that just moved is ahead of its goal, if the other
     * side takes back for nothing */
    int bal = gain - thr;
    if (bal < 0)
        return 0;
    bal = SEE_V[cur] - bal;
    if (bal <= 0)
        return 1;
    occ |= 1ULL << to;
    Bitboard diag = p->pcs[0][BISHOP] | p->pcs[1][BISHOP] | p->pcs[0][QUEEN] | p->pcs[1][QUEEN];
    Bitboard line = p->pcs[0][ROOK] | p->pcs[1][ROOK] | p->pcs[0][QUEEN] | p->pcs[1][QUEEN];
    /* pos_attackers of both colours with one slider lookup each */
    Bitboard att = (KNIGHT_ATT[to] & (p->pcs[0][KNIGHT] | p->pcs[1][KNIGHT])) |
                   (KING_ATT[to] & (p->pcs[0][KING] | p->pcs[1][KING])) |
                   (PAWN_ATT[BLACK][to] & p->pcs[WHITE][PAWN]) |
                   (PAWN_ATT[WHITE][to] & p->pcs[BLACK][PAWN]) |
                   (bishop_att(to, occ) & diag) | (rook_att(to, occ) & line);
    int side = p->side, res = 1;
    for (;;) {
        side = !side;
        att &= occ;
        Bitboard mine = att & p->occ[side];
        if (!mine)
            break;
        res ^= 1;
        int pt = PAWN;
        Bitboard b;
        while (!(b = mine & p->pcs[side][pt]))
            pt++;
        if (pt == KING)   /* only if nothing can take it back */
            return (att & p->occ[!side]) ? res ^ 1 : res;
        bal = SEE_V[pt] - bal;
        if (bal < res)
            break;
        occ ^= b & -b;
        if (pt == PAWN || pt == BISHOP || pt == QUEEN)
            att |= bishop_att(to, occ) & diag;
        if (pt == ROOK || pt == QUEEN)
            att |= rook_att(to, occ) & line;
    }
    return res;
}

static int has_non_pawn(const Pos *p)
{
    int c = p->side;
    return (p->occ[c] & ~p->pcs[c][PAWN] & ~p->pcs[c][KING]) != 0;
}

/* mate scores are stored relative to the node, not the root */
static int score_to_tt(int s, int ply)
{
    return s > MATE_BOUND ? s + ply : s < -MATE_BOUND ? s - ply : s;
}

static int score_from_tt(int s, int ply)
{
    return s > MATE_BOUND ? s - ply : s < -MATE_BOUND ? s + ply : s;
}

/* 1 = e is the entry of key */
static inline int tt_read(uint64_t key, TTEntry *e)
{
    if (opt_tt_bucket) {
        const TTSlot *b = &tt[key & tt_mask & ~(size_t)3];
        for (int i = 0; i < 4; i++) {
            uint64_t d = atomic_load_explicit(&b[i].data, memory_order_relaxed);
            if ((atomic_load_explicit(&b[i].check, memory_order_relaxed) ^ d) == key) {
                memcpy(e, &d, sizeof *e);
                return e->bound != 0;
            }
        }
        return 0;
    }
    const TTSlot *t = &tt[key & tt_mask];
    uint64_t data = atomic_load_explicit(&t->data, memory_order_relaxed);
    memcpy(e, &data, sizeof *e);
    return (atomic_load_explicit(&t->check, memory_order_relaxed) ^ data) == key;
}

/* TTBucket: the slot of the key, else the one worth least, where a search
 * back in the game counts as TT_AGE plies less depth. A quiescence entry
 * (depth 0) takes only a slot worth 0 or less. */
#define TT_AGE 8
static void tt_store4(uint64_t key, int score, Move m, int depth, int bound, int ply)
{
    TTSlot *b = &tt[key & tt_mask & ~(size_t)3], *t = b;
    int low = 1 << 30;
    TTEntry e;
    uint64_t d;
    for (int i = 0; i < 4; i++) {
        d = atomic_load_explicit(&b[i].data, memory_order_relaxed);
        memcpy(&e, &d, sizeof e);
        if (e.bound && (atomic_load_explicit(&b[i].check, memory_order_relaxed) ^ d) == key) {
            t = &b[i];
            if (depth < e.depth && (bound != BOUND_EXACT || depth <= 0)) {   /* keep it, as of this search */
                e.gen = tt_gen;
                goto write;
            }
            if (!m)
                m = TT_MOVE(e);
            low = -(1 << 30);
            break;
        }
        int worth = e.bound ? e.depth - TT_AGE * (uint8_t)(tt_gen - e.gen) : -(1 << 29);
        if (worth < low) {
            low = worth;
            t = &b[i];
        }
    }
    if (depth <= 0 && low > 0)
        return;
    e = (TTEntry){(int16_t)score_to_tt(score, ply), (uint16_t)m, (int8_t)depth, (uint8_t)bound, tt_gen,
                  (uint8_t)IN_PLACE(m)};
write:
    memcpy(&d, &e, sizeof d);
    atomic_store_explicit(&t->check, key ^ d, memory_order_relaxed);
    atomic_store_explicit(&t->data, d, memory_order_relaxed);
}

static void tt_store(uint64_t key, int score, Move m, int depth, int bound, int ply)
{
    if (opt_tt_bucket) {
        tt_store4(key, score, m, depth, bound, ply);
        return;
    }
    TTEntry e;
    int same = tt_read(key, &e);
    if (!same || depth >= e.depth || bound == BOUND_EXACT) {
        TTSlot *t = &tt[key & tt_mask];
        uint64_t data;
        if (!m && same)
            m = TT_MOVE(e);
        e = (TTEntry){(int16_t)score_to_tt(score, ply), (uint16_t)m, (int8_t)depth, (uint8_t)bound, 0,
                      (uint8_t)IN_PLACE(m)};
        memcpy(&data, &e, sizeof data);
        atomic_store_explicit(&t->check, key ^ data, memory_order_relaxed);
        atomic_store_explicit(&t->data, data, memory_order_relaxed);
    }
}

/* quiescence entries (depth 0) never push out an entry of the main search */
static void tt_store_qs(uint64_t key, int score, Move m, int bound, int ply)
{
    if (opt_tt_bucket) {
        tt_store4(key, score, m, 0, bound, ply);
        return;
    }
    TTEntry e;
    tt_read(key, &e);   /* fills e from the slot whether or not the key matches */
    if (e.depth <= 0)
        tt_store(key, score, m, 0, bound, ply);
}

/* the LMP limit at this depth, 1 << 30 when none */
static inline int lmp_limit(const Pos *p, int depth)
{
    if (!opt_lmp)
        return 1 << 30;
    if (depth <= 3)
        return LMP_LIMIT[depth] * (p->countdown ? 100 : opt_lmp_six) / 100;
    return opt_lmp_depth && depth <= 8 ? 4 + depth * depth : 1 << 30;
}

/* The main thread alone watches the clock and the stop command. All threads watch the node limit:
 * with more than one, each adds its nodes to a common count, 256 at a time. */
/* seconds since the search started, by the clock or by NodesTime */
static double elapsed(const Search *S, uint64_t nodes)
{
    return opt_nodes_time ? nodes / (opt_nodes_time * 1000.0) : now_s() - S->t0;
}

static void check_stop(Search *S)
{
    if (nthreads > 1) {
        if ((S->nodes & 255) == 0)
            S->others = atomic_fetch_add_explicit(&helpers.nodes, 256, memory_order_relaxed) +
                        256 - S->nodes;
        if (S->id && atomic_load_explicit(&helpers.stop, memory_order_relaxed))
            S->stop = 1;
    }
    if (S->node_limit && S->nodes + S->others >= S->node_limit)
        S->stop = 1;
    if ((S->nodes & 1023) == 0 &&
        ((S->asked && atomic_load_explicit(S->asked, memory_order_relaxed) >= S->go_id) ||
         (S->use_time && elapsed(S, S->nodes + S->others) >= S->hard)))
        S->stop = 1;
}

/* the side whose king fell lost; both kings falling is a draw */
static int terminal_score(const Pos *p, int ply)
{
    if (p->result == RES_DRAW)
        return 0;
    int winner = p->result == RES_WHITE ? WHITE : BLACK;
    return winner == p->side ? MATE - ply : -MATE + ply;
}

/* King, bishop and pawns on the b- or g-file against a bare king that stands on the promotion
 * square or beside it, and the bishop cannot attack that square. With one or two pawns not one of
 * 43,252 positions is won (solved exactly, 26.12.2026), so the search stops there with 0. The net
 * says about 400 cp, and the engine traded won games into it. Not with a pawn that the drop left
 * on the promotion rank: it promotes in place, and many of those are won. */
static inline int wrong_bishop(const Pos *p)
{
    if (!opt_wrong_bishop || p->countdown || popcount(p->all) < 4 || popcount(p->all) > 5)
        return 0;
    int c = more_than_one(p->occ[WHITE]) ? WHITE : BLACK;   /* the side that has more than a king */
    Bitboard pawns = p->pcs[c][PAWN], bishop = p->pcs[c][BISHOP];
    if (more_than_one(p->occ[!c]) || !pawns || !bishop || more_than_one(bishop) ||
        p->occ[c] != (pawns | bishop | p->pcs[c][KING]))
        return 0;
    int file = lsb(pawns) & 7;
    if ((file != 1 && file != 6) || (pawns & ~(0x0101010101010101ULL << file)))
        return 0;
    int promo = (c == WHITE ? 6 : 1) * 8 + file, b = lsb(bishop), k = lsb(p->pcs[!c][KING]);
    if (pawns >> promo & 1)
        return 0;
    return (((b >> 3) + b + (promo >> 3) + promo) & 1) && (k == promo || (KING_ATT[promo] >> k & 1));
}

/* After the drop: bare kings, or king and one minor piece against a bare king.
 * Nobody can mate, and tools/match.py and datagen end the game there as a draw.
 * The net never saw such a position and says about 200 cp for the piece.
 * And the draw of WrongBishop. */
static inline int dead_draw(const Pos *p)
{
    if (wrong_bishop(p))
        return 1;
    return opt_dead_draw && !p->countdown && popcount(p->all) <= 3 &&
           !(p->pcs[0][PAWN] | p->pcs[1][PAWN] | p->pcs[0][ROOK] | p->pcs[1][ROOK] |
             p->pcs[0][QUEEN] | p->pcs[1][QUEEN]);
}

/* Two knights against a bare king: 816 of 2,062,544 legal positions are won, all
 * of them mates at once (audit, 21.12.2026), but the net says 350 to 650 cp. Only
 * the leaf score is 0, so the search still finds such a mate. */
static inline int dead_knights(const Pos *p)
{
    return opt_dead_draw && !p->countdown && popcount(p->all) == 4 &&
           (popcount(p->pcs[WHITE][KNIGHT]) == 2 || popcount(p->pcs[BLACK][KNIGHT]) == 2);
}

static int is_repetition(const Search *S, const Pos *p)
{
    /* keys[nkeys - 1] is p itself; only the same side to move can match */
    int stop = S->nkeys - 1 - p->halfmove;
    if (stop < 0)
        stop = 0;
    int seen = 0;
    for (int i = S->nkeys - 3; i >= stop; i -= 2)
        if (S->keys[i] == p->rkey) {
            if ((S->cds[i] == p->countdown && (!opt_rep_root || i >= S->nroot - 1)) || ++seen >= 2)
                return 1;
        }
    return 0;
}

/* every square the side not to move attacks */
static Bitboard threats(const Pos *p)
{
    int them = !p->side;
    const Bitboard *b = p->pcs[them];
    Bitboard w = b[PAWN], file_h = FILE_A_BB << 7, s;
    Bitboard a = them == WHITE ? ((w << 7) & ~file_h) | ((w << 9) & ~FILE_A_BB)
                               : ((w >> 9) & ~file_h) | ((w >> 7) & ~FILE_A_BB);
    for (s = b[KNIGHT]; s;)
        a |= KNIGHT_ATT[pop_lsb(&s)];
    for (s = b[BISHOP] | b[QUEEN]; s;)
        a |= bishop_att(pop_lsb(&s), p->all);
    for (s = b[ROOK] | b[QUEEN]; s;)
        a |= rook_att(pop_lsb(&s), p->all);
    for (s = b[KING]; s;)
        a |= KING_ATT[pop_lsb(&s)];
    return a;
}

/* index in history[side]: leaving an attacked square and going to one are
 * different moves. thr is threats(), or 0 for plane 0. */
static inline int hist_at(Bitboard thr, int from, int to)
{
    return (int)((thr >> from & 1) << 13 | (thr >> to & 1) << 12) | from * 64 | to;
}

#define TIE_RANGE (1 << 21)   /* above every tiebreak */

/* Ties in the ordering score break on the move's squares seen from the
 * mover's side (Black's mirrored), not on generation order. With any
 * pruning the result depends on move order, so a position and its colour
 * flip must order alike for the symmetry gate (4.4); generation order is
 * not symmetric. */
static inline int tiebreak(Move m, int side)
{
    int f = MOVE_FROM(m), t = MOVE_TO(m);
    if (side == BLACK) {
        f ^= 56;
        t ^= 56;
    }
    int in = (int)IN_PLACE(m) & 63;   /* file and piece, the same for both colours */
    return ((in * 64 + f) * 64 + t) * 8 + MOVE_PROMO(m);
}

/* every capture and queen promotion scores above this, every quiet move and
 * the underpromotions that take nothing below it */
#define QUIETS_FROM 8500000

/* sc[i] = the ordering score * TIE_RANGE + the tiebreak, so no two are equal
 * and pick() compares one number */
static inline __attribute__((always_inline)) void score_moves(Search *S, const Pos *p, const Move *ml, int64_t *sc, int n,
                        Move ttm, int ply, Bitboard thr)
{
    const int16_t *c4 = cont4_row(S, ply), *ph = NULL;
    for (int i = 0; i < n; i++) {
        Move m = ml[i];
        int from = MOVE_FROM(m), to = MOVE_TO(m), v;
        int pc = p->board[from];
        if (m == ttm) {
            v = 1 << 30;
        } else if (is_capture(p, m)) {
            int victim = victim_type(p, to);
            v = 10000000 + PIECE_VALUE[victim] * 16 - pc % 6 + (MOVE_PROMO(m) == QUEEN) * 9000000;
            if (victim == KING)
                v = 1 << 29;
            if (opt_capt_hist)
                v += S->capt_hist[pc][to][victim] / 8;
        } else if (MOVE_PROMO(m) == QUEEN) {
            v = 9000000;
        } else if (m == S->killers[ply][0]) {
            v = 8000000;
        } else if (m == S->killers[ply][1]) {
            v = 7900000;
        } else {
            v = S->history[p->side][hist_at(thr, from, to)];
            if (opt_cont_hist) {
                if (S->pcto[ply] >= 0)
                    v += S->cont_hist[0][S->pcto[ply]][pc * 64 + to];
                if (ply && S->pcto[ply - 1] >= 0)
                    v += S->cont_hist[1][S->pcto[ply - 1]][pc * 64 + to];
                if (c4)
                    v += c4[pc * 64 + to];
            }
            if (opt_pawn_hist) {
                if (!ph)
                    ph = pawn_row(S, p);
                v += ph[pc * 64 + to];
            }
            if (MOVE_PROMO(m))
                v -= 1000000;   /* underpromotions last */
            /* rescue: rim square to inner square, more urgent near the drop */
            if (p->countdown && ((RIM >> from) & 1) && ((INNER >> to) & 1))
                v += (START_COUNTDOWN + 1 - p->countdown) * 1000;
        }
        sc[i] = (int64_t)v * TIE_RANGE + tiebreak(m, p->side);
    }
}

/* score_moves for a list of quiet moves without the TT move: the same scores, with
 * nothing for the CPU to guess per move */
static inline __attribute__((always_inline)) void score_quiets_with(Search *S, const Pos *p, const Move *ml, int64_t *sc, int n,
                         int ply, Bitboard thr, int more)
{
    static const int16_t none[768];
    const int *h = S->history[p->side];
    const int16_t *c0 = opt_cont_hist && S->pcto[ply] >= 0 ? S->cont_hist[0][S->pcto[ply]] : none;
    const int16_t *c1 = opt_cont_hist && ply && S->pcto[ply - 1] >= 0 ?
                        S->cont_hist[1][S->pcto[ply - 1]] : none;
    const int16_t *c4 = more ? cont4_row(S, ply) : NULL, *ph = more && opt_pawn_hist ? pawn_row(S, p) : none;
    if (!c4)
        c4 = none;
    Move k0 = S->killers[ply][0], k1 = S->killers[ply][1];
    Bitboard rim = p->countdown ? RIM : 0;
    int urgent = (START_COUNTDOWN + 1 - p->countdown) * 1000;
    for (int i = 0; i < n; i++) {
        Move m = ml[i];
        int from = MOVE_FROM(m), to = MOVE_TO(m), at = p->board[from] * 64 + to;
        int v = h[hist_at(thr, from, to)] + c0[at] + c1[at];
        if (more)
            v += c4[at] + ph[at];
        v += rim >> from & ~RIM >> to & 1 ? urgent : 0;
        v = m == k1 ? 7900000 : v;
        v = m == k0 ? 8000000 : v;
        sc[i] = (int64_t)v * TIE_RANGE + tiebreak(m, p->side);
    }
}

/* two loops, so the engine without the two newer tables does not pay for them */
static inline void score_quiets(Search *S, const Pos *p, const Move *ml, int64_t *sc, int n,
                                int ply, Bitboard thr)
{
    if (opt_pawn_hist || opt_cont_hist4)
        score_quiets_with(S, p, ml, sc, n, ply, thr, 1);
    else
        score_quiets_with(S, p, ml, sc, n, ply, thr, 0);
}

#ifndef NDEBUG
static int is_legal(const Pos *p, Move m)
{
    Move ml[MAX_MOVES];
    int n = gen_legal(p, ml), i = 0;
    while (i < n && ml[i] != m)
        i++;
    return i < n;
}
#endif

/* takes m out of the list if it is there; returns the new length */
static inline int drop_move(Move *ml, int n, Move m)
{
    for (int i = 0; i < n; i++)
        if (ml[i] == m) {
            ml[i] = ml[n - 1];
            return n - 1;
        }
    return n;
}

/* The index of the highest score in [i, n). No two scores are equal. One compare
 * after the other is a chain the CPU cannot shorten, so the maximum is taken
 * several at a time and then looked up. */
#if defined(__AVX512F__)
#include <immintrin.h>
static inline int best_at(const int64_t *sc, int n, int i)
{
    if (i + 1 >= n)
        return i;
    __m512i best = _mm512_set1_epi64(sc[i]);
    for (int j = i + 1; j < n; j += 8) {
        __mmask8 k = n - j >= 8 ? 0xFF : (__mmask8)((1u << (n - j)) - 1);
        best = _mm512_mask_max_epi64(best, k, best, _mm512_maskz_loadu_epi64(k, sc + j));
    }
    best = _mm512_set1_epi64(_mm512_reduce_max_epi64(best));
    for (int j = i;; j += 8) {
        __mmask8 k = n - j >= 8 ? 0xFF : (__mmask8)((1u << (n - j)) - 1);
        unsigned eq = _mm512_mask_cmpeq_epi64_mask(k, _mm512_maskz_loadu_epi64(k, sc + j), best);
        if (eq)
            return j + __builtin_ctz(eq);
    }
}
#elif defined(__AVX2__)
#include <immintrin.h>
static inline __m256i max4(__m256i a, __m256i b)
{
    return _mm256_blendv_epi8(a, b, _mm256_cmpgt_epi64(b, a));
}

static inline int best_at(const int64_t *sc, int n, int i)
{
    if (i + 1 >= n)
        return i;
    __m256i best = _mm256_set1_epi64x(sc[i]);
    int j = i + 1;
    for (; j + 4 <= n; j += 4)
        best = max4(best, _mm256_loadu_si256((const __m256i *)(sc + j)));
    best = max4(best, _mm256_permute4x64_epi64(best, 0x4E));
    best = max4(best, _mm256_permute4x64_epi64(best, 0xB1));
    int64_t s = _mm256_extract_epi64(best, 0);
    for (; j < n; j++)
        s = sc[j] > s ? sc[j] : s;
    best = _mm256_set1_epi64x(s);
    for (j = i; j + 4 <= n; j += 4) {
        __m256i eq = _mm256_cmpeq_epi64(_mm256_loadu_si256((const __m256i *)(sc + j)), best);
        int m = _mm256_movemask_pd(_mm256_castsi256_pd(eq));
        if (m)
            return j + __builtin_ctz(m);
    }
    while (sc[j] != s)
        j++;
    return j;
}
#else
static inline int best_at(const int64_t *sc, int n, int i)
{
    int b = i;
    int64_t s = sc[i];
    for (int j = i + 1; j < n; j++) {
        b = sc[j] > s ? j : b;
        s = sc[j] > s ? sc[j] : s;
    }
    return b;
}
#endif

static inline Move pick(Move *ml, int64_t *sc, int n, int i)
{
    int b = best_at(sc, n, i);
    int64_t s = sc[b];
    Move m = ml[b];
    ml[b] = ml[i];
    sc[b] = sc[i];
    ml[i] = m;
    sc[i] = s;
    return m;
}

/* Where the side to move gives check: sq[pt] for a piece that lands there,
 * and the pieces that give one by leaving their line to the king. */
typedef struct {
    Bitboard sq[6], movers;
    int ksq;
} Checks;

static Checks checks_of(const Pos *p)
{
    int us = p->side, ksq = lsb(p->pcs[!us][KING]);
    const Bitboard *b = p->pcs[us];
    Checks c = {.movers = 0, .ksq = ksq};
    c.sq[PAWN] = PAWN_ATT[!us][ksq];
    c.sq[KNIGHT] = KNIGHT_ATT[ksq];
    c.sq[BISHOP] = bishop_att(ksq, p->all);
    c.sq[ROOK] = rook_att(ksq, p->all);
    c.sq[QUEEN] = c.sq[BISHOP] | c.sq[ROOK];
    c.sq[KING] = 0;
    Bitboard sliders = (bishop_att(ksq, 0) & (b[BISHOP] | b[QUEEN])) |
                       (rook_att(ksq, 0) & (b[ROOK] | b[QUEEN]));
    while (sliders) {
        Bitboard between = BETWEEN[ksq][pop_lsb(&sliders)] & p->all;
        if (between && !more_than_one(between))
            c.movers |= between & p->occ[us];
    }
    return c;
}

/* whether the quiet move m gives check. Castling and the move that drops the
 * floor are rare and are made to find out. */
static int quiet_checks(const Pos *p, const Checks *c, Move m)
{
    int from = MOVE_FROM(m), to = MOVE_TO(m), d = to - from, pt = p->board[from] % 6;
    if (p->countdown == 1 || IN_PLACE(m) || (pt == KING && (d == 2 || d == -2))) {
        Pos child;
        pos_make(p, m, &child);
        return child.checkers != 0;
    }
    return (c->sq[pt] >> to & 1) || ((c->movers >> from & 1) && !(LINE[c->ksq][from] >> to & 1));
}

const char *search_check(const Pos *p, const Move *ml, int n)
{
    Search *S = &main_thread;
    int64_t a[MAX_MOVES], b[MAX_MOVES];
    if (!n)
        return NULL;
    Checks c = checks_of(p);
    Bitboard thr = threats(p);
    for (int sq = 0; sq < 64; sq++)
        if ((thr >> sq & 1) != (pos_attackers(p, sq, !p->side, p->all) != 0))
            return "threats is wrong";
    score_moves(S, p, ml, a, n, 0, 4, thr);   /* at a ply with four moves before it */
    score_quiets(S, p, ml, b, n, 4, thr);
    for (int i = 0; i < n; i++) {
        Pos child;
        pos_make(p, ml[i], &child);
        if (quiet_checks(p, &c, ml[i]) != (child.checkers != 0))
            return "quiet_checks is wrong";
        if (a[i] != b[i])
            return "score_quiets is wrong";
    }
    return NULL;
}

/* PawnPush: a pawn move to the rank before promotion, on the 6x6 board */
static inline int near_promotion(const Pos *p, Move m)
{
    return opt_pawn_push && !p->countdown && p->board[MOVE_FROM(m)] % 6 == PAWN &&
           MOVE_TO(m) >> 3 == (p->side == WHITE ? 5 : 2);
}

/* takes the quiet moves without check out of the list, but not those of
 * PawnPush; returns the new length. sc may be NULL. */
static int only_checks(const Pos *p, const Checks *c, Move *ml, int64_t *sc, int n)
{
    int k = 0;
    for (int i = 0; i < n; i++)
        if (is_capture(p, ml[i]) || MOVE_PROMO(ml[i]) || IN_PLACE(ml[i]) || quiet_checks(p, c, ml[i]) ||
            near_promotion(p, ml[i])) {
            ml[k] = ml[i];
            if (sc)
                sc[k] = sc[i];
            k++;
        }
    return k;
}

#ifdef TREE_HOOK
void tree_hook(const Pos *p);
#endif

/* eval(), 0 for a bare king against two knights, and with ClockEval less of it the longer nothing was taken or
 * pushed. Not inside eval(): the net's table of scores does not know the clock. */
static inline int eval_clock(Search *S, const Pos *p, int ply)
{
    if (dead_knights(p))
        return 0;
#ifdef TREE_HOOK        /* tools/relabel.c only */
    tree_hook(p);
#endif
    int v = eval(p, &S->nn, ply);
    if (opt_clock_eval && !p->countdown)
        v = v * (200 - (p->halfmove < 100 ? p->halfmove : 100)) / 200;
    return v;
}

static int guarded(const Pos *p)
{
    return p->countdown >= 1 && p->countdown <= opt_guard_cd;
}

/* The clock stands at 100. Read before the TT, whose key has no clock. Mate
 * beats the 50-move rule. */
static int fifty_score(const Pos *p, int ply)
{
    return p->checkers && !has_legal(p) ? -MATE + ply : 0;
}

/* first: called by search(), not by itself. Only then a king that a pawn could take after
 * promoting in place (king_hit) must be met with every move: such a threat stays on
 * the board, so with one on each side the tree would have no end. */
static int qsearch(Search *S, const Pos *p, int alpha, int beta, int ply, int first)
{
    S->nodes++;
    check_stop(S);
    if (p->result != RES_NONE)
        return terminal_score(p, ply);
    if (p->halfmove >= 100)
        return fifty_score(p, ply);
    if (dead_draw(p))
        return 0;
    if (ply >= MAX_PLY - 1)
        return eval_clock(S, p, ply);
    Move ml[MAX_MOVES];
    int64_t sc[MAX_MOVES];
    /* in check, or the next move drops the floor: every move counts */
    int hit = first && king_hit(p);
    int all = p->checkers || hit || (p->countdown == 1 && opt_qs_drop_all);
    int best = -INF, stand = -INF, n, old_alpha = alpha;
    uint64_t key = 0;
    Move qttm = 0, best_move = 0;
    int qts = 0, qtb = 0;   /* the score and bound of the table */
    if (opt_qs_tt) {
        TTEntry e;
        /* the search with every move is another one than the search without: own entries */
        key = pos_tt_key(p) ^ (hit ? 0x9E3779B97F4A7C15ULL : 0);
        if (tt_read(key, &e)) {
            int ts = score_from_tt(e.score, ply);
            if (beta - alpha == 1 && (e.bound == BOUND_EXACT ||
                                      (e.bound == BOUND_LOWER && ts >= beta) ||
                                      (e.bound == BOUND_UPPER && ts <= alpha)))
                return ts;
            qttm = TT_MOVE(e);
            qts = ts;
            qtb = e.bound;
        }
    }
    if (all) {
        n = gen_search(p, ml);
        if (!n)
            return p->checkers ? -MATE + ply : 0;
    } else {
        best = stand = eval_clock(S, p, ply);
        if (opt_qs_corr && opt_corr_hist && stand > -KING_LOST_SCORE + 1000 &&
            stand < KING_LOST_SCORE - 1000 && !dead_knights(p))
            best = stand = corrected(S, p, stand, ply);
        if (opt_qs_tt_stand && qts > -KING_LOST_SCORE + 1000 && qts < KING_LOST_SCORE - 1000 &&
            stand > -KING_LOST_SCORE + 1000 && stand < KING_LOST_SCORE - 1000 &&
            (qtb & (qts > stand ? BOUND_LOWER : BOUND_UPPER)))
            best = stand = qts;
        if (best >= beta)
            return has_legal(p) ? best : 0;
        n = gen_noisy(p, ml);
        if (!n && !has_legal(p))
            return 0;
        if (best > alpha)
            alpha = best;
    }
    int prune = !all && !guarded(p);
    /* only a list with quiet moves reads the quiet history */
    score_moves(S, p, ml, sc, n, qttm, ply, opt_threat_hist && all ? threats(p) : 0);
    for (int i = 0; i < n; i++) {
        Move m = pick(ml, sc, n, i);
        if (prune && !MOVE_PROMO(m)) {
            int to = MOVE_TO(m);
            int victim = victim_type(p, to);
            int rim = p->countdown && !((0x007E7E7E7E7E7E00ULL >> to) & 1);
            if (opt_delta && victim != KING &&
                stand + PIECE_VALUE[victim] * (rim ? 100 : opt_delta_val) / 100 + DELTA_MARGIN <= alpha)
                continue;
            if (opt_qs_see && !see_ge(p, m, 0))
                continue;
        }
        Pos c;
        if (opt_qs_tt)
            __builtin_prefetch(&tt[pos_key_after(p, m) & tt_mask]);
        pos_make(p, m, &c);
        if (opt_qs_tt)   /* the guess misses the drop, castling rights and e.p. */
            __builtin_prefetch(&tt[pos_tt_key(&c) & tt_mask]);
        nnue_prefetch(&c);
        S->pcto[ply + 1] = p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m);
        int s = -qsearch(S, &c, -beta, -alpha, ply + 1, 0);
        if (S->stop)
            return 0;
        if (s > best) {
            best = s;
            if (s > alpha) {
                alpha = s;
                best_move = m;
                if (s >= beta)
                    break;
            }
        }
    }
    if (opt_qs_tt)
        tt_store_qs(key, best, best_move,
                    best >= beta ? BOUND_LOWER : best > old_alpha ? BOUND_EXACT : BOUND_UPPER, ply);
    return best;
}

/* the M3 butterfly history, or with HistGravity a bounded table with a
 * malus for the quiets that did not cut */
static void history_update(Search *S, int side, Bitboard thr, Move m, int depth, int good)
{
    int *h = &S->history[side][hist_at(thr, MOVE_FROM(m), MOVE_TO(m))];
    if (!opt_hist_gravity) {
        if (!good)
            return;
        *h += depth * depth;
        if (*h > 1000000)
            for (int a = 0; a < 2 * 4 * 64 * 64; a++)
                (&S->history[0][0])[a] /= 2;
        return;
    }
    int bonus = depth * depth * 16 > 1600 ? 1600 : depth * depth * 16;
    if (!good)
        bonus = -bonus;
    int v = *h + bonus - *h * (bonus < 0 ? -bonus : bonus) / HIST_MAX;
    *h = v > HIST_MAX ? HIST_MAX : v < -HIST_MAX ? -HIST_MAX : v;
}

static int stat_bonus(int depth)
{
    return depth * depth * 16 > 1600 ? 1600 : depth * depth * 16;
}

static void cont_update(Search *S, const Pos *p, Move m, int ply, int bonus)
{
    int pc = p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m);
    if (S->pcto[ply] >= 0)
        gravity(&S->cont_hist[0][S->pcto[ply]][pc], bonus);
    if (ply && S->pcto[ply - 1] >= 0)
        gravity(&S->cont_hist[1][S->pcto[ply - 1]][pc], bonus);
    int16_t *c4 = cont4_row(S, ply);
    if (c4)
        gravity(&c4[pc], bonus);
}

static void capt_update(Search *S, const Pos *p, Move m, int bonus)
{
    int to = MOVE_TO(m);
    int victim = victim_type(p, to);
    gravity(&S->capt_hist[p->board[MOVE_FROM(m)]][to][victim], bonus);
}

/* has an earlier line of this depth taken the root move m? */
static int is_skipped(const Search *S, Move m)
{
    for (int i = 0; i < S->nskip; i++)
        if (S->lines[i].pv[0] == m)
            return 1;
    return 0;
}

/* cut: a search with an empty window that should fail high (LMRCut) */
static int search(Search *S, const Pos *p, int alpha, int beta, int depth, int ply, Move excluded, int cut)
{
    S->pvlen[ply] = ply;
    if (p->result != RES_NONE)
        return terminal_score(p, ply);
    if (ply && (is_repetition(S, p) || dead_draw(p)))
        return 0;
    if (ply >= MAX_PLY - 1)
        return eval_clock(S, p, ply);
    if (ply) {   /* mate-distance pruning */
        if (alpha < -MATE + ply)
            alpha = -MATE + ply;
        if (beta > MATE - ply - 1)
            beta = MATE - ply - 1;
        if (alpha >= beta)
            return alpha;
    }
    if (p->halfmove >= 100)
        return fifty_score(p, ply);
    if (depth <= 0)
        return qsearch(S, p, alpha, beta, ply, 1);
    S->nodes++;
    check_stop(S);
    if (S->stop)
        return 0;

    int pv_node = beta - alpha > 1;
    int in_check = p->checkers || king_hit(p);   /* no static eval, no pruning */
    uint64_t key = pos_tt_key(p);
    TTEntry e;
    Move ttm = 0;
    int tt_score = 0, tt_depth = -1, tt_bound = 0;
    /* an excluded-move search shares the key, so it neither reads nor
     * writes the TT. The same holds for the root of a second MultiPV line. */
    int part = !ply && S->nskip;
    if (part) {
        ttm = S->hint;
    } else if (!excluded && tt_read(key, &e)) {
        ttm = TT_MOVE(e);
        tt_score = score_from_tt(e.score, ply);
        tt_depth = e.depth;
        tt_bound = e.bound;
        if (!pv_node && ply && tt_depth >= depth &&
            (tt_bound == BOUND_EXACT ||
             (tt_bound == BOUND_LOWER && tt_score >= beta) ||
             (tt_bound == BOUND_UPPER && tt_score <= alpha))) {
            if (opt_tt_hist && ttm && tt_score >= beta && !is_capture(p, ttm) && !MOVE_PROMO(ttm) &&
                !IN_PLACE(ttm)) {
                history_update(S, p->side, opt_threat_hist ? threats(p) : 0, ttm, depth, 1);
                if (opt_cont_hist)
                    cont_update(S, p, ttm, ply, stat_bonus(depth));
                if (opt_pawn_hist)
                    gravity(&pawn_row(S, p)[p->board[MOVE_FROM(ttm)] * 64 + MOVE_TO(ttm)], stat_bonus(depth));
            }
            return tt_score;
        }
    }

    Move ml[MAX_MOVES];
    int64_t sc[MAX_MOVES];
    int n = 0;
    /* A TT move is legal, because the key holds the whole position, so there
     * is no mate or stalemate. The list waits until the pruning below has not
     * cut, and then the TT move goes first without one. */
    if (in_check) {
        if (!ttm && !(n = gen_search(p, ml)))
            return p->checkers ? -MATE + ply : 0;
    } else if (!ttm && !has_legal(p)) {
        return 0;
    }

    /* static eval: only computed when a feature reads it, so with every
     * toggle off the search is the M3 core */
    int guard = guarded(p);
    int static_eval = EVAL_NONE, peval = EVAL_NONE;
    if (!in_check && (opt_rfp || opt_futility || opt_null || opt_probcut ||
                      opt_improving || opt_corr_hist || opt_razor || opt_tt_eval)) {
        static_eval = peval = eval_clock(S, p, ply);
        if (opt_corr_hist && !dead_knights(p))
            peval = corrected(S, p, peval, ply);
    }
    /* a TT bound on the right side of the eval is the better guess */
    if (opt_tt_eval && peval != EVAL_NONE && tt_depth >= 0 &&
        tt_score > -MATE_BOUND && tt_score < MATE_BOUND &&
        (tt_bound & (tt_score > peval ? BOUND_LOWER : BOUND_UPPER)))
        peval = tt_score;
    S->seval[ply] = static_eval;
    int improving = opt_improving && ply >= 2 && static_eval != EVAL_NONE &&
                    S->seval[ply - 2] != EVAL_NONE && static_eval > S->seval[ply - 2];

    if (opt_iir && depth >= IIR_MIN_DEPTH && !ttm && !in_check && !excluded)
        depth--;

    /* pre-move pruning: non-PV, not in check, no mate bound in play */
    if (!pv_node && !in_check && !excluded && ply &&
        beta > -MATE_BOUND && beta < MATE_BOUND) {
        if (opt_razor && !guard && depth <= 2 && peval + RAZOR_MARGIN * depth < alpha) {
            int s = qsearch(S, p, alpha, alpha + 1, ply, 1);
            if (S->stop)
                return 0;
            if (s <= alpha)
                return s;
        }
        /* not where NullVerify checks a null move: RFP would answer without a move */
        if (opt_rfp && !guard && depth <= RFP_DEPTH && ply >= S->null_ply &&
            peval - RFP_MARGIN * (p->countdown ? 100 : opt_rfp_six) / 100 * (depth - improving) >= beta)
            return peval;
        /* a null move takes a ply off the countdown too, so it stays away
         * from the drop (NullMinCD) and never follows another null move */
        if (opt_null && depth >= 3 && peval >= beta && has_non_pawn(p) &&
            S->pcto[ply] != NULL_MARK && ply >= S->null_ply &&
            (p->countdown == 0 || p->countdown >= opt_null_min_cd) &&
            (p->countdown || (opt_null_six &&
                             (!opt_null_strict || (cut && peval >= beta + NULL_STRICT(depth)))))) {
            int over = (peval - beta) / 200;
            int R = opt_null_r ? 3 + depth / 3 + (over < 3 ? over : 3) : 2 + depth / 6;
            Pos c;
            pos_make_null(p, &c);
            S->cds[S->nkeys] = c.countdown;
            S->keys[S->nkeys++] = c.rkey;
            S->pcto[ply + 1] = NULL_MARK;
            int s = -search(S, &c, -beta, -beta + 1, depth - 1 - R, ply + 1, 0, !cut);
            S->nkeys--;
            if (S->stop)
                return 0;
            if (s >= beta) {
                s = s >= MATE_BOUND ? beta : s;   /* never trust a null mate */
                if (!opt_null_verify || p->countdown || S->null_ply)
                    return s;
                /* the same node again, less deep and with a move to make; no null move in
                 * the first three quarters of it, or the next one would hide the same loss */
                int vd = depth - 1 - R > 1 ? depth - 1 - R : 1;
                S->null_ply = ply + 1 + 3 * vd / 4;
                int v = search(S, p, beta - 1, beta, vd, ply, 0, 0);
                S->null_ply = 0;
                if (S->stop)
                    return 0;
                if (v >= beta)
                    return s;
            }
        }
        if (opt_probcut && !guard && depth >= PROBCUT_DEPTH &&
            beta + PROBCUT_MARGIN < MATE_BOUND) {
            int rbeta = beta + PROBCUT_MARGIN;
            int nn = gen_noisy(p, ml);
            score_moves(S, p, ml, sc, nn, ttm, ply, 0);
            for (int i = 0; i < nn; i++) {
                Move m = pick(ml, sc, nn, i);
                if (!see_ge(p, m, rbeta - peval))
                    continue;
                Pos c;
                pos_make(p, m, &c);
                nnue_prefetch(&c);
                S->cds[S->nkeys] = c.countdown;
                S->keys[S->nkeys++] = c.rkey;
                S->pcto[ply + 1] = p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m);
                int s = -qsearch(S, &c, -rbeta, -rbeta + 1, ply + 1, 1);
                if (!S->stop && s >= rbeta)
                    s = -search(S, &c, -rbeta, -rbeta + 1, depth - 4, ply + 1, 0, !cut);
                S->nkeys--;
                if (S->stop)
                    return 0;
                if (s >= rbeta)   /* as Pygin: no TT store, the margin taken back */
                    return s - PROBCUT_MARGIN;
            }
        }
    }

    /* singular extension: if every other move fails well below the TT
     * score, the TT move is the only one and gets a ply more; if the other
     * moves also beat beta, cut (multicut) */
    int se_ext = 0;
    if (opt_singular && ply && ply < 2 * S->root_depth && depth >= SINGULAR_DEPTH &&
        ttm && !excluded && tt_depth >= depth - 3 && (tt_bound & BOUND_LOWER) &&
        tt_score > -MATE_BOUND && tt_score < MATE_BOUND) {
        int sbeta = tt_score - opt_sing_margin * depth / 10;
        int s = search(S, p, sbeta - 1, sbeta, (depth - 1) / 2, ply, ttm, cut);
        if (S->stop)
            return 0;
        S->pvlen[ply] = ply;   /* the excluded search wrote this ply's PV */
        if (s < sbeta)
            se_ext = opt_sing_double && !pv_node && ply < S->root_depth &&
                     s < sbeta - SING_DOUBLE ? 2 : 1;
        else if (sbeta >= beta)
            return sbeta;
        else if (opt_sing_neg && tt_score >= beta)
            se_ext = -1;   /* the TT move is not alone, but it will likely cut: search it less */
    }

    /* the map of ThreatHist, made only where the quiet history is read or
     * written: out of check, a node that a capture cuts does without */
    Bitboard thr = 0;
    int have_thr = !opt_threat_hist;
#define THR (have_thr ? thr : (have_thr = 1, thr = threats(p)))

    /* The moves come in stages, so a node that cuts early never makes the
     * rest: the TT move, then captures and promotions, and the quiet moves
     * once nothing in the list goes before them. The order is the one of the
     * full list, only that each stage reads the history tables when it starts,
     * after the moves before it were searched. */
    enum { GEN_TT, GEN_NOISY, GEN_QUIET, GEN_DONE } stage = GEN_DONE;
    if (n)
        score_moves(S, p, ml, sc, n, ttm, ply, THR);
    else if (ttm)
        stage = GEN_TT;
    else
        stage = GEN_NOISY;
    int best = -INF, old_alpha = alpha, searched = 0, nquiet = 0;
    Move best_move = 0;
    Move quiets[BASE_MOVES], caps[128];   /* 16 pieces take at most 8 pieces each */
    int nq = 0, nc = 0, quiets_cut = 0;
    Checks checks;
    int prunes = ply && !pv_node && !in_check && !guard;
    int futile = opt_futility && (depth == 1 || (opt_fut_depth && depth <= 6)) ?
                 peval + FUT_MARGIN + FUT_STEP * (depth - 1) + (improving ? RFP_MARGIN / 2 : 0) : INF;
    /* Once this holds it holds for the rest of the node (nquiet and alpha only
     * grow), so every later quiet move without check goes at once. The ones
     * that check stay, and only SEE prunes them. Those of PawnPush stay too. */
#define CUT_QUIETS (prunes && best > -MATE_BOUND && \
                    (nquiet >= lmp_limit(p, depth) || futile <= alpha))
    for (int i = 0;; i++) {
        Move m;
        int good_capt = 0;
        if (stage == GEN_TT) {
            assert(is_legal(p, ttm));
            m = ml[0] = ttm;
            n = 1;
            stage = GEN_NOISY;
        } else {
            if (stage == GEN_NOISY) {
                int k = drop_move(ml + i, gen_noisy(p, ml + i), ttm);
                score_moves(S, p, ml + i, sc + i, k, 0, ply, 0);
                n = i + k;
                stage = GEN_QUIET;
            }
            m = i < n ? pick(ml, sc, n, i) : 0;
            /* a capture that loses material waits until after the quiet moves.
             * SEE is asked only when the capture's turn has come. */
            while (opt_bad_capt && !guard && !in_check && stage == GEN_QUIET && m &&
                   sc[i] >= (int64_t)QUIETS_FROM * TIE_RANGE && !MOVE_PROMO(m) && !see_ge(p, m, 0)) {
                sc[i] -= (int64_t)20000000 * TIE_RANGE;
                m = pick(ml, sc, n, i);
            }
            /* every capture still at the front passed the loop above */
            good_capt = opt_bad_capt && !guard && !in_check && stage == GEN_QUIET && m &&
                        sc[i] >= (int64_t)QUIETS_FROM * TIE_RANGE && !MOVE_PROMO(m);
            if (stage == GEN_QUIET && (!m || sc[i] < (int64_t)QUIETS_FROM * TIE_RANGE)) {
                int k = drop_move(ml + n, gen_quiet(p, ml + n), ttm);
                /* what the pruning below would take out is not scored */
                if (CUT_QUIETS) {
                    quiets_cut = 1;
                    checks = checks_of(p);
                    k = only_checks(p, &checks, ml + n, NULL, k);
                }
                if (k)   /* else no map of threats for nothing */
                    score_quiets(S, p, ml + n, sc + n, k, ply, THR);
                n += k;
                stage = GEN_DONE;
                m = i < n ? pick(ml, sc, n, i) : 0;
            }
            if (!m)
                break;
        }
        if (m == excluded || (part && is_skipped(S, m)))
            continue;
        /* a promotion in place is pruned by SEE only, and has no history of its own */
        int quiet = !is_capture(p, m) && !MOVE_PROMO(m) && !IN_PLACE(m);
        int push = quiet && near_promotion(p, m);
        Pos c;

        /* move-loop pruning, once a move has kept us out of a mate */
        if (prunes && best > -MATE_BOUND) {
            if (quiet && !quiets_cut && CUT_QUIETS) {
                quiets_cut = 1;
                checks = checks_of(p);
                n = i + 1 + only_checks(p, &checks, ml + i + 1, sc + i + 1, n - i - 1);
                if (!push && !quiet_checks(p, &checks, m))
                    continue;
            }
            /* a quiet move whose squares nothing attacks cannot lose material, so
             * see_ge (threshold <= 0) holds; the same for a capture that
             * passed see_ge(p, m, 0) above */
            if (opt_see_prune && depth <= 6 && !push &&
                !(quiet ? opt_threat_hist && have_thr &&
                              !((thr >> MOVE_FROM(m) | thr >> MOVE_TO(m)) & 1)
                        : good_capt) &&
                !see_ge(p, m, quiet ? -opt_see_quiet * depth * depth : -opt_see_capt * depth))
                continue;
        }
        __builtin_prefetch(&tt[pos_key_after(p, m) & tt_mask]);
        pos_make(p, m, &c);
        /* the guess misses the drop, lost castling rights and e.p. squares */
        __builtin_prefetch(&tt[pos_tt_key(&c) & tt_mask]);
        nnue_prefetch(&c);
        int gives_check = c.checkers != 0;
        /* a quiet move the continuation history hates goes at low depth */
        if (opt_hist_prune && prunes && best > -MATE_BOUND && quiet && !push && !gives_check &&
            depth <= 3) {
            int at = p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m);
            int ch = (S->pcto[ply] >= 0 ? S->cont_hist[0][S->pcto[ply]][at] : 0) +
                     (ply && S->pcto[ply - 1] >= 0 ? S->cont_hist[1][S->pcto[ply - 1]][at] : 0);
            if (ch < -opt_hist_margin * depth)
                continue;
        }
        if (opt_fut_lmr && opt_futility && opt_lmr && prunes && best > -MATE_BOUND && quiet && !push &&
            !gives_check && searched >= 3 && depth >= 2) {
            int ld = depth - 1 - LMR[depth < 64 ? depth : 63][searched < 64 ? searched : 63];
            if (ld <= 4 && peval + FUT_MARGIN + FUT_STEP * (ld > 1 ? ld - 1 : 0) <= alpha)
                continue;
        }
        if (quiet) {
            nquiet++;
            quiets[nq++] = m;
        } else if (is_capture(p, m) && !IN_PLACE(m)) {
            caps[nc++] = m;
        }

        int nd = depth - 1;
        if (ply < 2 * S->root_depth) {
            if (opt_check_ext && gives_check)
                nd++;
            else if (se_ext && m == ttm)
                nd += se_ext;
        }

        S->cds[S->nkeys] = c.countdown;
        S->keys[S->nkeys++] = c.rkey;
        S->pcto[ply + 1] = p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m);
        int s;
        uint64_t before = S->nodes;
        if (searched == 0) {
            s = -search(S, &c, -beta, -alpha, nd, ply + 1, 0, !pv_node && !cut);
        } else {
            int R = 0;
            if (opt_lmr && depth >= 3 && searched >= 3 && !in_check && !gives_check && !push &&
                (quiet || (IN_PLACE(m) && !is_capture(p, m) && !MOVE_PROMO(m)))) {
                R = LMR[depth < 64 ? depth : 63][searched < 64 ? searched : 63];
                if (pv_node && R)
                    R--;
                if (opt_improving && !improving)
                    R++;
                if (opt_lmr_cut && cut)
                    R++;
                if (opt_lmr_tt_capt && ttm && is_capture(p, ttm))
                    R++;
                if (opt_lmr_sum) {
                    int at = p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m);
                    const int16_t *c4 = cont4_row(S, ply);
                    int st = S->history[p->side][hist_at(THR, MOVE_FROM(m), MOVE_TO(m))];
                    if (opt_cont_hist)
                        st += (S->pcto[ply] >= 0 ? S->cont_hist[0][S->pcto[ply]][at] : 0) +
                              (ply && S->pcto[ply - 1] >= 0 ? S->cont_hist[1][S->pcto[ply - 1]][at] : 0) +
                              (c4 ? c4[at] : 0);
                    if (opt_pawn_hist)
                        st += pawn_row(S, p)[at];
                    int adj = st / (LMR_SUM_PLY / 128);
                    adj = adj > 256 ? 256 : adj < -256 ? -256 : adj;
                    int d = depth < 64 ? depth : 63, k = searched < 64 ? searched : 63;
                    /* the whole plies added above stay; the fraction the table cut off comes back */
                    int fine = LMR_FINE[d][k] + (R - LMR[d][k]) * 128 - adj;
                    R = fine > 0 ? fine / 128 : 0;
                } else if (opt_lmr_stat) {   /* history and both continuation tables */
                    int at = p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m);
                    int st = S->history[p->side][hist_at(THR, MOVE_FROM(m), MOVE_TO(m))] +
                             (S->pcto[ply] >= 0 ? S->cont_hist[0][S->pcto[ply]][at] : 0) +
                             (ply && S->pcto[ply - 1] >= 0 ? S->cont_hist[1][S->pcto[ply - 1]][at] : 0);
                    int adj = st / 8192;
                    R -= adj > 2 ? 2 : adj < -2 ? -2 : adj;
                } else if (opt_lmr_hist) {
                    int adj = S->history[p->side][hist_at(THR, MOVE_FROM(m), MOVE_TO(m))] / 4096;
                    R -= adj > 1 ? 1 : adj < -1 ? -1 : adj;
                }
                if (R > nd - 1)
                    R = nd - 1;
                if (R < 0)
                    R = 0;
            }
            if (opt_lmr_capt && opt_lmr && !guard && depth >= 3 && searched >= 3 && !quiet &&
                is_capture(p, m) && !MOVE_PROMO(m) && !in_check && !gives_check) {
                int to = MOVE_TO(m), victim = victim_type(p, to);
                int adj = S->capt_hist[p->board[MOVE_FROM(m)]][to][victim] / 4096;
                R = LMR[depth < 64 ? depth : 63][searched < 64 ? searched : 63] - 1 - pv_node;
                R -= adj > 1 ? 1 : adj < -1 ? -1 : adj;
                R = R > nd - 1 ? nd - 1 : R;
                R = R < 0 ? 0 : R;
            }
            s = -search(S, &c, -alpha - 1, -alpha, nd - R, ply + 1, 0, R || !cut);
            if (R && s > alpha) {
                int d = nd;
                if (opt_lmr_deep && ply && ply < 2 * S->root_depth && best > -MATE_BOUND)
                    d += s > best + 50 ? 1 : s < best + 10 ? -1 : 0;
                if (d > nd - R)
                    s = -search(S, &c, -alpha - 1, -alpha, d, ply + 1, 0, !cut);
            }
            if (s > alpha && s < beta)
                s = -search(S, &c, -beta, -alpha, nd, ply + 1, 0, 0);
        }
        S->nkeys--;
        searched++;
        if (!ply && !part)
            S->root_nodes[MOVE_FROM(m) * 64 + MOVE_TO(m)] += S->nodes - before;
        if (S->stop)
            return 0;
        if (s > best) {
            best = s;
            if (!opt_fail_low_move)
                best_move = m;
            if (s > alpha) {
                alpha = s;
                best_move = m;
                S->pv[ply][ply] = m;
                memcpy(&S->pv[ply][ply + 1], &S->pv[ply + 1][ply + 1],
                       (S->pvlen[ply + 1] - ply - 1) * sizeof(Move));
                S->pvlen[ply] = S->pvlen[ply + 1] > ply + 1 ? S->pvlen[ply + 1] : ply + 1;
                if (s >= beta) {
                    int bonus = stat_bonus(depth);
                    if (quiet) {
                        if (S->killers[ply][0] != m) {
                            S->killers[ply][1] = S->killers[ply][0];
                            S->killers[ply][0] = m;
                        }
                        history_update(S, p->side, THR, m, depth, 1);
                        if (opt_hist_gravity)
                            for (int q = 0; q < nq - 1; q++)
                                history_update(S, p->side, THR, quiets[q], depth, 0);
                        if (opt_cont_hist) {
                            cont_update(S, p, m, ply, bonus);
                            for (int q = 0; q < nq - 1; q++)
                                cont_update(S, p, quiets[q], ply, -bonus);
                        }
                        if (opt_pawn_hist) {
                            int16_t *ph = pawn_row(S, p);
                            gravity(&ph[p->board[MOVE_FROM(m)] * 64 + MOVE_TO(m)], bonus);
                            for (int q = 0; q < nq - 1; q++)
                                gravity(&ph[p->board[MOVE_FROM(quiets[q])] * 64 + MOVE_TO(quiets[q])], -bonus);
                        }
                    }
                    if (opt_capt_hist) {
                        for (int q = 0; q < nc; q++)
                            capt_update(S, p, caps[q], caps[q] == m ? bonus : -bonus);
                    }
                    break;
                }
            }
        }
    }
    if (!searched)   /* only the excluded move was legal */
        return alpha;
    if (excluded || part)
        return best;
    int bound = best >= beta ? BOUND_LOWER : alpha > old_alpha ? BOUND_EXACT : BOUND_UPPER;
    /* correction history learns how far the search moved off the static
     * eval, where the bound says which way the truth lies */
    if (opt_corr_hist && static_eval != EVAL_NONE && best > -MATE_BOUND && best < MATE_BOUND &&
        (!best_move || !is_capture(p, best_move)) &&
        /* +-KING_LOST_SCORE is a rule, not an error of the eval: one such update
         * fills the bucket, and it takes a dozen others to empty it */
        !(opt_corr_king && (abs(best) > KING_LOST_SCORE - 1000 ||
                            abs(static_eval) > KING_LOST_SCORE - 1000)) &&
        !dead_knights(p) &&
        !(bound == BOUND_LOWER && best <= static_eval) &&
        !(bound == BOUND_UPPER && best >= static_eval)) {
        int16_t *ce[4];
        int w = depth + 1 > 16 ? 16 : depth + 1;
        int n_ce = corr_entries(S, p, ply, ce), sum = 0;
        for (int i = 0; i < n_ce; i++)
            sum += *ce[i];
        for (int i = 0; i < n_ce; i++) {
            /* one entry moves towards the error; several share what their sum still misses,
             * or each would learn all of it and the sum would correct it several times */
            int v = n_ce == 1 ? ((int)*ce[i] * (256 - w * 8) + (best - static_eval) * CORR_GRAIN * (w * 8)) / 256
                              : *ce[i] + ((best - static_eval) * CORR_GRAIN - sum) * (w * 8) / 256 / n_ce;
            *ce[i] = (int16_t)(v > CORR_MAX ? CORR_MAX : v < -CORR_MAX ? -CORR_MAX : v);
        }
    }
    tt_store(key, best, best_move, depth, bound, ply);
    return best;
}

/* The chances of a win, a draw and a loss in permille, for the side to move. The fit
 * of tools/wdl.py on 19,870 games of r100rold (27.12.2026, docs/results.md): a win is
 * 1 / (1 + exp((a - score) / b)), a loss the same for -score, and a draw the rest.
 * a is the score that wins every second game. a and b depend on the countdown and,
 * after the drop, on the number of pieces. They belong to the built-in net. */
static const double WDL_BEFORE[6] = {227.8, -223.5, 140.5, 85.1, 33.9, -18.1};
static const double WDL_AFTER[6] = {932.8, -2033.9, 1445.0, 138.0, -139.8, 108.5};
void wdl(const Pos *p, int score, int *w, int *d, int *l)
{
    int men = popcount(p->all) - 2;
    const double *c = p->countdown ? WDL_BEFORE : WDL_AFTER;
    double x = p->countdown ? p->countdown / 24.0 : (men > 24 ? 24 : men) / 24.0;
    double a = c[0] + x * (c[1] + x * c[2]), b = c[3] + x * (c[4] + x * c[5]);
    *w = (int)(1000 / (1 + exp((a - score) / b)) + 0.5);
    *l = (int)(1000 / (1 + exp((a + score) / b)) + 0.5);
    if (score > MATE_BOUND || score < -MATE_BOUND)
        *w = score > 0 ? 1000 : 0, *l = 1000 - *w;
    if (*w + *l > 1000)   /* both rounded up */
        *l = 1000 - *w;
    *d = 1000 - *w - *l;
}

/* one info line; number: its MultiPV number, 0 = not shown */
static void print_line(const Pos *root, int number, int depth, int score, const Move *pv, int len,
                       uint64_t nodes, double dt)
{
    flockfile(stdout);   /* isready is answered during a search: not in this line */
    printf("info depth %d ", depth);
    if (number)
        printf("multipv %d ", number);
    printf("score ");
    if (score > MATE_BOUND)
        printf("mate %d", (MATE - score + 1) / 2);
    else if (score < -MATE_BOUND)
        printf("mate %d", -(MATE + score + 1) / 2);   /* odd: the own king falls with our move */
    else
        printf("cp %d", score);
    if (opt_show_wdl) {
        int w, d, l;
        wdl(root, score, &w, &d, &l);
        printf(" wdl %d %d %d", w, d, l);
    }
    printf(" nodes %llu nps %llu time %d pv", (unsigned long long)nodes,
           (unsigned long long)(dt > 0 ? nodes / dt : 0), (int)(dt * 1000));
    char u[MOVE_TEXT];
    for (int i = 0; i < len; i++) {
        move_uci(pv[i], u);
        printf(" %s", u);
    }
    printf("\n");
    fflush(stdout);
    funlockfile(stdout);
}

/* the last depth S searched to its end */
static void print_info(const Search *S, uint64_t nodes, double dt)
{
    if (S->multi == 1)
        /* the number is shown for an only move too, once lines are asked for */
        print_line(&S->root, opt_multi_pv > 1, S->found.depth, S->found.score, S->found_pv, S->found_len, nodes, dt);
    for (int i = 0; S->multi > 1 && i < S->nlines; i++) {
        const Line *l = &S->lines[i];
        print_line(&S->root, i + 1, l->depth, l->score, l->pv, l->len, nodes, dt);
    }
}

/* the depth all lines of S reached; the missing ones of a stopped depth are the last */
static int full_depth(const Search *S)
{
    return S->nlines ? S->lines[S->nlines - 1].depth : S->found.depth;
}

/* Whether helper id leaves out depth d. If all threads went through the same
 * depths they would mostly repeat each other's work, so the helpers take turns
 * in blocks of 1 to 4 depths (the scheme of older Stockfish versions). It
 * reached depth 15 2.2 times as fast as one thread with 4 threads and 2.4
 * times with 8; without it 1.8 and 2.0 (20 game positions, Apple M5 Pro). */
static int skips(int id, int d)
{
    static const uint8_t SIZE[20] = {1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 4, 4, 4, 4, 4, 4, 4, 4};
    static const uint8_t PHASE[20] = {0, 1, 0, 1, 2, 3, 0, 1, 2, 3, 4, 5, 0, 1, 2, 3, 4, 5, 6, 7};
    int i = (id - 1) % 20;
    return (d + PHASE[i]) / SIZE[i] % 2;
}

/* How much of the planned time this move deserves, after an iteration: more
 * when the best move took a small part of the nodes, changed lately or the
 * score fell over the last three depths, less in the opposite cases. */
static double time_scale(const Search *S, uint64_t iter_nodes, int stable, const int *scores, int d)
{
    double f = 1;
    if (opt_time_nodes && iter_nodes) {
        Move b = S->found.best;
        double part = (double)S->root_nodes[MOVE_FROM(b) * 64 + MOVE_TO(b)] / (double)iter_nodes;
        f *= 1.75 - 1.15 * part;
    }
    if (opt_time_stable)
        f *= 1.3 - 0.07 * (stable < 8 ? stable : 8);
    if (opt_time_score && d > 4) {
        double drop = (scores[d - 3] - scores[d]) / 100.0;
        f *= drop > 0.8 ? 1.6 : drop < -0.2 ? 0.95 : 0.95 + (drop + 0.2) * 0.65;
    }
    return f;
}

/* One root search to depth d, with a window around prev, the score of the
 * depth before. *first gets the best move as far as the search came. */
static int search_root(Search *S, int d, int prev, Move *first)
{
    int s;
    if (opt_aspiration && d >= 4 && prev > -MATE_BOUND && prev < MATE_BOUND) {
        int w = opt_asp_window, lo = prev - w, hi = prev + w;
        for (;;) {
            s = search(S, &S->root, lo, hi, d, 0, 0, 0);
            if (S->pvlen[0] > 0)
                *first = S->pv[0][0];
            if (S->stop)
                break;
            if (s <= lo)
                lo = s - w > -INF ? s - w : -INF;
            else if (s >= hi)
                hi = s + w < INF ? s + w : INF;
            else
                break;
            w *= 2;
            if (w > 1000)
                lo = -INF, hi = INF;
        }
    } else {
        s = search(S, &S->root, -INF, INF, d, 0, 0, 0);
        if (S->pvlen[0] > 0)
            *first = S->pv[0][0];
    }
    return s;
}

static void keep_line(const Search *S, Line *l, int d, int score)
{
    l->score = score;
    l->depth = d;
    l->len = S->pvlen[0];
    memcpy(l->pv, S->pv[0], (size_t)l->len * sizeof(Move));
}

/* MultiPV: S->found has the best move at depth d. Search the other lines, each
 * without the root moves of those before it, and put the best line into
 * S->found. After a stop the missing lines come from an earlier depth. */
static void other_lines(Search *S, int d)
{
    Line old[MAX_MOVES], *l = S->lines;
    int nold = S->nlines, k = 1;
    memcpy(old, l, (size_t)nold * sizeof *old);
    keep_line(S, &l[0], d, S->found.score);
    for (; k < S->multi; k++) {
        int o = 0;
        S->nskip = k;
        while (o < nold && is_skipped(S, old[o].pv[0]))
            o++;
        S->hint = o < nold ? old[o].pv[0] : 0;
        Move first;
        int s = search_root(S, d, o < nold ? old[o].score : MATE, &first);
        if (S->stop)
            break;
        assert(S->pvlen[0] > 0 && !is_skipped(S, S->pv[0][0]));
        keep_line(S, &l[k], d, s);
        /* a later line can score higher, because the search is not exact */
        for (int i = k; i > 0 && l[i].score > l[i - 1].score; i--) {
            Line x = l[i];
            l[i] = l[i - 1];
            l[i - 1] = x;
        }
    }
    S->nskip = k;
    for (int o = 0; o < nold && S->nskip < S->multi; o++)
        if (!is_skipped(S, old[o].pv[0]))
            l[S->nskip++] = old[o];
    S->nlines = S->nskip;
    S->nskip = 0;
    S->found = (SearchResult){l[0].pv[0], l[0].score, l[0].depth, 0};
    S->found_len = l[0].len;
    memcpy(S->found_pv, l[0].pv, (size_t)l[0].len * sizeof(Move));
}

/* Iterative deepening from S->root, the whole work of one thread. */
static void deepen(Search *S, int only_move, int print)
{
    int prev = 0, stable = 0, scores[MAX_PLY];
    Move partial = 0;
    assert(S->nkeys > 0 && S->keys[S->nkeys - 1] == S->root.rkey);
    for (int d = 1; d <= S->max_depth; d++) {
        if (S->id && d > 1 && d < S->max_depth && skips(S->id, d))
            continue;
        S->root_depth = d;
        uint64_t start = S->nodes;
        Move was = S->found.best;
        partial = 0;
        memset(S->root_nodes, 0, sizeof S->root_nodes);
        int s = search_root(S, d, prev, &partial);
        uint64_t first_line = S->nodes - start;   /* the time plan is for one line */
        if (S->stop && (d > 1 || S->id)) {
            /* main thread only: a helper's choice goes by its finished depth. With
             * MultiPV the answer stays the first move of the first line. */
            if (opt_partial && !S->id && S->multi == 1 && partial && partial != S->found.best) {
                S->found.best = S->found_pv[0] = partial;
                S->found_len = 1;
            }
            break;
        }
        assert(!S->id || !S->stop);   /* a helper's result is a finished depth */
        S->found.score = s;
        S->found.depth = S->stop ? 0 : d;   /* 0: depth 1 was cut short */
        if (S->pvlen[0] > 0) {
            S->found.best = S->pv[0][0];
            S->found_len = S->pvlen[0];
            memcpy(S->found_pv, S->pv[0], (size_t)S->found_len * sizeof(Move));
        }
        if (S->multi > 1 && !S->stop && S->pvlen[0] > 0)
            other_lines(S, d);
        prev = s = S->found.score;
        assert(S->keys[S->nkeys - 1] == S->root.rkey);   /* every line took its keys back */
        if (S->id)
            continue;
        stable = d > 1 && S->found.best == was ? stable + 1 : 0;   /* at depth 1 was is a stand-in */
        scores[d] = s;
        double dt = elapsed(S, S->nodes + S->others);
        if (print && S->found.depth)   /* a depth 1 cut short has no real score */
            print_info(S, S->nodes + S->others, dt);
        if (S->stop)
            break;
        if (S->use_time && dt >= S->soft * opt_time_next / 100 *
            (S->clock ? time_scale(S, first_line, stable, scores, d) : 1))
            break;
        if (only_move && S->use_time)
            break;
    }
}

static void *helper(void *arg)
{
    Search *S = arg;
    deepen(S, 0, 0);
    return NULL;
}

/* Lazy SMP: every helper searches the same position on its own, and what one
 * finds reaches the others through the hash table. The threads start anew for
 * every search, which costs far less than a millisecond. */
static int start_helpers(pthread_t *th)
{
    Search *M = &main_thread;
    pthread_attr_t attr;
    int n = 1;
    atomic_store(&helpers.stop, 0);
    atomic_store(&helpers.nodes, 0);
    if (nthreads == 1 || pthread_attr_init(&attr))
        return n;
    pthread_attr_setstacksize(&attr, SEARCH_STACK);
    for (; n < nthreads; n++) {
        Search *S = threads[n];
        S->nodes = S->others = 0;
        S->node_limit = M->node_limit;
        S->stop = 0;
        S->root = M->root;
        S->max_depth = M->max_depth;
        S->multi = M->multi;
        S->nlines = S->nskip = 0;
        S->found = (SearchResult){0, 0, 0, 0};
        S->found_len = 0;
        S->nkeys = M->nkeys;
        S->nroot = M->nroot;
        memcpy(S->keys, M->keys, (size_t)M->nkeys * sizeof M->keys[0]);
        memcpy(S->cds, M->cds, (size_t)M->nkeys * sizeof M->cds[0]);
        S->pcto[0] = -1;
        if (pthread_create(&th[n], &attr, helper, S)) {
            /* go on with those that run */
            printf("info string only %d of %d threads started\n", n, nthreads);
            break;
        }
    }
    pthread_attr_destroy(&attr);
    return n;
}

SearchResult search_run(const Pos *hist, int n, const Limits *lim, int print)
{
    Search *S = &main_thread;
    const Pos *root = &hist[n];
    SearchResult r = {0, 0, 0, 0};
    S->nodes = S->others = 0;
    S->stop = 0;
    tt_gen++;   /* no helper runs yet */
    S->node_limit = lim->nodes;
    S->t0 = now_s();
    S->use_time = S->clock = 0;
    S->asked = lim->stopped;
    S->go_id = lim->id;
    int t = root->side == WHITE ? lim->wtime : lim->btime;
    int inc = root->side == WHITE ? lim->winc : lim->binc;
    if (t < 0) {   /* only the other side's clock was sent: use it */
        t = root->side == WHITE ? lim->btime : lim->wtime;
        inc = root->side == WHITE ? lim->binc : lim->winc;
    }
    if (lim->movetime > 0) {
        S->use_time = 1;
        S->soft = S->hard = lim->movetime / 1000.0;
    } else if (!lim->infinite && (t >= 0 || (!lim->depth && !lim->nodes))) {
        if (t < 0)
            t = 30 * DEFAULT_MOVETIME;
        /* a first time plan; M7 spends more around moves 8-13 */
        int mtg = lim->movestogo > 0 ? lim->movestogo : opt_time_moves;
        double soft = (t / (double)mtg + inc * 0.75) / 1000.0;
        if (root->countdown >= 1 && root->countdown <= 10)
            soft *= 1 + opt_time_drop / 100.0;
        if (root->countdown >= 12)
            soft *= 1 + opt_time_early / 100.0;
        double hard = soft * opt_time_hard;
        double cap = (t - 50) / 1000.0 * 0.5;
        if (hard > cap)
            hard = cap;
        if (hard < 0.005)
            hard = 0.005;
        if (soft > hard)
            soft = hard;
        S->use_time = S->clock = 1;
        S->soft = soft;
        S->hard = hard;
    }

    /* repetition history: the game since the last irreversible move */
    int first = n - root->halfmove;
    if (first < 0)
        first = 0;
    S->nkeys = 0;
    for (int i = first; i <= n; i++) {
        S->cds[S->nkeys] = hist[i].countdown;
        S->keys[S->nkeys++] = hist[i].rkey;
    }
    S->nroot = S->nkeys;

    Move ml[MAX_MOVES];
    int nm = gen_search(root, ml);
    if (!nm || root->result != RES_NONE)
        return r;
    S->root = *root;
    S->max_depth = lim->depth > 0 && lim->depth < MAX_PLY - 1 ? lim->depth : MAX_PLY - 2;
    S->pcto[0] = -1;
    S->found = (SearchResult){ml[0], 0, 0, 0};
    S->found_len = 0;
    /* bench, symtest and datagen do not print and always search one line */
    S->multi = !print ? 1 : opt_multi_pv < nm ? opt_multi_pv : nm;
    S->nlines = S->nskip = 0;
    pthread_t th[SEARCH_MAX_THREADS];
    int running = start_helpers(th);
    deepen(S, nm == 1, print);
    atomic_store(&helpers.stop, 1);
    const Search *from = S;
    uint64_t nodes = S->nodes;
    for (int i = 1; i < running; i++) {
        pthread_join(th[i], NULL);
        const Search *h = threads[i];
        nodes += h->nodes;
        /* a helper may have finished a depth the main thread did not; it does
         * not replace a win by mate with a lower score */
        if (full_depth(h) > from->found.depth &&
            (from->found.score <= MATE_BOUND || h->found.score >= from->found.score))
            from = h;
    }
    double dt = elapsed(S, nodes);
    if (print && from != S)
        print_info(from, nodes, dt);
    if (print) {   /* the total, also of an iteration cut short */
        flockfile(stdout);
        printf("info nodes %llu time %d\n", (unsigned long long)nodes, (int)(dt * 1000));
        fflush(stdout);
        funlockfile(stdout);
    }
    r = from->found;
    r.nodes = nodes;
    return r;
}

/* The reference of tests/test_exact.py: plain minimax over every legal move
 * down to depth 0, then the engine's own quiescence search with an open
 * window. No TT, no bounds, no move order. */
static int plain(Search *S, const Pos *p, int depth, int ply)
{
    if (p->result != RES_NONE)
        return terminal_score(p, ply);
    if (depth <= 0)
        return qsearch(S, p, -INF, INF, ply, 1);
    Move ml[MAX_MOVES];
    int n = gen_search(p, ml), best = -INF;
    if (!n)
        return p->checkers ? -MATE + ply : 0;
    if (p->halfmove >= 100)
        return 0;
    for (int i = 0; i < n; i++) {
        Pos c;
        pos_make(p, ml[i], &c);
        int s = -plain(S, &c, depth - 1, ply + 1);
        best = s > best ? s : best;
    }
    return best;
}

/* With everything off that may change a score (pruning, reductions,
 * extensions) alpha-beta, the hash table and the aspiration window must give
 * the score of plain minimax. Only for a root before the drop, where the
 * countdown in the key keeps entries of other plies apart. */
int search_exact(const Pos *p, int depth, int *want)
{
    int *off[] = {&opt_null, &opt_rfp, &opt_futility, &opt_lmp, &opt_lmr, &opt_see_prune,
                  &opt_delta, &opt_iir, &opt_singular, &opt_hist_prune, &opt_probcut,
                  &opt_razor, &opt_check_ext, &opt_qs_corr, &opt_qs_tt_stand};
    enum { N = sizeof off / sizeof off[0] };
    int was[N];
    for (int i = 0; i < N; i++)
        was[i] = *off[i], *off[i] = 0;
    Limits lim = {.depth = depth, .wtime = -1, .btime = -1};
    search_clear();
    int got = search_run(p, 0, &lim, 0).score;
    search_clear();
    *want = plain(&main_thread, p, depth, 0);
    search_clear();
    for (int i = 0; i < N; i++)
        *off[i] = was[i];
    return got;
}
