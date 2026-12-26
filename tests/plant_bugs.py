"""tests/plant_bugs.py -- prove each suite fails on a planted bug (gate 4.7).

    python3 tests/plant_bugs.py SCRATCH_DIR [TEXT]   # ~10 min on an 18-core M5 Pro

With TEXT only the bugs whose name contains it run.

First a control run: the unmodified source, built the same way, must pass
every suite, or a suite that fails for an unrelated reason would score
every bug as caught. Then for every bug below: copy src/ and the Makefile
and the net into SCRATCH_DIR/<bug>, apply the one-line change, build release and debug
there, and run the suites against those binaries. A suite that hangs past
its timeout counts as catching the bug. The table it prints goes into
docs/testing.md. A bug that no suite catches is a gap to close, not a
pass. Nothing in the repository is modified.
"""

import os
import re
import shutil
import subprocess
import sys
import time

from engine import HAND, ROOT

PY = sys.executable
T = os.path.join(ROOT, "tests")
NET = re.search(r"^NET\s*:=\s*(\S+)", open(os.path.join(ROOT, "Makefile")).read(), re.M)[1]

# (name, file, old, new): old must occur exactly once in the file
BUGS = [
    ("promotion stays on rank 8/1 after the drop", "movegen.c",
     "    if (!dropped)\n", "    if (1)\n"),
    ("knights may land on dropped squares", "movegen.c",
     "KNIGHT_ATT[s] & target", "KNIGHT_ATT[s] & ~own & checkmask"),
    ("no promotion in place", "movegen.c",
     "    if (pos_in_place(p, p->side) && p->result == RES_NONE)\n", "    if (0)\n"),
    ("the other pieces may move after a promotion in place", "movegen.c",
     "            while (n < end)\n                ml[n++] |= MAKE_IN_PLACE(s, PIECES[i]);\n",
     "            while (n < end)\n                ml[n++] |= MAKE_IN_PLACE(s, PIECES[i]);\n"
     "            Move o[MAX_MOVES];\n            int k = gen(p, o, kind);\n"
     "            for (int j = 0; j < k && n < MAX_MOVES; j++)\n"
     "                ml[n++] = o[j] | MAKE_IN_PLACE(s, PIECES[i]);\n"),
    ("a promotion in place leaves the own king in check", "movegen.c",
     "if (!kbb || !(pos_attackers(p, lsb(kbb), them, occ) & ~tb))", "if (1)"),
    ("has_legal forgets the promotion in place", "movegen.c",
     "if (moves_from(p, ml, s, QUEEN, ALL) || moves_from(p, ml, s, KNIGHT, ALL))", "if (0)"),
    ("a king taken by a new piece does not end the game", "position.c",
     "if (taken == them * 6 + KING) {", "if (0) {"),
    ("the hash move loses its promotion in place", "search.c",
     "#define TT_MOVE(e) ((Move)(e).move | (Move)(e).in_place << 16)", "#define TT_MOVE(e) ((Move)(e).move)"),
    ("a king that a new queen can take is not seen as in danger", "search.c",
     "    if (__builtin_expect(!b, 1))\n        return 0;\n", "    if (1)\n        return 0;\n"),
    ("rank-7 pawn may step onto the rim", "movegen.c",
     "(bmask >> one & 1) && !(all >> one & 1)", "!(all >> one & 1)"),
    ("no double step after the drop", "movegen.c",
     "if ((start >> s & 1) && (bmask >> two & 1)",
     "if ((start >> s & 1) && p->countdown && (bmask >> two & 1)"),
    ("pinned bishop/queen moves off the pin line", "movegen.c",
     "Bitboard t = bishop_att(s, all) & target;\n        if (pinned >> s & 1)\n"
     "            t &= LINE[ksq][s];\n",
     "Bitboard t = bishop_att(s, all) & target;\n"),
    ("double check allows non-king moves", "movegen.c",
     "        if (more_than_one(p->checkers))\n            return n;\n", ""),
    ("board mask applied on Black's 12th move (rule 8)", "position.h",
     "return p->countdown ? ~0ULL : INNER;", "return p->countdown > 1 ? ~0ULL : INNER;"),
    ("floor drops one ply early", "position.c",
     "        if (!n->countdown)\n            k ^= apply_drop(n);",
     "        if (n->countdown <= 1)\n            k ^= apply_drop(n);"),
    ("the key keeps the castling rights at the drop", "position.c",
     "uint64_t k = Z_CASTLE[p->castling] ^ Z_CASTLE[0];", "uint64_t k = 0;"),
    ("one fallen king is not a loss", "position.c",
     "    if (!w || !b) {\n        p->result", "    if (!w && !b) {\n        p->result"),
    ("no e.p. across the drop", "position.c",
     "if (!((pos_board_mask(p) >> e) & 1))", "if (!p->countdown)"),
    ("rook captured at home keeps its castling right", "position.c",
     "(CASTLE_CLEAR[from] | CASTLE_CLEAR[to])", "(CASTLE_CLEAR[from])"),
    ("incremental key misses the castling change", "position.c",
     "    k ^= Z_CASTLE[n->castling];\n", ""),
    ("raw e.p. square kept (key and FEN)", "position.c",
     "ep_capture_legal(n, (from + to) / 2))", "1)"),
    ("countdown missing from the TT key", "position.h",
     "return p->rkey ^ Z_COUNT[p->countdown];", "return p->rkey;"),
    ("stalemate scored as a loss", "position.c",
     "    *term = TERM_STALEMATE;\n    return RES_DRAW;",
     "    *term = TERM_STALEMATE;\n    return p->side == WHITE ? RES_BLACK : RES_WHITE;"),
    ("threefold counted at two", "position.c", "reps >= 3", "reps >= 2"),
    ("search: quiescence does not know the 50-move rule", "search.c",
     "        return terminal_score(p, ply);\n    if (p->halfmove >= 100)\n        return fifty_score(p, ply);\n    if (dead_draw(p))",
     "        return terminal_score(p, ply);\n    if (dead_draw(p))"),
    ("search: the 50-move rule beats mate", "search.c",
     "return p->checkers && !has_legal(p) ? -MATE + ply : 0;", "return 0;"),
    ("search: a king that falls with our move is mate 0", "search.c",
     "-(MATE + score + 1) / 2", "-(MATE + score) / 2"),
    ("options: TunedEval keeps the old hash table", "search.c",
     "if (OPTS[i].var == &opt_tuned_eval && v != opt_tuned_eval)", "if (0)"),
    ("50-move rule one ply late", "position.c", "p->halfmove >= 100", "p->halfmove >= 101"),
    ("FEN with the side not to move in check accepted", "position.c",
     "if (ok && pos_attackers(p, lsb(ok), p->side, p->all))", "if (0)"),
    ("FEN material limit removed (move-list overflow)", "position.c",
     "        if (extra > 8)\n", "        if (0)\n"),
    ("FEN e.p. square not checked", "position.c",
     "        else if ((ep >> 3) != (p->side == WHITE ? 5 : 2) ||\n"
     "            p->board[ep] != EMPTY || p->board[ep + up] != EMPTY ||\n"
     "            p->board[ep - up] != them * 6 + PAWN)\n", "        else if (0)\n"),
    ("FEN pawn on rank 1/8 accepted", "position.c",
     "        if (b[PAWN] & (RANK_BB(0) | RANK_BB(7)))\n", "        if (0)\n"),
    ("perft depth not capped", "uci.c",
     "d < 0 || d > MAX_DEPTH", "d < 0"),
    ("eval: pawn advance counted from White's side for Black too", "eval.c",
     "r = c == WHITE ? sq >> 3 : 7 - (sq >> 3);", "r = sq >> 3;"),
    ("gen_noisy leaves out quiet promotions", "movegen.c", "t &= opp | pmask;", "t &= opp;"),
    ("has_legal counts a pawn that is pinned", "movegen.c",
     "p->pcs[us][PAWN] & free;", "p->pcs[us][PAWN];"),
    ("has_legal lets the king step into check", "movegen.c",
     "if (!pos_attackers(p, pop_lsb(&t), them, p->all ^ kbb))", "if (pop_lsb(&t) >= 0)"),
    ("search: the side whose king fell is scored as the winner", "search.c",
     "return winner == p->side ? MATE - ply : -MATE + ply;",
     "return winner == p->side ? -MATE + ply : MATE - ply;"),
    ("search: both kings falling scored as a loss", "search.c",
     "    if (p->result == RES_DRAW)\n        return 0;",
     "    if (p->result == RES_DRAW)\n        return -MATE + ply;"),
    ("qsearch: mate scored as a draw", "search.c",
     "        if (!n)\n            return p->checkers ? -MATE + ply : 0;\n    } else",
     "        if (!n)\n            return 0;\n    } else"),
    ("qsearch: stalemate ignored when the eval is above beta", "search.c",
     "return has_legal(p) ? best : 0;", "return best;"),
    ("qsearch: stalemate ignored without captures", "search.c",
     "if (!n && !has_legal(p))", "if (0)"),
    ("see_ge: no x-ray behind a rook", "search.c",
     "            att |= rook_att(to, occ) & line;", "            (void)line;"),
    ("see_ge: an even exchange counts as lost", "search.c", "if (bal < res)", "if (bal <= res)"),
    ("search: quiet checks cut with the other quiet moves", "search.c",
     "IN_PLACE(ml[i]) || quiet_checks(p, c, ml[i])", "IN_PLACE(ml[i])"),
    ("search: discovered checks not seen before the move", "search.c",
     " || ((c->movers >> from & 1) &&", " || (0 &&"),
    ("search: a pinned-looking piece always counts as a check", "search.c",
     " && !(LINE[c->ksq][from] >> to & 1));", ");"),
    ("search: the quiet moves come before the captures", "search.c",
     "#define QUIETS_FROM 8500000", "#define QUIETS_FROM 99000000"),
    ("search: the hash move is searched twice", "search.c",
     "        if (ml[i] == m) {\n            ml[i] = ml[n - 1];", "        if (0) {\n            ml[i] = ml[n - 1];"),
    ("search: quiet moves score without the reply history", "search.c",
     "+ c0[at] + c1[at];", "+ c0[at];"),
    ("threads: no helper starts", "search.c",
     "for (; n < nthreads; n++) {", "for (; 0;) {"),
    ("threads: the helpers share the main thread's net sums", "search.c",
     "int v = eval(p, &S->nn, ply);", "int v = eval(p, &main_thread.nn, ply);"),
    ("threads: the node limit counts the main thread only", "search.c",
     "S->nodes + S->others >= S->node_limit", "S->nodes >= S->node_limit"),
    ("threads: the helpers do not stop", "search.c",
     "    atomic_store(&helpers.stop, 1);\n", ""),
    ("threads: the helpers know no game before the root", "search.c",
     "S->nkeys = M->nkeys;", "S->nkeys = 0;"),
    ("threads: a helper's unfinished depth counts", "search.c",
     "if (S->stop && (d > 1 || S->id))", "if (S->stop && !S->id && d > 1)"),
    ("gen_quiet leaves out castling", "movegen.c",
     "if (kind != NOISY && p->castling", "if (kind == ALL && p->castling"),
    ("gen_quiet gives promotions too", "movegen.c",
     "t &= ~(opp | pmask);", "t &= ~opp;"),
    ("search: stalemate scored as a loss", "search.c",
     "    } else if (!ttm && !has_legal(p)) {\n        return 0;",
     "    } else if (!ttm && !has_legal(p)) {\n        return -MATE + ply;"),
    ("data: the result is White's for both sides", "datagen.c",
     "(result == RES_WHITE) == (side == WHITE) ? 2 : 0", "result == RES_WHITE ? 2 : 0"),
    ("data: the check flag is never set", "data.c",
     " | (p->checkers != 0) << 7", ""),
    ("data: bare kings play on", "datagen.c",
     "return popcount(p->all) <= 3;", "return 0;"),
    ("data: the hash survives into the next game", "datagen.c",
     "    search_clear();\n    for (;;) {", "    for (;;) {"),
    ("data: decided counts plies of either side", "datagen.c",
     "run = sign && run * sign > 0 ? run + sign : sign;", "run = sign ? run + (run < 0 ? -1 : 1) : 0;"),
    ("data: decided before the drop too", "datagen.c",
     "n >= opening && !pos[n].countdown", "n >= opening"),
    ("data: a decided game goes to the side to move", "datagen.c",
     "*result = run > 0 ? RES_WHITE : RES_BLACK;", "*result = pos[n].side == WHITE ? RES_WHITE : RES_BLACK;"),
    ("data: no decided game goes on to its end", "datagen.c",
     "% FULL_GAMES == 0)", "% FULL_GAMES == 9)"),
    ("data: scored openings leave the hash behind", "datagen.c",
     "if (n == opening && openings)\n                search_clear();", "(void)0;"),
    ("data: the capture flag looks at the random move", "datagen.c",
     "noisy(&pos[n], s.best) ?", "noisy(&pos[n], r->move) ?"),
    ("data: the tuner uses scored openings", "../tools/texel.c",
     "r.depth == 0 || r.extra & REC_RANDOM", "r.depth == 0"),
    ("data: the trace of the tempo has one sign", "eval.c",
     "TRACE(w->tempo[0], t * cd);", "TRACE(w->tempo[0], cd);"),
    ("data: the trace of lost material ignores the count", "eval.c",
     "TRACE(w->lost[1][pt], sign * n * (TAPER - cd));", "TRACE(w->lost[1][pt], n ? sign * (TAPER - cd) : 0);"),
    ("net: a piece that left stays in the kept sum", "nnue.c", "ns += old != EMPTY;", "ns += 0;"),
    ("net: the fourth piece taken away is forgotten", "nnue.c", "(VEC(s2, i) + VEC(s3, i))", "VEC(s2, i)"),
    ("net: a captured piece stays in the kept sum", "nnue.c",
     "*x = from[dst] == EMPTY ? zeros : row(H, &r, from[dst], dst);", "*x = zeros;"),
    ("net: the countdown row is missing after the drop", "nnue.c",
     "memcpy(st->cache[c][b][m].v, count_row, (size_t)net_h * sizeof *count_row);", ";"),
    ("net: the mirrored view shares the cached sum", "nnue.c",
     "[w.bucket][w.orient & 1]", "[w.bucket][0]"),
    ("net: the mirrored view uses the parent's sum", "nnue.c",
     "int view = w.bucket * 2 + (w.orient & 1);", "int view = w.bucket * 2;"),
    ("net: a move into another king bucket uses the parent's sum", "nnue.c",
     "near->view[c] == view && move", "move"),
    ("net: the score table forgets the countdown", "nnue.c",
     "uint64_t key = pos_tt_key(p);", "uint64_t key = p->rkey;"),
    ("net: the score table survives a new net", "nnue.c",
     "        atomic_store_explicit(&nnue_kept[i], 0, memory_order_relaxed);\n", "        ;\n"),
    ("net: the parents' sums survive a new net", "nnue.c",
     "        memset(st->slots[i].board, EMPTY, 64);\n        st->slots[i].view[0] = st->slots[i].view[1] = -1;\n", ""),
    ("net: sums that overflow 32 bits are accepted", "nnue.c",
     "if (most[i] > INT32_MAX)", "if (0)"),
    ("net: the second-layer bias is left out of the range check", "nnue.c",
     "most[i] += llabs((long long)s->b2[i]);", ""),
    ("net: the last-layer bias is left out of the range check", "nnue.c",
     "most[NN_L2] += llabs((long long)s->b3);", ""),
    ("net: the piece sums are checked for 30 pieces", "nnue.c", "most * 32 + row", "most * 30 + row"),
    ("net: negative weights are left out of the range check", "nnue.c",
     "int w = abs(ft[(size_t)f * H + i]);", "int w = ft[(size_t)f * H + i];"),
    ("net: a bias that wraps around is accepted", "nnue.c", "ok &= v >= -32767 && v <= 32767;", ""),
    ("net: no cap on the score", "nnue.c",
     "    int64_t v = (int64_t)s3 * scale / ((int64_t)NN_QH * NN_QC);\n"
     "    return (int)(v > NN_MAX_SCORE ? NN_MAX_SCORE : v < -NN_MAX_SCORE ? -NN_MAX_SCORE : v);",
     "    int64_t v = (int64_t)s3 * scale / ((int64_t)NN_QH * NN_QC);\n    return (int)v;"),
    ("net: the largest biases wrap around", "nnue.c",
     "s->b1[i] = s->b1[i] > 1 << 30 ? 1 << 30 : s->b1[i] < -(1 << 30) ? -(1 << 30) : s->b1[i];", ";"),
    ("net: the countdown is not an input", "nnue.c",
     "const int16_t *cd = count_row + p->countdown * H;", "const int16_t *cd = count_row;"),
    ("net: king buckets of the full board after the drop", "nnue.c",
     "nn_king_bucket(ksq ^ o, p->countdown == 0)", "nn_king_bucket(ksq ^ o, 0)"),
    ("net: White's half first for both sides", "nnue.c",
     "    const NNSlot *s = sums(H, p, st, ply);\n",
     "    const NNSlot *s = sums(H, p, st, ply);\n    NNSlot turned = *s;\n"
     "    if (p->side != WHITE) {\n        memcpy(turned.v[0], s->v[1], sizeof turned.v[0]);\n"
     "        memcpy(turned.v[1], s->v[0], sizeof turned.v[1]);\n        s = &turned;\n    }\n"),
    ("net: a doomed king is left to the net", "eval.c",
     "p->countdown <= 3 &&", "p->countdown <= 0 &&"),
    ("net: the cached sums survive a new net", "nnue.c",
     "    memset(st->cache, 0, sizeof st->cache);  /* sum 0 for an empty board */\n", ""),
    ("net: the hash table survives a new net", "uci.c",
     "        search_clear();   /* what it stored came from the other eval */\n", ""),
    ("net: a damaged file is accepted", "nnue.c", "if (hash != h.hash)", "if (0)"),
    ("training data: copied games kept", "../tools/nnuedata.c",
     "if (seen[i] == key)\n            return 0;", "if (seen[i] == key)\n            return 1;"),
    ("training data: copies told by the opening moves", "../tools/nnuedata.c",
     "start = key = position_key(&rec[end]);",
     "start = position_key(&rec[end]), key = mix(start, rec[i].move);"),
    ("training data: the same start on both sides of the split", "../tools/nnuedata.c",
     "mix(start, 7) % VAL_GAMES", "mix(key, 7) % VAL_GAMES"),
    ("training data: positions in check kept", "../tools/nnuedata.c",
     "    if (REC_CHECK(r))\n", "    if (0)\n"),
    ("training data: White's half first for both sides", "../tools/nnuedata.c",
     "int c = half ? !s->side : s->side;", "int c = half;"),
    ("training data: scored openings use the result", "../tools/nnuedata.c",
     "s->score_only ? 1.0f : ", ""),
    ("training data: opening positions used again", "../tools/nnuedata.c",
     "kind = N_REPEAT;", "(void)kind;"),
    ("training data: the random move decides what is noisy", "../tools/nnuedata.c",
     "    if (r->extra & REC_RANDOM)   /* the move is not the search's */\n"
     "        return (r->extra & REC_NOISY) != 0;\n", ""),
    ("training data: the opening is part of the game", "../tools/nnuedata.c",
     "if (!rec[end].depth || rec[end].extra & REC_RANDOM)", "if (!rec[end].depth)"),
    ("training data: the two blend weights swapped", "../tools/nnuedata.c",
     "s->countdown > s->depth ? far : reach", "s->countdown > s->depth ? reach : far"),
    ('mate score leaves the TT without the ply', "search.c",
     'return s > MATE_BOUND ? s - ply : s < -MATE_BOUND ? s + ply : s;',
     'return s;'),
    ('an upper bound cuts without a look at alpha', "search.c",
     '(tt_bound == BOUND_UPPER && tt_score <= alpha))) {',
     'tt_bound == BOUND_UPPER)) {'),
    ('a TT entry one ply too shallow cuts', "search.c",
     'tt_depth >= depth &&\n            (tt_bound == BOUND_EXACT',
     'tt_depth >= depth - 1 &&\n            (tt_bound == BOUND_EXACT'),
    ('a fail low is stored as exact', "search.c",
     'int bound = best >= beta ? BOUND_LOWER : alpha > old_alpha ? BOUND_EXACT : BOUND_UPPER;',
     'int bound = best >= beta ? BOUND_LOWER : BOUND_EXACT;'),
    ('one earlier occurrence is a draw also before the drop', "search.c",
     'if ((S->cds[i] == p->countdown && (!opt_rep_root || i >= S->nroot - 1)) || ++seen >= 2)',
     'if (1)'),
    ('RepRoot counts the game before the root like the search', "search.c",
     '(!opt_rep_root || i >= S->nroot - 1)',
     '(!opt_rep_root || i >= 0)'),
    ('the search knows no game before the root', "search.c",
     'for (int i = first; i <= n; i++) {\n        S->cds',
     'for (int i = n; i <= n; i++) {\n        S->cds'),
    ('null move without a piece (zugzwang)', "search.c",
     'peval >= beta && has_non_pawn(p) &&',
     'peval >= beta &&'),
    ('increments of the two sides swapped', "search.c",
     'int inc = root->side == WHITE ? lim->winc : lim->binc;',
     'int inc = root->side == WHITE ? lim->binc : lim->winc;'),
    ('a clock gets a tenth of its time', "search.c",
     'double soft = (t / (double)mtg + inc * 0.75) / 1000.0;',
     'double soft = (t / (double)mtg + inc * 0.75) / 10000.0;'),
    ('movestogo is ignored', "search.c",
     'int mtg = lim->movestogo > 0 ? lim->movestogo : opt_time_moves;',
     'int mtg = opt_time_moves;'),
    ('aspiration: a fail low is taken as the score', "search.c",
     'if (s <= lo)\n                lo',
     'if (s < -INF)\n                lo'),
    ('mate in N printed as plies', "search.c",
     'printf("mate %d", (MATE - score + 1) / 2);',
     'printf("mate %d", MATE - score);'),
    ('the PV line is copied from the wrong place', "search.c",
     'memcpy(&S->pv[ply][ply + 1], &S->pv[ply + 1][ply + 1],',
     'memcpy(&S->pv[ply][ply + 1], &S->pv[ply + 1][ply],'),
    ('uci: winc and binc swapped', "uci.c",
     'else if (!strcmp(t, "winc")) lim.winc',
     'else if (!strcmp(t, "binc")) lim.winc'),
    ('ProbCut (off by default) leaves its key in the history', "search.c",
     's = -search(S, &c, -rbeta, -rbeta + 1, depth - 4, ply + 1, 0, !cut);\n                S->nkeys--;',
     's = -search(S, &c, -rbeta, -rbeta + 1, depth - 4, ply + 1, 0, !cut);\n'),
    ('no repetition in the tree', "search.c",
     'if (ply && (is_repetition(S, p) || dead_draw(p)))',
     'if (ply && dead_draw(p))'),
    ('no 50-move rule in the tree', "search.c",
     '    if (p->halfmove >= 100)\n        return fifty_score(p, ply);\n    if (depth <= 0)',
     '    if (depth <= 0)'),
    ('MultiPV: a line does not leave out the moves of the others', "search.c",
     'if (m == excluded || (part && is_skipped(S, m)))',
     'if (m == excluded)'),
    ('MultiPV: the second line goes into the hash table as the root', "search.c",
     'if (excluded || part)\n        return best;',
     'if (excluded)\n        return best;'),
    ('MultiPV: the lines are not sorted', "search.c",
     'i > 0 && l[i].score > l[i - 1].score; i--',
     '0 && i; i--'),
    ('MultiPV: a stopped search answers with a move of an unfinished depth', "search.c",
     'if (opt_partial && !S->id && S->multi == 1 &&',
     'if (opt_partial && !S->id &&'),
    ('MultiPV: a helper answers with lines of an older depth', "search.c",
     'if (full_depth(h) > from->found.depth',
     'if (h->found.depth > from->found.depth'),
    ('MultiPV: the time plan counts the nodes of all lines', "search.c",
     'time_scale(S, first_line, stable',
     'time_scale(S, S->nodes - start, stable'),
    ('ContHist4 (off by default) is left out of one of the two scoring loops', "search.c",
     'v += c4[at] + ph[at];', 'v += ph[at];'),
    ('PawnHist (off by default) is left out of one of the two scoring loops', "search.c",
     'v += c4[at] + ph[at];', 'v += c4[at];'),
    ('WrongBishop (off by default) takes the bishop of the right colour', "search.c",
     'return (((b >> 3) + b + (promo >> 3) + promo) & 1) &&',
     'return !(((b >> 3) + b + (promo >> 3) + promo) & 1) &&'),
    ('WrongBishop (off by default) does not look where the king stands', "search.c",
     '&& (k == promo || (KING_ATT[promo] >> k & 1));', '&& k >= 0;'),
    ('WrongBishop (off by default) forgets the pawn that promotes in place', "search.c",
     '    if (pawns >> promo & 1)\n        return 0;\n', ''),
    ('WrongBishop (off by default) has the promotion ranks swapped', "search.c",
     'int promo = (c == WHITE ? 6 : 1) * 8 + file, b', 'int promo = (c == WHITE ? 1 : 6) * 8 + file, b'),
]

SUITES = ["fen", "perft", "divide", "fuzz", "asserts", "bench", "symmetry", "tactics", "data",
          "net", "threads", "go", "rules", "options"]


def run(cmd, timeout=900, text=None):
    try:
        r = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return -1, f"timeout after {timeout} s"
    return r.returncode, r.stdout + r.stderr


def check(build):
    rel, dbg = os.path.join(build, "trapdoor"), os.path.join(build, "trapdoor-debug")
    res = {}
    res["fen"] = run([PY, f"{T}/test_fen.py", rel])[0] != 0
    res["perft"] = run([PY, f"{T}/test_perft.py", rel])[0] != 0
    res["divide"] = run([PY, f"{T}/test_divide.py", rel])[0] != 0
    res["fuzz"] = run([PY, f"{T}/fuzz.py", rel])[0] != 0
    # an assert aborts the debug build; perftbench makes every leaf
    res["asserts"] = (run([dbg], timeout=300, text=f"bench\n{HAND}\nbench\n")[0] != 0 or
                      run([dbg, "perftbench"], timeout=300)[0] != 0)
    res["bench"] = run([PY, f"{T}/test_bench.py", rel])[0] != 0
    res["symmetry"] = run([PY, f"{T}/test_symmetry.py", rel])[0] != 0
    res["tactics"] = run([PY, f"{T}/test_tactics.py", rel])[0] != 0
    # both builds: the second must write the bytes of the first
    res["data"] = (run([PY, f"{T}/test_datagen.py", rel, dbg])[0] != 0 or
                   run([PY, f"{T}/test_texel.py", rel, os.path.join(build, "texel")])[0] != 0)
    res["data"] = res["data"] or run([PY, f"{T}/test_records.py", rel])[0] != 0
    res["net"] = (run([PY, f"{T}/test_nnue.py", rel, dbg])[0] != 0 or
                  run([PY, f"{T}/test_traindata.py", rel,
                       os.path.join(build, "libnnuedata.so"), os.path.join(build, "relabel")])[0] != 0)
    res["threads"] = run([PY, f"{T}/test_threads.py", rel, dbg,
                          os.path.join(build, "trapdoor-race")])[0] != 0
    res["go"] = run([PY, f"{T}/test_go.py", rel])[0] != 0
    res["rules"] = any(run([PY, f"{T}/{s}", rel])[0] != 0
                       for s in ("test_mate.py", "test_endings.py", "test_exact.py", "test_clock.py"))
    res["options"] = (run([PY, f"{T}/test_options.py", dbg])[0] != 0 or
                      run([PY, f"{T}/test_multipv.py", rel])[0] != 0)
    return res


def build(scratch, tag, plant=None):
    d = os.path.join(scratch, tag)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(os.path.join(ROOT, "src"), os.path.join(d, "src"))
    shutil.copy(os.path.join(ROOT, "Makefile"), d)
    os.makedirs(os.path.join(d, "tools"))
    shutil.copytree(os.path.join(ROOT, "nets"), os.path.join(d, "nets"),
                    ignore=lambda _, names: [n for n in names if n != os.path.basename(NET)])
    for tool in ("texel.c", "nnuedata.c", "relabel.c"):
        shutil.copy(os.path.join(ROOT, "tools", tool), os.path.join(d, "tools"))
    if plant:
        name, fname, old, new = plant
        path = os.path.join(d, "src", fname)
        text = open(path).read()
        if text.count(old) != 1:
            print(f"  plant failed, pattern count {text.count(old)}: {name}")
            sys.exit(2)
        open(path, "w").write(text.replace(old, new))
    rc, out = run(["make", "-s", "-C", d, "release", "debug", "race", "texel", "relabel", "nnuedata"])
    if rc:
        print(f"  build failed: {tag}\n{out}")
        sys.exit(2)
    return os.path.join(d, "build")


def main():
    scratch = os.path.abspath(sys.argv[1])
    os.makedirs(scratch, exist_ok=True)
    bugs = [b for b in BUGS if len(sys.argv) < 3 or sys.argv[2] in b[0]]
    rows = []
    t0 = time.time()
    control = check(build(scratch, "control"))
    if any(control.values()):
        print(f"  control run FAILED (unmodified source): "
              f"{[k for k, v in control.items() if v]}; fix that first")
        sys.exit(2)
    print(f"  control run: every suite passes on the unmodified source ({time.time() - t0:.0f} s)")
    for i, (name, fname, old, new) in enumerate(bugs):
        res = check(build(scratch, f"bug{i:02d}", bugs[i]))
        rows.append((name, res))
        el = time.time() - t0
        eta = el / (i + 1) * (len(bugs) - i - 1)
        caught = ", ".join(s for s in SUITES if res[s]) or "NOTHING"
        print(f"  [{i + 1}/{len(bugs)}, {el:.0f} s, ETA {eta:.0f} s] {name}: {caught}",
              flush=True)
    print()
    print("| Planted bug | " + " | ".join(SUITES) + " |")
    print("|---|" + "---|" * len(SUITES))
    for name, res in rows:
        print(f"| {name} | " + " | ".join("caught" if res[s] else "-" for s in SUITES) + " |")
    missed = [n for n, r in rows if not any(r.values())]
    print(f"\n{len(rows) - len(missed)}/{len(rows)} planted bugs caught"
          + (f"; MISSED: {missed}" if missed else ""))
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    main()
