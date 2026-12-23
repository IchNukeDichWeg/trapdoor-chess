# Audit of the engine and its tools

Date: 22.12.2026. Start commit: `461e3d85cc47b0745b5a061764e75dbe1bbc41e0`; every line number belongs to it. Machine: Apple M5 Pro, macOS 27.2.

Four sectors: B bugs, S speed with the same output, I new ideas for strength, G gaps in tests, tools and docs. Every finding was looked at a second time by someone who had not seen the reasons of the first. CONFIRMED means that it was run and seen, PLAUSIBLE that it was read and no hole was found. A CONFIRMED search idea means that the mechanism is there, not that it gains Elo: no match, no data run and no training was done for this file.

Numbers are marked MEASURED or ESTIMATE. Rates behind the times, from docs/results.md: node clock 12.5 min per 3,000 pairs, real clock 0.8 games/s. Code times are estimates for one session, with the tests.

The commands use these shortcuts. Run them in the project folder:

```bash
NET=nets/v12k200_df2c80e038b1.nnue
node_match()  { python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed2_20k.epd --a-opt EvalFile=$NET --b-opt EvalFile=$NET --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 "$@"; }
clock_match() { python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed2_20k.epd --a-opt EvalFile=$NET --b-opt EvalFile=$NET --clock 5+0.05 --workers $(($(sysctl -n hw.ncpu)/2)) --sprt 0 4 "$@"; }
speed()       { python3 tools/speed.py "$1" "$2" --rounds 12 --opt Hash=64 --opt EvalFile=$NET; }
```

Copy both engines to fixed files before a match or a speed run (B-01).

## Overview, best value for the effort first

| ID | Title | Status | Severity or expected gain | Code | Measuring |
|---|---|---|---|---|---|
| B-01 | a match, a campaign or a data run uses whatever `build/trapdoor` is at that moment | CONFIRMED | high (data), medium (matches) | 45 min | none |
| I-09 | test `PruneGuardCD=2` again, now with the net | CONFIRMED | unknown; solves all tactics | none | 42 min |
| I-03 | openings that are not decided already | CONFIRMED | smaller error bars per game | 30 min | 15 min |
| B-14 | the opening files hold the same position more than once | CONFIRMED | low | 2 min | none |
| I-02 | 3,000 pairs are too few for the gains that are left | CONFIRMED | finds gains of 3 to 6 Elo | 1 min | none itself |
| B-03 | king and minor piece against king scores about 190 cp in place of 0 | CONFIRMED | medium; labels of the next net | 15 min | 12.5 min |
| G-16 | the search depth behind the training records is never checked | CONFIRMED | guards the training data | 30 min | none |
| S-13 | `tools/speed.py` measures the net almost only before the drop | CONFIRMED | makes S-01 to S-14 measurable | 30 min | 1 min |
| G-20 | tools/campaign.py has no test | CONFIRMED | guards every verdict | 40 min | none |
| B-02 | the bench number does not identify an engine, so two engines can end up in one data set or campaign | CONFIRMED | medium | 20 min | none |
| B-08 | a campaign does not notice that its opening file changed, and `gen_openings.py` overwrites one without asking | CONFIRMED | medium | 15 min | none |
| B-07 | `train.py pack` accepts a directory without data and names it as a source | CONFIRMED | medium | 5 min | none |
| B-09 | an M4 campaign started today would compare two identical engines | PLAUSIBLE | medium | 15 min | none |
| B-06 | the SPRT gets stuck on a very one-sided match, and a campaign then files a crashing option as NULL | CONFIRMED | medium | 1.5 h | none |
| G-05 | the planted-bug tool leaves the `threads` suite out of its table | CONFIRMED | wrong table | 2 min | 1 run |
| G-01 | a timed match uses cores - 1 workers, and nothing records which instrument ran | CONFIRMED | records the instrument | 20 min | none |
| G-02 | the campaign runner cannot resume a test | CONFIRMED | hours of match time | 30 min | none |
| G-14 | a move that uses a tenth of its time passes every suite | CONFIRMED | guards the time use | 30 min | none |
| G-13 | no suite checks mate scores, the 50-move rule, repetition in the tree or the PV | CONFIRMED | guards mates and draws | 1.5 h | none |
| G-18 | an option that is on can break without a sign, and options that are off are never run | CONFIRMED | guards all options | 40 min | none |
| G-15 | a wrong bound in the hash table is seen by the bench only | CONFIRMED | guards the hash table | 1 h | none |
| G-19 | the SPRT model, the error margin and the pair order are not tested | CONFIRMED | guards the SPRT | 1 h | none |
| G-07 | `make test` never plays the tactics with a net | CONFIRMED | guards the drop tactics with the net | 30 min | none |
| G-21 | `make test` never compiles the AVX2 code on this Mac | CONFIRMED | guards x86 | 15 min | none |
| B-21 | `train.py` assumes K 400, but the nets in use were trained with 200 | CONFIRMED | low | 5 min | none |
| I-01 | the training target needs one K per phase, not K 200 for everything | CONFIRMED | a better net, size unknown | 1 h | 1 h 50 min |
| S-01 | fewer instructions in the first layer of the net | CONFIRMED | +4.9 % and +5.8 % speed | 2 h | 1 min |
| S-12 | `make pgo` builds an engine that is slow with a net | CONFIRMED | PGO build with a net is 30 to 35 % slower than release | 30 min | 1 min |
| S-11 | the frames of `search` and `qsearch` are larger than 4 kB | CONFIRMED | about +1 % speed | 5 min | 1 min |
| S-08 | `pos_make` divides piece codes by 6 and writes every field twice | CONFIRMED | S-02 to S-09 and S-11 together +2.7 % and +3.4 % | 15 min | 1 min |
| S-07 | `gen_noisy` walks over every pawn | CONFIRMED | see S-08 | 10 min | 1 min |
| S-09 | one slider lookup reads four arrays | CONFIRMED | see S-08 | 10 min | 1 min |
| S-02 | the move that drops the floor computes the whole key again | CONFIRMED | see S-08 | 15 min | 1 min |
| S-04 | quiescence reads the hash table without a prefetch | CONFIRMED | see S-08 | 5 min | 1 min |
| S-05 | the prefetch in `search` fetches the wrong slot for many moves before the drop | CONFIRMED | see S-08 | 2 min | 1 min |
| S-03 | the test for a lost king runs the whole hand-written eval | CONFIRMED | see S-08; only near the drop | 15 min | 1 min |
| B-11 | the 50-move rule is missed at depth 0 and behind a hash hit in check | CONFIRMED | low | 15 min | none |
| B-12 | `score mate 0` when the own king falls with the next move | CONFIRMED | low | 2 min | none |
| I-04 | `BadCaptLast`: captures that lose material after the quiet moves | CONFIRMED | unknown | 20 min | 42 min, 2.1 h |
| I-06 | `QsCorr`: the correction history for the stand-pat score of quiescence | CONFIRMED | unknown | 10 min | 42 min, 2.1 h |
| I-10 | `CorrKing`: a lost king is not an error of the eval | CONFIRMED | small | 10 min | 42 min |
| I-05 | `LMRCapt`: reduce late captures too | CONFIRMED | unknown | 15 min | 42 min |
| I-07 | `TTBucket`: four hash slots per key, and entries from earlier moves go first | CONFIRMED | unknown; full hash tables | 1 h | 1.4 h, 2.1 h |
| I-12 | `ClockEval`: the eval fades as the 50-move clock runs | CONFIRMED | unknown | 10 min | 42 min |
| G-17 | the test of the "doomed king" filter never meets a doomed king | CONFIRMED | guards the packer | 20 min | none |
| B-15 | the same `--seed` gives the same openings in every new data set | CONFIRMED | low; v3 needs another seed | 10 min | none |
| I-13 | fewer data games that the random opening decided | CONFIRMED | better data, size unknown | 45 min | about 11 h |
| I-14 | shared first-layer rows for the king buckets while training | PLAUSIBLE | a better net, size unknown | 30 min | 1 h 50 min |
| I-08 | `MarginPct`: the pruning margins still belong to the hand-written eval | PLAUSIBLE | unknown | 10 min | 42 min per value |
| S-16 | `match.py` starts a thread for every line an engine prints | CONFIRMED | 4 to 5 % more games on the node clock (ESTIMATE) | 20 min | 3 min |
| S-18 | more workers for matches on the real clock | PLAUSIBLE | up to 1.7 x games on the real clock (ESTIMATE) | none | 1 h |
| S-19 | the engine should not compile on Linux with glibc | PLAUSIBLE | needed for any Linux box | 1 min | minutes |
| B-04 | a doomed king scores as a sure loss, but at countdown 2 and 3 it is sometimes a draw or no loss at all | CONFIRMED | medium | 20 min | 12.5 min |
| G-23 | nothing checks that a "doomed" king is really lost | CONFIRMED | guards the drop rule | 30 min | none |
| G-22 | the net writer and the learning rate of train.py are not tested | CONFIRMED | guards the net writer | 40 min | none |
| G-03 | a wrong `--json` path is noticed after the last game | CONFIRMED | games lost | 10 min | none |
| G-04 | a match in a pipe prints a line only every 5 % of its cap | CONFIRMED | visible progress | 10 min | none |
| B-20 | an engine that keeps printing never times out in `match.py` | CONFIRMED | low | 10 min | none |
| B-19 | `Hash` and `RandomSeed` accept any text without an error | CONFIRMED | low | 5 min | none |
| B-24 | switching `TunedEval` keeps the hash table of the other eval | CONFIRMED | low | 5 min | none |
| B-18 | `campaign.py --only` with a wrong name says "all tests done", and `--state` without a folder crashes | CONFIRMED | low | 5 min | none |
| B-25 | `texel --lambda 0,75` fits another target without a word | CONFIRMED | low | 5 min | none |
| B-17 | `play.py --net none` and relative paths fail | CONFIRMED | low | 3 min | none |
| B-23 | more than 4,095 moves are reported as an illegal move | CONFIRMED | low | 5 min | none |
| B-10 | `position fen ...` loses its move list without an error if a tab stands before `moves` or the word is missing | CONFIRMED | low | 15 min | none |
| B-22 | a FEN after 12...a7-a5 or 12...h7-h5 is refused if it still names the e.p. square | CONFIRMED | low | 10 min | none |
| B-16 | `play.py` cannot go on after its engine died | CONFIRMED | low | 20 min | none |
| G-12 | no list of open items, and no frozen engine after m6c | CONFIRMED | the next baseline | 15 min | one build |
| G-06 | no full planted-bug run since there were 27 bugs; now there are 95 | CONFIRMED | proves the suites | 5 min | 40 min or more |
| G-08 | "all options off = the M3 core, node for node" is no longer true | CONFIRMED | text | 5 min | none |
| G-10 | README.md and docs/testing.md are stale in the build, test and training parts | CONFIRMED | text | 20 min | 1 `make test` |
| G-09 | docs/design.md contradicts the code | CONFIRMED | text | 15 min | none |
| G-11 | stale comments and usage lines | CONFIRMED | text | 15 min | none |
| G-24 | terms of the hand-written eval, the greedy player and the option list have no check | CONFIRMED | guards the hand eval | 30 min | none |
| S-23 | `bench` counts 832 MB of clearing in its nps | CONFIRMED | honest nps | 2 min | 2 min |
| S-25 | engines clear an empty hash table at the start | CONFIRMED | start-up only | 5 min | 1 min |
| S-17 | the referee makes all legal moves twice per ply | CONFIRMED | 0.7 % on the node clock | 10 min | 3 min |
| S-15 | every engine process has its own copy of the net | PLAUSIBLE | unknown; many engines at once | 1 h | 5 min |
| S-22 | the trainer computes the first small layer for all 8 stacks and uses one | PLAUSIBLE | training speed, unknown | 45 min | minutes |
| S-20 | no huge pages for the hash table on Linux | PLAUSIBLE | Linux only | 15 min | 2 min |
| S-21 | one instruction in place of three in the first small layer on newer x86 | PLAUSIBLE | newer x86 only | 15 min | 2 min |
| B-05 | a position that stood on the board once before the search counts as a draw | CONFIRMED | medium; with a risk | 15 min | 2.1 h |
| B-13 | a search that runs out of time may play a move that was never compared with the old best one | CONFIRMED | low | 20 min | 2.1 h |
| I-11 | `TimePeak`: more time at countdown 3 to 9 | PLAUSIBLE | small | 5 min | 2.1 h |
| S-14 | the larger table of kept scores was judged on short searches | PLAUSIBLE | none with one thread | 1 min | 10 min |
| S-06 | fetch the net's kept score before the move is made | PLAUSIBLE | none seen | 5 min | 1 min |
| S-10 | the compiler puts a stack canary and a stack probe into every search node | CONFIRMED | none seen | 2 min | 2 min |
| S-24 | data generation searches positions where the move is forced | CONFIRMED | 1.2 % more data | 30 min | 3 min |
| I-15 | exact tables for all endings with up to four pieces, built in memory | PLAUSIBLE | small | 3 h | 42 min |
| I-16 | an opening book: how to build and measure one | PLAUSIBLE | unknown | 3 h | 5 to 26 core hours |
| I-17 | ideas for the drop that need a screen before any match | PLAUSIBLE | unknown | 1.5 h | 15 min, 42 min each |

What was checked and is fine: legal moves, status, countdown and keys of 134,356 built positions near the drop agree with the Python oracle; the thread and clock suites pass on the release, debug and race builds.

## B: Bugs

No illegal move, crash, sanitizer report or time loss was found in the engine.

### B-01: a match, a campaign or a data run uses whatever `build/trapdoor` is at that moment
- **Status:** CONFIRMED, severity high for data generation, medium for matches
- **Where:** tools/datagen.py:100-105 `Runner.shard`, 176 `main`; tools/match.py:72-75 `Player.start`; tools/campaign.py:54, 249-252, 268-269; Makefile target `test`
- **What:** every shard and every pair starts a new process from the path of the engine. The default path is the live build output, and `make test` and `make release` overwrite it.
  ```python
  p = subprocess.Popen([self.a.engine], stdin=subprocess.PIPE, ...   # datagen.py:103, once per shard
  self.proc = subprocess.Popen([self.path], stdin=subprocess.PIPE,   # match.py:73, per pair
  ```
  datagen copies the net into its directory for exactly this reason, but not the engine.
- **Why:** reproduced (MEASURED, one worker, the engine file replaced by a build with another `RFP_MARGIN` while the tool ran):

  | Run | File stays | File replaced |
  |---|---|---|
  | match, 60 pairs, the same engine on both sides | ptnml 0 / 0 / 60 / 0 / 0 | ptnml 5 / 6 / 35 / 13 / 1 |
  | datagen, 4 shards, replaced after the first one | 60,747 records | 62,113 records; shards 2 and 3 differ, meta.json is the same |

  Both tools end with exit 0 and without a warning. A `make` in the project folder during a run is enough, and `make test` builds build/trapdoor.
- **How to change it:**
  1. datagen.py: when a directory is created, `shutil.copy2(a.engine, DIR/engine)` and start only the copy. Write its sha256 into meta.json, compare it on resume and before every shard, as the net already is.
  2. campaign.py: the same with `runs/campaign_<name>.engine`; pass the copy to match.py.
  3. match.py: copy both engines into a `tempfile.mkdtemp()` directory at the start, start the copies, delete the directory at the end. Keep the original names in the output.
- **Risk:** older meta.json and state files have no hash: accept them and add the field. Bench does not change.
- **How to check it:** start `python3 tools/datagen.py /tmp/d2 --games 800 --nodes 300 --workers 1 --seed 5 --engine /tmp/E`, replace `/tmp/E` by a build with `RFP_MARGIN 40` after the first shard. Pass: the shards are byte for byte those of a run in which nothing was replaced.
- **Time:** code 45 min (ESTIMATE, three small changes), no measuring
- **Depends on:** do it together with B-02 and B-08 (same functions). The new `--state` of match.py hashes the engines at the start only.

### B-02: the bench number does not identify an engine, so two engines can end up in one data set or campaign
- **Status:** CONFIRMED, severity medium
- **Where:** tools/datagen.py:52-58 `bench`, 175-193 `main`; tools/campaign.py:138-143 `bench_signature`, 249-252
- **What:** both tools refuse to resume with another engine, but the only thing they compare is the node count of `bench`. campaign.py also runs it without the net.
- **Why:** bench has a fixed depth, so it does not see changes in time management, `PartialIter` or the constants of src/datagen.c. MEASURED: an engine built with `opt_partial = 0` has bench 118129 too. `tools/datagen.py DIR --games 200 --nodes 200`, then `--games 400 --engine OTHER` gave exit 0 and one directory from two engines; the second shard has 16,093 positions in place of 14,443. An engine with `DECIDED_CP 300` passes as well. No sign that this has happened to v1 or v2.
- **How to change it:** store the sha256 of the binary next to `bench` and compare it on resume, with a flag `--accept-engine` for a rebuild of the same source with another compiler. In campaign.py send `setoption name EvalFile` before `bench` if `ins["net"]` is set.
- **Risk:** a new compiler gives another hash; hence the flag. Bench does not change.
- **How to check it:** the two calls above. Pass: the second one stops with "use another directory".
- **Time:** code 20 min (ESTIMATE), no measuring
- **Depends on:** B-01 (one change can do both)

### B-03: king and minor piece against king scores about 190 cp in place of 0
- **Status:** CONFIRMED, severity medium
- **Where:** src/search.c:876-879 `search`, 759-760 `qsearch`; the rule stands in src/datagen.c:55-63 `insufficient` and tools/match.py:54-63
- **What:** the referee and the data generator end such a game as a draw. The search only knows a fallen king as the end:
  ```c
  if (p->result != RES_NONE)
      return terminal_score(p, ply);
  if (ply && is_repetition(S, p))
      return 0;
  ```
- **Why:** MEASURED with the net, `position fen 8/8/3k4/8/8/2KB4/8/8 w - - 0 30`, `go depth 8`: cp 194 (387 without a net). All 70,720 legal positions of king and minor against king on b2-g7 were tried with the bare king to move: no mate, so 0 is exact.
  The engine also refuses a draw it can force: `position fen 8/8/3k1n2/8/3KP3/2N5/8/8 b - - 0 30` should be f6e4 and cp 0. In 407 positions with 4 to 6 pieces from data/v2 at 20,000 nodes, 47 have another best move with the rule. None of them threw away a win.
  It also reaches the training data: the games end there, so the net never sees such a position, and its guess of 190 cp is the leaf score of every search with a minor piece against the last pawn. Those searches are the labels of the next net.
- **How to change it:** option `DeadDraw`, off by default:
  ```c
  static inline int dead_draw(const Pos *p)
  {
      return opt_dead_draw && !p->countdown && popcount(p->all) <= 3 &&
             !(p->pcs[0][PAWN] | p->pcs[1][PAWN] | p->pcs[0][ROOK] | p->pcs[1][ROOK] |
               p->pcs[0][QUEEN] | p->pcs[1][QUEEN]);
  }
  ```
  In `qsearch` after the `result` test: `if (dead_draw(p)) return 0;`. In `search`: `if (ply && (is_repetition(S, p) || dead_draw(p))) return 0;`. Not at the root, which must still return a move.
  King and two knights against king has the same fault (+350 to +650). There only the leaf score may be 0, because a mate exists.
- **Risk:** bench stays 118129 (100755 with the net) with the option off, 116212 with it on. Tactics 212 of 212 and `symtest 300 1` without a failure with it on. One popcount per node. What chess.com itself does here is not verified (docs/rules.md).
- **How to check it:** the first position gives cp 0, the second f6e4 with cp 0 at `go nodes 1000000`. Then `node_match --pairs 3000 --a-opt DeadDraw=true`. Pass: no loss (LLR not at H0), because it is a correctness fix.
- **Time:** code 15 min (ESTIMATE; written and built once in this audit); measuring 12.5 min (rate from docs/results.md)
- **Depends on:** nothing. Do it before the v3 data.

### B-04: a doomed king scores as a sure loss, but at countdown 2 and 3 it is sometimes a draw or no loss at all
- **Status:** CONFIRMED, severity medium
- **Where:** src/eval.c:96-113 `doomed`, 203-206 `eval_core`, 221-227 `eval`; the text in docs/design.md:370-373 and src/eval.c:20-22
- **What:** a king that needs more moves than it has left gives -15000, and only two doomed kings give 0:
  ```c
  if (kw || kb) {
      *fixed = 1;
      return kw && kb ? 0 : kw ? -KING_LOST_SCORE : KING_LOST_SCORE;
  }
  ```
- **Why:** the doomed side can still give check or take squares away, so that both kings fall, which is a draw. Example: `rn2k1nr/p3qp2/bpp4p/3pP3/1P3B2/2P5/P2NPPPP/R2QKBNR w KQkq - 1 12` gives `eval` -15000, and e5e6 draws. All lines solved to the drop, positions from 100 shards of data/v2 (MEASURED, own solver):

  | Countdown | Other king on the rim | Doomed side to move | Sure loss | Wrong |
  |---|---|---|---|---|
  | 1 | yes or no | yes or no | 119 | 0 |
  | 2 | no | yes | 29 | 2 |
  | 2 | yes | yes | 22 | 94 |
  | 3 | yes | no | 6 | 12 |
  | 3 | no | no | 8 | 0 |

  A search that reaches the drop sees the truth, so the damage stays small: of 421 such positions at countdown 2 to 4, none was thrown away at 20,000 nodes and 1 at 2,000. The training data is not touched, because tools/nnuedata.c drops these records.
- **How to change it:** option `DoomedBoth` (0 to 15000 cp, 0 = off), only for the row that is mostly wrong:
  ```c
  int me = kw ? WHITE : BLACK;
  int open = opt_doomed_both && p->countdown == 2 && p->side == me &&
             (p->pcs[!me][KING] & RIM);
  int lost = open ? opt_doomed_both : KING_LOST_SCORE;
  return kw && kb ? 0 : kw ? -lost : lost;
  ```
  Do not use "the other king is on the rim" alone: that was built here, and it turned 3,393 sure losses into 150 cp to repair 206 wrong scores, also at countdown 1, where the rule is exact. It also fails 2 of the 212 tactics that the engine solves today, both king escapes (MEASURED, 20,000 nodes, no net). In any case correct "a fact and not a judgement" in docs/design.md and the comment in src/eval.c.
  One idea to leave alone: no stand pat and no pruning on such a score at countdown 2 and 3, one ply of all moves in its place. It was built once in this audit, with 18 moves clearly worse and 4 clearly better on 4,420 positions at 3,000 nodes; that count was not repeated.
- **Risk:** bench unchanged with the option off. The narrow condition above was not built, only the wide one.
- **How to check it:** the position above gives `eval` -150 with DoomedBoth=150. `python3 tests/test_tactics.py build/trapdoor --opt DoomedBoth=150` solves 212 of 212. Then `node_match --pairs 3000 --a-opt DoomedBoth=150`. Pass: ACCEPT H1. A NULL is likely; then keep only the corrected text.
- **Time:** code 20 min (ESTIMATE), measuring 12.5 min (rate from docs/results.md)
- **Depends on:** nothing

### B-05: a position that stood on the board once before the search counts as a draw
- **Status:** CONFIRMED, severity medium
- **Where:** src/search.c:538-551 `is_repetition`, called at 878
- **What:** after the drop one earlier occurrence is a draw, both inside the search tree and in the game before the root:
  ```c
  if (S->keys[i] == p->rkey) {
      if (S->cds[i] == p->countdown || ++seen >= 2)
          return 1;
  ```
  This is on purpose (docs/design.md, "How the search handles the drop"), but it was never measured.
- **Why:** the real rule needs a third occurrence, so a lost side reports 0.00. MEASURED with the net: `position fen 8/8/3k4/8/8/2QK4/8/8 w - - 0 30 moves c3b2 d6d5 b2c3 d5d6 c3b2`, `go depth 9`: cp 0. The same board without the history: mate -5. The winning side can lose moves: `position fen 8/4k3/1p4p1/1PpK2P1/2P5/6B1/8/8 w - - 0 44`, `go nodes 100000` plays g3c7 (mate 6); with `moves g3c7 e7d7 c7g3 d7e7` it plays g3e5 (mate 9).
- **How to change it:** option `RepRoot`, off by default. Keep `S->nroot = S->nkeys` after `search_run` has filled the keys, copy it to the helpers in `start_helpers`, and let one occurrence count only from the root on:
  ```c
  if ((S->cds[i] == p->countdown && (!opt_rep_root || i >= S->nroot - 1)) || ++seen >= 2)
      return 1;
  ```
- **Risk:** the winner may shuffle. In 48 won endings per setting at 300 to 3,000 nodes per move, the winner drew 2 by threefold with the option on (both at 300 nodes) and none without it, and repeated 78 positions against 0. With 60 won endings at 2,000 and at 10,000 nodes both settings won 59 and drew 1. So the present rule also does something good. Bench does not change (it has no game history).
- **How to check it:** the first position gives a clearly lost score (seen: cp -1539). Then `clock_match --pairs 3000 --a-opt RepRoot=true`, and count the ends by threefold repetition for both sides in the output. Pass: ACCEPT H1, and not more draws by repetition from winning positions.
- **Time:** code 15 min (ESTIMATE; built once here), measuring about 2.1 h (3,000 pairs at 0.8 games/s, docs/results.md)
- **Depends on:** nothing. Low priority because of the risk.

### B-06: the SPRT gets stuck on a very one-sided match, and a campaign then files a crashing option as NULL
- **Status:** CONFIRMED, severity medium
- **Where:** tools/sprt.py:131-143 `_score_from_elo`, 151-163 `evaluate`; tools/campaign.py:288-295
- **What:** the target score uses the variance of the sample. If nearly all pairs fall into one bucket, the variance goes to 0, both hypotheses become the same score and the LLR goes to 0. campaign.py stores only the verdict and the ptnml, not how the games ended.
- **Why:** MEASURED, LLR for [0, 4]:

  | Ptnml | tools/sprt.py | exact |
  |---|---|---|
  | 0/0/0/0/300 | +0.024 | +4.8 |
  | 0/3/99/96/102 (M6, docs/results.md) | +2.051 | +3.400 |
  | 2/5/199/191/603 (M4 against M3) | +6.699 | +13.401 |
  | 15/319/2180/402/30 (FutDepth) | +2.945 | +2.944 |

  The error is on the careful side, and for small differences the two agree, so no verdict of a campaign is touched. "No decision" in the timed M6 match would have been an accept.
  The crash case was run end to end with a wrapper that exits on `go` when RFP is on: 24 engine failures, and the state file says `RFP: NULL` with no trace of them.
- **How to change it:**
  1. campaign.py: read `games` from the `--json` file and count the terminations "Engine failure", "Illegal move", "Time forfeit" and "No node count". Store the counts in the result. With any engine failure or illegal move, stop and record nothing.
  2. sprt.py: compute the constrained likelihood with mean - 0.5 = t x sigma, where sigma belongs to the fitted distribution and not to the sample. Start with the sample's sigma, call `_mle_tilt` for the mean 0.5 + t x sigma, take sigma from its result, repeat until it stands still. Clamp the target mean just inside the largest and smallest occupied bucket.
  3. At least correct the docstring: "up to ~23 % off" is far too low for one-sided samples.
- **Risk:** old rows change by 0.005 or less where the match was close. Bench does not change.
- **How to check it:** `python3 tools/sprt.py --ptnml 0 0 0 0 300 --elo0 0 --elo1 4` says ACCEPT H1, `python3 tools/sprt.py --selftest` passes, and the FutDepth row still gives 2.94.
- **Time:** code 1.5 h (ESTIMATE: 30 min for campaign.py, 1 h for the formula and its self-test), no measuring
- **Depends on:** step 1 touches the same lines as G-02 (campaign with match.py's `--state`)

### B-07: `train.py pack` accepts a directory without data and names it as a source
- **Status:** CONFIRMED, severity medium
- **Where:** tools/train.py:103-105 `cmd_pack`, 136-137
- **What:** `files = [f for d in a.data for f in sorted(glob.glob(os.path.join(d, "shard_*.tdd")))]`; only the total is checked.
- **Why:** `python3 tools/train.py pack d1 d1_typo mix` ends with exit 0, and mix.json names both directories. A typo in `pack data/v1 data/v2 data/v12` costs a training run of about an hour and its matches, and the result is credited to the wrong data.
- **How to change it:** in a loop over `a.data`, `sys.exit(f"{d}: no shard_*.tdd files")` for each empty one. Store the number of files per directory in the .json.
- **Risk:** none. Bench does not change.
- **How to check it:** the command above exits with an error that names `d1_typo`.
- **Time:** code 5 min (ESTIMATE), no measuring
- **Depends on:** nothing

### B-08: a campaign does not notice that its opening file changed, and `gen_openings.py` overwrites one without asking
- **Status:** CONFIRMED, severity medium
- **Where:** tools/campaign.py:56-72, 249-254, 269; tools/gen_openings.py:58
- **What:** the state stores the path of the openings and of the net, not their content. gen_openings.py opens its output with mode `"w"`.
- **Why:** reproduced: `--only LMR`, then another content under the same file name, then `--only NullMove` with the same state. The second test was accepted and recorded.
- **How to change it:** store the sha256 of both files in `instrument` when the state is created and compare it at every start; let old states pass once and write the hashes then. In gen_openings.py use mode `"x"`, or ask for `--force`.
- **Risk:** none. Bench does not change.
- **How to check it:** the two steps above. Pass: the second one stops with a message.
- **Time:** code 15 min (ESTIMATE), no measuring
- **Depends on:** B-01 (same place in campaign.py)

### B-09: an M4 campaign started today would compare two identical engines
- **Status:** PLAUSIBLE (read; `--plan` run), severity medium
- **Where:** tools/campaign.py:8-10 (docstring), 162-167 `base_options`, 249-269
- **What:** engine A gets `base + option`, engine B gets `base`. A new state has an empty base, so B runs the compiled defaults, and these already contain nearly every option at the tested value (`LMR=true` on both sides).
- **Why:** each such test would be recorded as NULL. The four accepted M8 options are in the same position now.
- **How to change it:** read the defaults from the engine's `uci` output. If the tested value is the default and `base` does not set another one, skip the test with "already the default".
- **Risk:** none. Bench does not change.
- **How to check it:** `python3 tools/campaign.py --state /tmp/new.json --plan` says that LMR is skipped.
- **Time:** code 15 min (ESTIMATE), no measuring
- **Depends on:** nothing

### B-10: `position fen ...` loses its move list without an error if a tab stands before `moves` or the word is missing
- **Status:** CONFIRMED, severity low (no tool in the repo sends such a line)
- **Where:** src/uci.c:116-133 `cmd_position`; src/position.c:241-242 `pos_set_fen`
- **What:** `char *mv = strstr(args, " moves");` wants a space, and `pos_set_fen` ignores everything after field 6 (meant for chess.com's rule suffix).
- **Why:** `position fen <start position>\tmoves e2e4` (with a tab) and `position fen <start position> e2e4 e7e5` leave the start position on the board and print nothing. `position startpos movese2e4` plays e2e4.
- **How to change it:** in `cmd_position`, before the search for the move list:
  ```c
  for (char *c = args; *c; c++)
      if (*c == '\t')
          *c = ' ';
  char *mv = strstr(args, " moves");
  if (mv && mv[6] && mv[6] != ' ')
      mv = NULL;
  ```
  After `pos_set_fen` succeeded, refuse the command if a word after the sixth field starts like a move (`[a-h][1-8][a-h][1-8]`) or with `moves`. The suffix `- - prm/p8$qrbn snk/12` must still load.
- **Risk:** input only. Bench stays 118129.
- **How to check it:** four new rows in tests/test_fen.py: the tab gives countdown 23, a missing `moves` and `movese2e4` are refused and keep the previous game.
- **Time:** code 15 min with the test (ESTIMATE), no measuring
- **Depends on:** nothing. Same functions as B-22 and B-23.

### B-11: the 50-move rule is missed at depth 0 and behind a hash hit in check
- **Status:** CONFIRMED, severity low (one ply of horizon)
- **Where:** src/search.c:890-895 and 909-937 `search`; 787 `qsearch`
- **What:**
  ```c
  if (depth <= 0)
      return qsearch(S, p, alpha, beta, ply);
  if (p->halfmove >= 100 && !p->checkers)
      return 0;
  ```
  A leaf with clock 100 goes to quiescence, which never tests the clock. A node in check waits for line 936, but the hash cut above it answers first.
- **Why:** `position fen 8/8/3k4/8/8/2QK4/8/8 w - - 98 80`, `go depth 2`: cp 1454 with the net. Right is 0, which `go depth 3` finds. The hash case was counted: 158 cuts in check at clock 100 with a score other than 0 in one search to depth 9 at clock 93.
- **How to change it:** put one test before both and delete the two old ones:
  ```c
  if (p->halfmove >= 100)
      return p->checkers && !has_legal(p) ? -MATE + ply : 0;
  if (depth <= 0)
      return qsearch(S, p, alpha, beta, ply);
  ```
  The same test belongs into `qsearch` after the `result` test: a quiet evasion from clock 99 gets there with 100. That part was not built.
- **Risk:** bench 118129 and 100755 with the net, unchanged; tactics 212 of 212, `symtest 300 1` without a failure (MEASURED for the first part).
- **How to check it:** the command above gives cp 0 at depth 2. Four queen mates at clock 99 must still give `mate 1`.
- **Time:** code 15 min with a line in tests/test_go.py (ESTIMATE), no match needed as long as bench stays
- **Depends on:** do it before I-12 (ClockEval), which touches the same rule

### B-12: `score mate 0` when the own king falls with the next move
- **Status:** CONFIRMED, severity low
- **Where:** src/search.c:1255 `print_info`; tools/play.html:225-227
- **What:** `printf("mate %d", -(MATE + score) / 2);` A normal mate against us ends after an even number of plies. A king that falls with our own move ends after an odd one.
- **Why:** `position fen 7k/8/8/8/2p5/8/1K6/6Q1 b - - 0 12`, `go depth 3` prints `score mate 0`; right is `mate -1`. The play page takes `m > 0` as good for White, so it would show a full bar for Black in a game that White wins (read, not seen in a browser).
- **How to change it:** `-(MATE + score + 1) / 2`. Even distances keep their number; every odd one was one too small.
- **Risk:** bench stays 118129, but the search hash in tests/search_signature.txt changes from `b4e9a4feb8d7737a` to `8fce46684e742723`, because it hashes the printed score. Write the new value in the same commit. Only one of 4,182 output lines differs (`mate -3` becomes `mate -4`); nodes and moves are the same (MEASURED).
- **How to check it:** the command above prints `mate -1`, and tests/test_bench.py passes with the new hash.
- **Time:** code 2 min, no measuring
- **Depends on:** nothing

### B-13: a search that runs out of time may play a move that was never compared with the old best one
- **Status:** CONFIRMED that it happens, severity low (no damage shown)
- **Where:** src/search.c:1319-1348 `deepen`; 909-910 and 1191-1193 `search`
- **What:** after a fail low at the root the hash table holds the move with the highest upper bound. The next pass searches that move first. If it raises alpha in the wider window and the time ends there, `PartialIter` plays it, although the old best move was not searched in this window.
- **Why:** counted in 600 positions at 20,000 nodes: 17 searches changed their move this way, 3 of them without a comparison. Example with the net: `position fen 8/6p1/2p1qpk1/2Qp4/3Pb3/4P3/3N1KP1/8 w - - 2 26`, `go nodes 20000`: the last line shows c5b6, the answer is d2e4. Deeper searches prefer d2e4 there, so this case did no harm.
- **How to change it:** give `Search` a field `Move root_first`. `deepen` sets it to `S->found.best` before each depth, and to the new move after a fail high. In `search`, at `!ply` with `S->root_first` set, use it as `ttm`. Behind an option `RootFirst`, off by default.
- **Risk:** the first pass after a fail low may cost more nodes.
- **How to check it:** `clock_match --pairs 3000 --a-opt RootFirst=true`. A NULL is likely: `PartialIter` itself measured +0.22 +/- 0.74 on the node clock (docs/results.md).
- **Time:** code 20 min (ESTIMATE), measuring about 2.1 h (3,000 pairs at 0.8 games/s)
- **Depends on:** nothing. Only worth it in a bundle.

### B-14: the opening files hold the same position more than once
- **Status:** CONFIRMED, severity low
- **Where:** tools/gen_openings.py:46-49 `main`; openings/trapdoor_2-6_seed2_20k.epd, openings/trapdoor_2-6_seed1.epd
- **What:** duplicates are found by the whole FEN text, so lines that differ only in the halfmove clock or in an e.p. square nobody can use both stay in.
- **Why:** MEASURED with the oracle's `tt_key`: 19,310 different positions in 20,000 lines, 2,981 in the first 3,000, 1,994 in the 2,000 of the seed 1 file. Such pairs repeat a game and count as independent. In a 3,000-pair test the error margin is about 0.6 % too small (ESTIMATE from 19 repeats).
- **How to change it:** `key = p.tt_key()` in place of `fen` in `seen`. Keep the present files, or old and new matches are no longer comparable; use it for the next file.
- **Risk:** a new file is a new instrument. Bench does not change.
- **How to check it:** write 2,000 openings with seed 1 and count `len({Position(l).tt_key() for l in lines})`. Pass: 2,000.
- **Time:** code 2 min, no measuring
- **Depends on:** do it together with I-03

### B-15: the same `--seed` gives the same openings in every new data set
- **Status:** CONFIRMED, severity low
- **Where:** tools/datagen.py:106, 144 (default 1); src/datagen.c:83, 97-100
- **What:** `seed = self.a.seed * 1000000 + shard`: the random opening moves depend on seed, shard and game number only, not on net or nodes. Nothing warns.
- **Why:** MEASURED: two runs with seed 1 and another node count had the same opening in 200 of 200 games. v1 has seed 1 and v2 has seed 2, so no data is damaged today. A v3 made with `--seed 2` or without `--seed` would start from old openings again.
- **How to change it:** make `--seed` required for a new directory, and stop if the meta.json of a sibling directory has the same one, with a flag to allow it.
- **Risk:** none. Bench does not change.
- **How to check it:** with `/tmp/x/a` made with seed 1, `python3 tools/datagen.py /tmp/x/b --seed 1 --games 200 --nodes 100` stops and names `/tmp/x/a`.
- **Time:** code 10 min (ESTIMATE), no measuring
- **Depends on:** nothing. Until then: v3 needs `--seed 3`.

### B-16: `play.py` cannot go on after its engine died
- **Status:** CONFIRMED, severity low
- **Where:** tools/play.py:48-50 `send`, 63-72 `think`, 242 `do_POST`
- **What:** the engine starts once. A write to a dead one raises BrokenPipeError, and `except (ValueError, RuntimeError)` does not catch it.
- **Why:** engine killed by its PID: `/api/engine` closes the connection without an answer, `/api/new` answers 200, and the next `/api/engine` fails again. Only a restart of play.py helps, and the game is gone.
- **How to change it:** move the start-up code of `__init__` into `start()`. In `think`, on `OSError` or `RuntimeError` call `start()` and send position and go again once. In `do_POST` also catch `OSError`.
- **Risk:** the restart must stay under the lock. Bench does not change.
- **How to check it:** kill the engine by its PID, then POST `/api/engine`. Pass: 200 and a move.
- **Time:** code 20 min (ESTIMATE), no measuring
- **Depends on:** the known missing read timeout in `Engine.wait` is the same function; fix both at once

### B-17: `play.py --net none` and relative paths fail
- **Status:** CONFIRMED, severity low
- **Where:** tools/play.py:36-37, 41-42, 256-260
- **What:** the help says "none = hand eval", but the word goes to the engine as a file name. Relative paths are used from the repo folder, while the check in line 259 uses the caller's folder.
- **Why:** `python3 tools/play.py --net none` ends with `info string error EvalFile cannot open none`.
- **How to change it:** after `parse_args`: `args.engine = os.path.abspath(args.engine)` and `args.net = None if args.net in ("", "none", None) else os.path.abspath(args.net)`.
- **Risk:** none. Bench does not change.
- **How to check it:** the command starts and prints `net (hand eval)`.
- **Time:** code 3 min, no measuring
- **Depends on:** nothing

### B-18: `campaign.py --only` with a wrong name says "all tests done", and `--state` without a folder crashes
- **Status:** CONFIRMED, severity low
- **Where:** tools/campaign.py:153-154 `save`, 240-243, 299
- **What:** unknown names are filtered away. `os.makedirs(os.path.dirname(path))` gets `""` for a bare file name.
- **Why:** `--only QsTTT` plays nothing and prints `campaign: all tests done; commit ...` with exit 0. Started before a night, nothing runs. `--state foo.json` ends in FileNotFoundError.
- **How to change it:** `bad = names - {t[0] for t in tests}` and `sys.exit` if it is not empty, before the `--plan` branch too. `os.makedirs(os.path.dirname(path) or ".", exist_ok=True)`.
- **Risk:** none. Bench does not change.
- **How to check it:** `python3 tools/campaign.py --only QsTTT --state foo.json` exits with an error that names QsTTT.
- **Time:** code 5 min (ESTIMATE), no measuring
- **Depends on:** nothing

### B-19: `Hash` and `RandomSeed` accept any text without an error
- **Status:** CONFIRMED, severity low
- **Where:** src/uci.c:640-644 `set_option`, against the comment in 616-618
- **What:** `strtol` and `strtoull` run without a look at the rest, and Hash is clamped silently.
- **Why:** `setoption name Hash value abc` sets 1 MB, `value 99999` sets 4096 MB, `RandomSeed value abc` sets 0, all without a line. match.py stops only on `info string error`, so an A/B with a typo would play one side with 1 MB.
- **How to change it:** the test of the `Threads` branch (`end == val || *end`, then the range) for both, with `info string error Hash takes 1 to 4096`.
- **Risk:** a GUI that sends more than 4096 gets an error in place of the clamp. Bench does not change.
- **How to check it:** `printf 'setoption name Hash value abc\nquit\n' | build/trapdoor` prints an error line.
- **Time:** code 5 min (ESTIMATE), no measuring
- **Depends on:** nothing

### B-20: an engine that keeps printing never times out in `match.py`
- **Status:** CONFIRMED, severity low
- **Where:** tools/match.py:95-107 `wait_for`, 117-128 `bestmove`
- **What:** `bestmove` calls `wait_for("")` for every line, and each call starts a new timer. So `--timeout` limits the gap between two lines and not the move.
- **Why:** a fake engine that prints an info line every 0.5 s was still in its first game after 25 s with `--timeout 2`. It needs an engine with an endless search, so a second bug, but then it blocks a worker for good.
- **How to change it:** compute one deadline in `bestmove` when `go` is sent, and pass it to `wait_for`.
- **Risk:** with `go nodes` on a slow machine a long think can pass the limit; keep the default generous. Bench does not change.
- **How to check it:** the fake engine with `--timeout 2` ends the game as "no reply" after about 2 s.
- **Time:** code 10 min (ESTIMATE), no measuring
- **Depends on:** S-16 (same lines): do both in one change

### B-21: `train.py` assumes K 400, but the nets in use were trained with 200
- **Status:** CONFIRMED (read; PyTorch is not installed on this machine), severity low
- **Where:** tools/train.py:485-488 (`--k`, one default for `run` and `compare`)
- **What:** `compare` without `--k 200` measures the loss against targets on another scale than the training did. The checkpoint holds K in `recipe` (line 331), but the .nnue file does not, and `compare` does not look for it.
- **Why:** the ranking of two nets by `compare` can then differ from the one the training printed.
- **How to change it:** default 200 for both commands, and `--epochs 20` too, so the README command makes the net in use (see G-10).
- **Risk:** a script that relies on 400 changes its result: say so in the commit.
- **How to check it:** `python3 tools/train.py compare --help` shows 200.
- **Time:** code 5 min (ESTIMATE), no measuring
- **Depends on:** I-01 changes the meaning of K; do this first

### B-22: a FEN after 12...a7-a5 or 12...h7-h5 is refused if it still names the e.p. square
- **Status:** CONFIRMED, severity low
- **Where:** src/position.c:298-312 `pos_set_fen`
- **What:** the e.p. check wants the pawn that moved two squares on the board, but on a rim file it fell with the floor.
- **Why:** `position fen 8/1p1k4/8/1P6/8/8/3K4/8 w - a6 0 13` gives `FEN e.p. square does not follow a double step`. The oracle loads it. The engine and the oracle never write such a FEN themselves; another program that writes the square after every double step would. Whether chess.com does was not checked.
- **How to change it:** move the block that reads halfmove and fullmove (lines 314-320) above the e.p. block, and put this before the check:
  ```c
  if (fm > DROP_MOVE && (RIM >> ep & 1) && (ep >> 3) == (p->side == WHITE ? 5 : 2))
      ep = -1;   /* 12...a7-a5: the pawn fell with the floor */
  ```
- **Risk:** an e.p. field on a dead square is then ignored after move 12. Bench 118129, unchanged (MEASURED).
- **How to check it:** add the FEN to GOOD in tests/test_fen.py. Pass: accepted, and `state` prints rkey 0c50bda69b3cbd09.
- **Time:** code 10 min (ESTIMATE), no measuring
- **Depends on:** same file and test as B-10

### B-23: more than 4,095 moves are reported as an illegal move
- **Status:** CONFIRMED, severity low
- **Where:** src/uci.c:100-108 `push_move`, 135-139 `cmd_position`
- **What:** `if (g->n + 1 >= MAX_GAME || !parse_move(...)) return 0;`, and the caller prints `illegal move` for both.
- **Why:** `position fen 8/8/3k4/8/8/2K5/6Q1/8 w - - 0 30 moves` with c3b3 d6e6 b3c3 e6d6 repeated: 4,095 moves load, 4,096 give `illegal move e6d6`. No real game gets there.
- **How to change it:** test `next.n + 1 >= MAX_GAME` first and print `info string error more than 4095 moves`.
- **Risk:** none. Bench does not change.
- **How to check it:** send 4,096 of these moves; the error names the limit.
- **Time:** code 5 min, no measuring
- **Depends on:** nothing

### B-24: switching `TunedEval` keeps the hash table of the other eval
- **Status:** CONFIRMED, severity low
- **Where:** src/search.c:156-181 `search_set_option`; `EvalFile` clears at src/uci.c:663
- **What:** `EvalFile` calls `search_clear()` because "what it stored came from the other eval". `TunedEval` changes the eval as well and does not.
- **Why:** new engine without a net, `go depth 9`, `setoption name TunedEval value false`, `go depth 9`: 56,932 nodes and b1c3. After `ucinewgame`: 25,686 nodes and e2e4. Matches send `ucinewgame`, so only use by hand is touched.
- **How to change it:** in `search_set_option`, after the value is set: `if (OPTS[i].var == &opt_tuned_eval) search_clear();`
- **Risk:** none; bench clears the table anyway.
- **How to check it:** the sequence above gives 25,686 nodes without `ucinewgame`.
- **Time:** code 5 min, no measuring
- **Depends on:** nothing

### B-25: `texel --lambda 0,75` fits another target without a word
- **Status:** CONFIRMED, severity low
- **Where:** tools/texel.c:465 (`--sigma` two lines below has the same fault)
- **What:** `lambda = atof(argv[++i]);`, then only the range 0 to 1 is checked.
- **Why:** `build/texel --lambda 0,75 ...` runs to the end, and the header of its output says `lambda 0`. `--lambda abc` does the same.
- **How to change it:** `strtod` with an end pointer; exit with an error if nothing was read or something is left.
- **Risk:** none. Bench does not change.
- **How to check it:** the command exits with an error.
- **Time:** code 5 min, no measuring
- **Depends on:** nothing

## S: Speed with the same output

Every engine patch here was built alone from the start commit and gave bench 118129 and, with the net, 100755. A separate check compared positions, move lists, keys and evals of the patched and the unmodified engine: 4.4 million child positions from 32,252 random FENs without a net and 20,000 FENs with it, all equal, and 40 searches of 200,000 nodes on game positions with the same nodes and moves. tests/test_bench.py (with the search hash) passes for every one of them. S-02 to S-09 and S-11 were also built together, and that build passed perft, divide, 3,000 fuzz games, 2,000 symmetry games and tests/test_nnue.py on the release, debug and sanitize builds. Run the named suites again on the final code. "Instructions" are instructions per node, not time.

Speed was MEASURED on 22.12.2026, one run at a time, with tools/speed.py, the net v12k200_df2c80e038b1, `Hash` 64 and 12 rounds, against the start commit: once on the bench positions at depth 13, once on 60 positions from games of data/v2 with 50,000 nodes each (S-13 says why both). In brackets is the 95 % interval. Every pair searched the same nodes. The same program against itself gave -0.22 % (-1.67 to +0.27) and -0.01 % (-1.42 to +1.42) on the bench positions, -0.28 % (-2.84 to +0.90) and -1.11 % (-2.19 to +0.46) on the game positions. So a single result below about 2 % says nothing.

| Build | Bench positions | Game positions | Instructions, bench / game |
|---|---|---|---|
| all of S-01 to S-11 | +9.29 % (+7.30 to +12.43) | +9.83 % (+8.22 to +11.41) | -12.3 % / -14.1 % |
| S-01, the net | +4.88 % (+2.98 to +6.26) | +5.80 % (+3.34 to +6.60) | -7.7 % / -8.6 % |
| S-02 to S-09 and S-11, the search side | +2.69 % (+1.77 to +5.41) | +3.40 % (+2.90 to +4.29) | -3.5 % / -4.1 % |
| S-10, 30 rounds | +0.36 % (-1.04 to +1.14) | +0.01 % (-0.89 to +2.44) | -1.7 % / -2.0 % |
| `make pgo` today (S-12) | -35.45 % (-36.01 to -33.07) | -29.98 % (-30.37 to -29.73) | +89.5 % / +67.1 % |

The gain comes from the sum. Nearly every change alone stays inside the noise, so judge S-01 as one group and S-02 to S-09 as another.

### S-01: fewer instructions in the first layer of the net
- **Status:** CONFIRMED (same output). MEASURED: +4.88 % (+2.98 to +6.26) on the bench positions and +5.80 % (+3.34 to +6.60) on game positions for the five changes together. Alone each one is inside the noise.
- **Where:** src/nnue.c:212-222 `start_state`, 234-259 `change`, 287-319 `update`, 321-333 `update_move`, 335-372 `sums`, 374-409 `activate`, 492-502 `nnue_eval`
- **What:** the row of a piece is computed with two divisions by 6, H is a variable, so no loop has a fixed length, and the countdown row is loaded and added in every evaluation, also after the drop, where it is always row 0.
- **Why:** update() and the activation are about 21 % of the time. Instructions per node on 40 game positions (MEASURED): unmodified 3,103 to 3,112, all five changes together 2,835 (-9 %).

  | Change alone | Instructions |
  |---|---|
  | H fixed at 256 | 2,995 |
  | row table | 3,012 |
  | countdown row in the start value | 3,055 |
  | sibling move | 3,073 |
  | refresh in one pass | 3,092 |

- **How to change it:** in this order, one commit each, with a measurement after each one:
  1. Row table: replace `nn_feature(c, bucket, orient, pc, sq)` in the hot functions by `base + (OWN[c][pc] * 64 + (sq ^ orient)) * H`, with `base = ft + bucket * 768 * H` and `OWN[2][13] = {{0,1,...,11,0}, {6,...,11,0,...,5,0}}`.
  2. Compile the evaluation twice: give the functions `const int H` as first argument, make them `always_inline`, and call `net_h == 256 ? eval_h(256, ...) : eval_h(net_h, ...)`. `update` needs two outlined copies, `update_fast` and `update_any`.
  3. Countdown row: king buckets 4 to 10 exist only after the drop. Start their sums with `count_row` (countdown 0) in `start_state`, and call `activate` without the row when `p->countdown` is 0.
  4. Sibling: in `sums` use the 3-row loop also when the nearest slot is the last position at the same ply (`n == 2` without `near != me`); `out` may then be `in`.
  5. Refresh: read the sum of the king-bucket store once into registers, add and subtract all rows, write both copies in the same pass.
  Write the two short loops with a vector type, `typedef uint16_t Vec __attribute__((vector_size(32), aligned(2), may_alias))`. Without it clang adds overlap checks when step 2 is stacked on the others, and most of the gain is lost again. Use `aligned(2)` and not 32: see S-15.
- **Risk:** `make plain` is then no longer plain C loops, because `change` and `update` use vector types in every build; `nnue_eval_ref` stays the independent check. The evaluation gets twice as large, which matters more on x86. Bench does not change.
- **How to check it:** Passed here for the combined patch and for each change alone, for the combined one also on debug, sanitize and plain: `make release debug sanitize plain && python3 tests/test_nnue.py build/trapdoor build/trapdoor-debug build/trapdoor-sanitize build/trapdoor-plain` passes, bench 118129 and 100755, then the speed command above on both sets.
- **Time:** code about 2 h (ESTIMATE, about 140 lines); measuring about 1 min per run
- **Depends on:** S-13 for a fair measurement: the bench positions hardly show step 3

### S-02: the move that drops the floor computes the whole key again
- **Status:** CONFIRMED (same output). Alone inside the noise: -0.58 % (-2.37 to +1.73) and -0.16 % (-2.31 to +1.05). It counts in the group S-02 to S-09.
- **Where:** src/position.c:128-142 `apply_drop`, 189-207 `pos_make`
- **What:** `pos_make` removes the rim pieces one by one and then builds the key from all 64 squares:
  ```c
  if (dropped_now)
      n->rkey = pos_rkey_scratch(n);   /* once per line: cheaper than tracking */
  ```
- **Why:** it is once per line, but near the drop most lines end there: 40 % of the moves made in a search from countdown 12 are the one that drops the floor, 6.7 % over 40 game positions (MEASURED). Instructions: -0.8 % on game positions, -5.7 % at countdown 12.
- **How to change it:** `apply_drop` returns the change of the key:
  ```c
  uint64_t k = Z_CASTLE[p->castling] ^ Z_CASTLE[0];
  while (rim) {
      int sq = pop_lsb(&rim);
      k ^= Z_PSQ[p->board[sq]][sq];
      p->board[sq] = EMPTY;
  }
  /* then &= INNER for all pcs[][], both occ[] and all */
  ```
  In `pos_make`: `if (!n->countdown) k ^= apply_drop(n);` and always `n->rkey = k ^ (n->ep >= 0 ? Z_EP[n->ep] : 0);`. `pos_set_fen` ignores the return value.
- **Risk:** a wrong key; `pos_verify` compares it with the scratch key after every move in the debug build. Bench does not change.
- **How to check it:** `python3 tests/test_perft.py build/trapdoor-debug --quick`, `python3 tests/fuzz.py build/trapdoor build/trapdoor-debug build/trapdoor-sanitize`, bench 118129, then the speed command.
- **Time:** code 15 min (ESTIMATE); about 1 min per run
- **Depends on:** nothing. S-08 changes the same function.

### S-03: the test for a lost king runs the whole hand-written eval
- **Status:** CONFIRMED (same output). Alone inside the noise: -0.12 % (-1.87 to +1.27) and -0.16 % (-2.64 to +2.36). Only searches shortly before the drop can gain.
- **Where:** src/eval.c:220-227 `eval`
- **What:** at countdown 1 to 3 with a king on the rim `eval` calls `eval_hand` and throws the score away unless a king is lost.
- **Why:** only the first step of `doomed()` is needed. 4.0 % of the evaluations run the hand eval, about 22 % in a search from countdown 12 (MEASURED). Instructions: no change on the 60 game positions, -6.1 % at countdown 12.
- **How to change it:**
  ```c
  static int king_doomed(const Pos *p, int c)
  {
      Bitboard k = p->pcs[c][KING] & RIM;
      int moves = (p->countdown + (c == p->side)) / 2;
      return k && moves < 2 && (!moves || rescue_cost(p, c, KING, lsb(k)) > moves);
  }
  ```
  In `eval`: `mine = king_doomed(p, p->side), other = king_doomed(p, !p->side)`; if one is set return `mine && other ? 0 : mine ? -KING_LOST_SCORE : KING_LOST_SCORE`.
- **Risk:** the rule then stands in `doomed()` and here, and `sort_record` in tools/nnuedata.c still asks `eval_hand`. Let `doomed()` call `king_doomed` too, so that one change moves all. Bench does not change.
- **How to check it:** tests/test_nnue.py on all builds, bench with the net 100755, then the speed command.
- **Time:** code 15 min (ESTIMATE); about 1 min per run
- **Depends on:** B-04 changes the same score. Do S-03 first, then B-04 in the new place.

### S-04: quiescence reads the hash table without a prefetch
- **Status:** CONFIRMED (the prefetch is missing). Alone inside the noise: -0.47 % (-5.27 to +1.85) and +2.01 % (+0.83 to +5.85); a second run with 30 rounds, disturbed at its end, gave -0.19 % and +0.21 % (-2.45 to +2.12).
- **Where:** src/search.c:808-810 `qsearch` (the read is at 773)
- **What:** `search` fetches the hash slot of the child before `pos_make`. `qsearch` does not, since the days when it had no hash table:
  ```c
  Pos c;
  pos_make(p, m, &c);
  nnue_prefetch(&c);
  ```
- **Why:** the first thing a child does is `tt_read`. The same prefetch in the main search gave +1.24 % and +1.77 % (docs/results.md), and `QsTT` costs 11 % NPS.
- **How to change it:** `if (opt_qs_tt) __builtin_prefetch(&tt[pos_key_after(p, m) & tt_mask]);` before `pos_make`, and `if (opt_qs_tt) __builtin_prefetch(&tt[pos_tt_key(&c) & tt_mask]);` after it, because the first guess is wrong for 10.8 % of these moves.
- **Risk:** none for the result. Bench does not change.
- **How to check it:** the speed command, with Hash 64 and once with Hash 256.
- **Time:** code 5 min; about 1 min per run
- **Depends on:** S-05 and S-06 are at the same places

### S-05: the prefetch in `search` fetches the wrong slot for many moves before the drop
- **Status:** CONFIRMED (counted). Alone inside the noise: +0.60 % (-0.42 to +1.93) and -0.25 % (-2.16 to +2.08).
- **Where:** src/position.h:87-97 `pos_key_after`; src/search.c:1120-1122 `search`
- **What:** `pos_key_after` leaves out lost castling rights, e.p., promotions and the drop.
- **Why:** 41.1 % of the moves before the drop get the wrong slot in game positions, 19.4 % in the bench positions, about 2 % after the drop (MEASURED). By cause: the drop 642,804, castling rights 137,246, promotions 127,426, e.p. 71,360.
- **How to change it:** one line after `pos_make(p, m, &c);`: `__builtin_prefetch(&tt[pos_tt_key(&c) & tt_mask]);`. The early guess stays.
- **Risk:** none for the result; +0.4 % instructions. Bench does not change.
- **How to check it:** the speed command on both sets.
- **Time:** code 2 min; about 1 min per run
- **Depends on:** measure together with S-04

### S-06: fetch the net's kept score before the move is made
- **Status:** PLAUSIBLE. No gain seen: -1.79 % (-4.02 to -0.04) and +1.11 % (-0.80 to +3.56). Leave it out unless a longer run shows one.
- **Where:** src/search.c:1121-1122, 809-810; src/nnue.h:116-122
- **What:** `nnue_prefetch(&c)` stands after `pos_make`, although the guessed key is known before it.
- **Why:** each evaluation reads this table first, and there are 0.8 to 0.9 per node.
- **How to change it:** split off `nnue_prefetch_key(uint64_t key)`, call it with `pos_key_after(p, m)` before `pos_make`, and keep the exact one after it.
- **Risk:** none for the result; +0.5 % instructions. Bench does not change.
- **How to check it:** the speed command, against a build with S-04 and S-05.
- **Time:** code 5 min; about 1 min per run
- **Depends on:** S-04, S-05

### S-07: `gen_noisy` walks over every pawn
- **Status:** CONFIRMED (same moves in the same order). Alone inside the noise: +0.10 % (-1.28 to +1.25) and +0.27 % (-4.91 to +4.24). It counts in the group S-02 to S-09.
- **Where:** src/movegen.c:90-137 `gen`
- **What:** for the noisy moves every pawn gets its captures, steps, masks and pins, and then only captures and promotions are kept.
- **Why:** most pawns can do neither. `gen_noisy` is 5 to 7 % of the profile. Instructions: -1.0 % on game positions.
- **How to change it:** before the pawn loop:
  ```c
  if (kind == NOISY) {   /* only pawns that can take or promote */
      Bitboard can = us == WHITE ? pmask >> 8 | (opp & ~FILE_A_BB) >> 9 | (opp & ~(FILE_A_BB << 7)) >> 7
                                 : pmask << 8 | (opp & ~FILE_A_BB) << 7 | (opp & ~(FILE_A_BB << 7)) << 9;
      if (p->ep >= 0)
          can |= PAWN_ATT[them][p->ep];
      pcs &= can;
  }
  ```
- **Risk:** a wrong shift loses captures, and perft does not see it, because it uses `gen_legal`. The bench, fuzz and symtest do. Bench does not change.
- **How to check it:** tests/test_bench.py and tests/fuzz.py, then the speed command.
- **Time:** code 10 min (ESTIMATE); about 1 min per run
- **Depends on:** nothing

### S-08: `pos_make` divides piece codes by 6 and writes every field twice
- **Status:** CONFIRMED (same output). Alone inside the noise: +0.42 % (-0.78 to +3.34) and +0.88 % (-0.31 to +3.01). It counts in the group S-02 to S-09.
- **Where:** src/position.c:50-68 `put_piece`, `remove_piece`; 144-210 `pos_make`
- **What:** the helpers split the piece code with `/ 6` and `% 6`, although `pos_make` knows both colours, and each call updates pcs, occ, all and board on its own.
- **Why:** it runs about once per node. Instructions: -1.0 % on game positions.
- **How to change it:** for the moving and the taken piece write the fields directly:
  ```c
  int pc = p->board[from], pt = pc - us * 6, taken = p->board[to];
  Bitboard fb = 1ULL << from, tb = 1ULL << to;
  if (taken != EMPTY) {
      k ^= Z_PSQ[taken][to];
      n->pcs[them][taken - them * 6] ^= tb;
      n->occ[them] ^= tb;
      n->halfmove = 0;
  }
  int npt = promo ? promo : pt, npc = us * 6 + npt;
  n->pcs[us][pt] ^= fb;
  n->pcs[us][npt] ^= tb;
  n->occ[us] ^= fb | tb;
  n->all = n->occ[0] | n->occ[1];
  n->board[from] = EMPTY;
  n->board[to] = (uint8_t)npc;
  k ^= Z_PSQ[pc][from] ^ Z_PSQ[npc][to];
  ```
  E.p., castling and the drop keep the helpers and run after it, as now.
- **Risk:** it needs legal moves (own piece moves, enemy piece is taken); all callers give those. Add an assert. Bench does not change.
- **How to check it:** as S-02
- **Time:** code 15 min (ESTIMATE); about 1 min per run
- **Depends on:** same function as S-02

### S-09: one slider lookup reads four arrays
- **Status:** CONFIRMED (same output). Alone inside the noise: -0.98 % (-3.60 to +1.52) and +0.32 % (-1.46 to +1.03). It counts in the group S-02 to S-09.
- **Where:** src/bitboard.h:35-52 `rook_att`, `bishop_att`; src/bitboard.c:143-162 `bb_init`
- **What:** mask, magic, bit count and table pointer are four arrays, so a lookup needs four addresses and `64 - bits`.
- **Why:** instructions -1.1 % on game positions (MEASURED).
- **How to change it:** `typedef struct { Bitboard mask; uint64_t magic, shift; const Bitboard *att; } Magic;`, arrays `ROOK_M[64]` and `BISHOP_M[64]` filled in `bb_init` right after `fill_table`, and `return m->att[(occ & m->mask) * m->magic >> m->shift];`.
- **Risk:** low; nothing may ask for attacks before `bb_init`, as now. Bench does not change.
- **How to check it:** `python3 tests/test_perft.py build/trapdoor`, tests/test_bench.py, then the speed command.
- **Time:** code 10 min (ESTIMATE); about 1 min per run
- **Depends on:** nothing

### S-10: the compiler puts a stack canary and a stack probe into every search node
- **Status:** CONFIRMED (seen in the disassembly, same output). No gain in time: +0.36 % (-1.04 to +1.14) and +0.01 % (-0.89 to +2.44) with 30 rounds. Not worth giving up the guards.
- **Where:** Makefile:35 `OPT`
- **What:** Apple clang turns on `-stack-protector` and `-fstack-check` by default. `search` and `qsearch` get both, `update`, `nnue_eval`, `has_legal` and the generators the canary.
- **Why:** instructions -2 % on game positions (MEASURED).
- **How to change it:** `OPT := -O3 -DNDEBUG -flto -fno-stack-protector -fno-stack-check`. On Linux with gcc also `-fno-stack-clash-protection`.
- **Risk:** the release build no longer notices a stack overflow. The depth is bounded by MAX_PLY, the frames are under 8 kB and the helper stacks 16 MB. Debug and sanitize builds keep their guards. Bench does not change.
- **How to check it:** `otool -tV build/trapdoor | grep -c stack_chk_fail` is 0, bench 118129, then the speed command with `--rounds 24`.
- **Time:** code 2 min; about 2 min per run
- **Depends on:** S-11 removes the same probe, so do not add the two gains

### S-11: the frames of `search` and `qsearch` are larger than 4 kB
- **Status:** CONFIRMED (same output). At the edge of the noise: +1.28 % (-0.20 to +3.40) and +0.84 % (+0.32 to +2.13); on top of S-10, with 30 rounds, +0.94 % (-0.52 to +3.07) and +0.55 % (+0.32 to +1.55).
- **Where:** src/position.h:28 `MAX_MOVES 512`; src/search.c:763-764, 927-928, 1060
- **What:** `Move ml[512]; int64_t sc[512]` make 5,424 bytes in `qsearch` and 7,840 in `search`. Above 4 kB clang calls a stack probe through a pointer.
- **Why:** the largest number of legal moves found by a long search over positions was 218, the number in the comment there. Half the space is enough.
- **How to change it:** `MAX_MOVES 256` and `caps[128]` (at most 16 pieces with 8 captures each). docs/design.md:26 names the 512.
- **Risk:** `search` then sits 16 bytes under the limit. One new local variable brings the probe back without a sign. Bench does not change.
- **How to check it:** `objdump -d build/trapdoor | grep -A12 '<_search>:'` shows no `blr x16`; tests/fuzz.py on the sanitize build.
- **Time:** code 5 min; about 1 min per run
- **Depends on:** S-10. It gives a little even without the probe, so it can also stand alone.

### S-12: `make pgo` builds an engine that is slow with a net
- **Status:** CONFIRMED in instructions. MEASURED: the present PGO build is 35 % slower than the release build on the bench positions and 30 % slower on game positions, with the net. Trained with a net of random weights it is +0.94 % (-1.55 to +2.53) and +3.31 % (+1.52 to +5.11) against release.
- **Where:** Makefile:94-108 target `pgo`; README.md:77-86
- **What:** the training run is `$(BUILD)/trapdoor-instr bench`, which never loads a net. The profile says that src/nnue.c is never used, and clang builds it as cold code.
- **Why:** instructions for `go nodes 1000000` with the net (MEASURED): release 4,156 million, `make pgo` 6,176 million (+49 %); after the drop 3,484 against 6,379 (+83 %). A training run with random weights gives 4,160 and 3,500, so in instructions it only removes the trap. With a real net docs/results.md has +3.27 %, and that work is planned there.
- **How to change it:** a script tools/pgo_script.py that writes build/random.nnue with the writer in tests/test_nnue.py (`Net(256, 1)`) and prints `bench`, `setoption name EvalFile`, then 8 openings and 4 late positions with `go nodes 60000`. The `pgo` target feeds that to the instrumented engine. Take a real net in place of the random one if a path is given. Check that the output has no `info string error`, or the trap comes back unseen. Until then README.md:86 needs the warning "slow with a net".
- **Risk:** `make pgo` then needs Python. If PGO builds ever play matches, tools/freeze.sh must build them too. Bench does not change.
- **How to check it:** `build/trapdoor-pgo bench` = 118129, then the speed command: release against PGO, not slower.
- **Time:** code 30 min (ESTIMATE); about 1 min per run
- **Depends on:** the planned PGO work with the net; this is its first step

### S-13: `tools/speed.py` measures the net almost only before the drop
- **Status:** CONFIRMED
- **Where:** tools/speed.py:35-38 `bench_fens`; src/uci.c:252-266 `SEARCH_BENCH`; the comment in src/nnue.c:55-58; docs/design.md:403-406
- **What:** the tool searches the bench positions to a fixed depth. The nodes pile up in the full boards, and one position (the known castling test position) has 2.15 of 4.41 million nodes. It also skips the start position, because that entry is a macro and not a string: 11 positions, while docs/results.md says 12.
- **Why:** MEASURED with counters:

  | | Bench positions | 60 game positions at 50,000 nodes |
  |---|---|---|
  | First-layer sums after the drop | 6-8 % | 85 % |
  | Evaluations answered by the table of kept scores | 17 % | 33-40 % |

  A change that helps the longer part of the game looks like nothing.
- **How to change it:** options `--fens FILE` and `--nodes N` (`go nodes N` in place of `go depth`), and a file tests/fixtures/speed_fens.txt with 60 searched positions of data/v2, one per game, phases as they occur. Leave the start position out and write 11 in docs/results.md:123-124 and 219-220: with it the sums change (3,794,061 to 4,135,132 for m5b), and old numbers could not be compared. In nnue.c and design.md add the second number next to the 18 %, and drop "quiescence has no hash table".
- **Risk:** none for the engine. Old and new percentages cannot be compared.
- **How to check it:** an engine against itself: identical nodes, and the interval contains 0. Seen here with a copy of the tool that had these two options: -0.28 % (-2.84 to +0.90).
- **Time:** code 30 min (ESTIMATE); about 1 min
- **Depends on:** nothing. Do it before S-01 to S-11.

### S-14: the larger table of kept scores was judged on short searches
- **Status:** PLAUSIBLE. No gain with one thread at 1 million nodes on 12 game positions, 20 rounds: 2^19 -0.61 % (-2.72 to +1.79), 2^20 -0.40 % (-2.72 to +1.40). A first run with 8 rounds had shown +2.68 % for 2^19. Eight threads were not measured.
- **Where:** src/nnue.h:117 `NN_KEPT_SIZE`; docs/results.md, "Tried and not used"
- **What:** 2^20 entries lost 2.5 % on 300 positions at depth 10.
- **Why:** those runs had little to win: 0.7 % fewer evaluations. At 1 million nodes per position it is 7.2 to 7.9 % fewer (MEASURED; 2^19: 4.3 to 4.8 %). A match at 5+0.05 searches roughly a million nodes per move (ESTIMATE), and 8 threads share the table.
- **How to change it:** one number, `1 << 19` or `1 << 20`.
- **Risk:** 8 MB in place of 2 MB compete with the hash table for the L2 cache. Bench does not change.
- **How to check it:** game positions with `go nodes 1000000` (S-13), one thread, and `Threads` 8 at a fixed time. Keep it only if neither is slower.
- **Time:** code 1 min; about 10 min (ESTIMATE)
- **Depends on:** S-13

### S-15: every engine process has its own copy of the net
- **Status:** PLAUSIBLE. One engine alone is not slower: +0.74 % (-0.81 to +1.47) and -0.75 % (-2.26 to +1.47). Many engines at once were not measured.
- **Where:** src/nnue.c:41 `ft`, 145-205 `nnue_load`, 64-70 `nnue_unload`
- **What:** the first layer (4.3 MB) is copied into memory of each process. Six cores share one L2 cache here (16 MB for the fast cores), so 17 data generators push each other's copies out.
- **Why:** the file holds the rows exactly as the engine uses them. With `mmap(PROT_READ, MAP_SHARED)` all processes share the same pages and cache lines. Memory of one engine with Hash 1: 18.6 MB before, 10.2 MB after (MEASURED). The gain with many engines was not measured.
- **How to change it:** map the file in `nnue_load`, let `ft` point into the mapping, copy the rest as now, `munmap` in `nnue_unload`. Keep all checks.
- **Risk:** a file that is overwritten in place while an engine runs gives wrong evals without a message, and a file that is cut short kills the engine (both seen). Replacing by rename is safe, which is what the tools do; `cp new old` is not. With the vectors of S-01 declared `aligned(32)` the sanitize build stops on a misaligned load, because the rows start 48 bytes into the file: use `aligned(2)`, or a new file version with a header of 64 bytes. On Linux it needs S-19.
- **How to check it:** one engine: the speed command, not slower. Then 17 engines at once on different openings, `go nodes 2000000` ten times each, order old, new, new, old: the same moves and less user time for the new one in both runs. tests/test_nnue.py on all builds, also together with S-01.
- **Time:** code 1 h (ESTIMATE); measuring about 5 min
- **Depends on:** S-01 (the pair must be tested), S-19 on Linux

### S-16: `match.py` starts a thread for every line an engine prints
- **Status:** CONFIRMED
- **Where:** tools/match.py:95-107 `Player.wait_for`, called per line by `bestmove` (117-128)
- **What:** `dog = threading.Timer(self.timeout, ...)`; a Timer is a thread, and a move has about 18 lines.
- **Why:** MEASURED over 641 plies on the node clock: 11.04 million instructions per ply in the runner, 6.5 % of all work; with one watchdog 2.89 million, 1.8 %.
- **How to change it:** one daemon thread per worker process that looks every 0.25 s at a dict `player -> deadline` and kills the engine whose time is over (`p.hung = True; p.proc.kill()`). Set the deadline once per `go` in `bestmove`, not once per line, which also fixes B-20.
- **Risk:** a hung engine is stopped up to 0.25 s later. Bench does not change.
- **How to check it:** With the deadline still set per line the suite passed here, also together with S-17. To run with the deadline per `go`: `python3 tests/test_match.py build/trapdoor` passes. A fake engine that hangs, one that closes its output and one that prints for ever end as "no reply" or "engine exited". A node-clock match with `--json` gives the same games before and after.
- **Time:** code 20 min (ESTIMATE); 300 pairs before and after, about 1.5 min each
- **Depends on:** B-20, same lines. match.py has changed since the start commit (`--state`).

### S-17: the referee makes all legal moves twice per ply
- **Status:** CONFIRMED
- **Where:** tools/match.py:153-205 `play_game`; oracle/trapdoor.py:341-381
- **What:** `game.status()` builds every child position to see whether a move exists, then `game.push_uci()` builds them again to find the move.
- **Why:** MEASURED on top of S-16: 2.89 to 1.77 million instructions per ply. That is 0.7 % of all work at the node clock and more in very fast matches.
- **How to change it:** in match.py wrap `td.Position.legal_children` with a memory of one position, compared by identity. The oracle file stays as it is.
- **Risk:** importing match.py then changes the oracle for the whole process, also in tests/test_match.py, whose replay should use the untouched one. If "the referee is the oracle" matters more than 0.7 %, leave this out.
- **How to check it:** the same games in `--json` before and after (seen on 8 games).
- **Time:** code 10 min (ESTIMATE); 3 min
- **Depends on:** S-16

### S-18: more workers for matches on the real clock
- **Status:** PLAUSIBLE
- **Where:** docs/testing.md:287-288; tools/match.py:302
- **What:** the rule is half the cores, because a game runs two engines. But an engine does not think on the other side's time: its CPU time stands still after `bestmove` (MEASURED: 0:00.12, and 0:00.12 three seconds later). So 9 workers leave about half of the 18 cores idle.
- **Why:** real-clock tests are the slowest step (0.8 games/s). 15 workers could play up to 1.7 times as many games (ESTIMATE from the count).
- **How to change it:** no code. Measure, then write the number into docs/testing.md.
- **Risk:** this changes the instrument, and the rule "half the cores" is the owner's, so it is the owner's decision. Only 6 of the 18 cores are fast, and more engines share the caches. Results from 9 and 15 workers may not be pooled.
- **How to check it:** one engine against itself, 200 pairs at `--clock 5+0.05`, once with 9 and once with 15 workers: no time forfeit, and nodes per move not more than about 3 % lower. Then the same known pair of engines twice per worker count; the two results of one count must differ as little as with 9.
- **Time:** no code; about 8 min for the first part, about 1 h for the second (ESTIMATE from 0.8 games/s)
- **Depends on:** nothing

### S-19: the engine should not compile on Linux with glibc
- **Status:** PLAUSIBLE (read; there is no Linux machine here)
- **Where:** Makefile:34 `-std=c11`; src/search.c:272-277, 1250; src/uci.c:62, 453, 723; src/datagen.c:138
- **What:** no file asks for POSIX. With `-std=c11` glibc hides everything that is not ISO C.
- **Why:** `CLOCK_MONOTONIC` is then undeclared, which is an error in every compiler; `clock_gettime`, `nanosleep`, `strdup`, `strtok_r` and `flockfile` are implicit declarations. README.md names gcc, and docs/testing.md:299 gives a Linux command.
- **How to change it:** `-std=gnu11`.
- **Risk:** none expected on macOS. Bench does not change.
- **How to check it:** on a Linux machine `make release && build/trapdoor bench` prints 118129.
- **Time:** code 1 min; a few minutes on any Linux machine
- **Depends on:** nothing. Needed before any rented Linux box.

### S-20: no huge pages for the hash table on Linux
- **Status:** PLAUSIBLE (read only)
- **Where:** src/search.c:279-291 `tt_resize`
- **What:** `calloc(n, sizeof(TTSlot))`: 64 MB are 16,384 pages of 4 kB, more than the TLB holds.
- **Why:** where transparent huge pages are set to `madvise`, the program has to ask. Nothing to gain where the setting is `always`, and nothing on macOS.
- **How to change it:** under `#ifdef __linux__`: `aligned_alloc(2 << 20, size)` with the size rounded up to 2 MB, `madvise(tt, size, MADV_HUGEPAGE)`, `memset`.
- **Risk:** the whole table is written at the start. Bench does not change.
- **How to check it:** on Linux `cat /sys/kernel/mm/transparent_hugepage/enabled`, then `grep AnonHugePages /proc/PID/smaps_rollup` above 60 MB during a search, then the speed command with Hash 256.
- **Time:** code 15 min (ESTIMATE); 2 min
- **Depends on:** S-19; I-07 changes the same allocation

### S-21: one instruction in place of three in the first small layer on newer x86
- **Status:** PLAUSIBLE (compiled, never executed)
- **Where:** src/nnue.c:439-460 `layer1`, the AVX2 branch
- **What:** `maddubs`, `madd` with ones and `add` for every 32 weights.
- **Why:** AVX512-VNNI (Cascade Lake, Zen 4 and later) and AVX-VNNI (Alder Lake and later) do it with `dpbusd`. The result is the same, because the inputs are 0 to 127. The layer is about 9 % of the time on this Mac.
- **How to change it:** `#if defined(__AVX512VNNI__) && defined(__AVX512VL__)` use `_mm256_dpbusd_epi32`, `#elif defined(__AVXVNNI__)` use `_mm256_dpbusd_avx_epi32`, else as now. `-march=native` picks it.
- **Risk:** none on Apple silicon, where the branch is not compiled.
- **How to check it:** on such a CPU `python3 tests/test_nnue.py build/trapdoor build/trapdoor-plain`, `objdump -d build/trapdoor | grep -c dpbusd` above 0, then the speed command.
- **Time:** code 15 min (ESTIMATE); 2 min on the box
- **Depends on:** S-19 and an x86 machine

### S-22: the trainer computes the first small layer for all 8 stacks and uses one
- **Status:** PLAUSIBLE (read; PyTorch is not installed here)
- **Where:** tools/train.py:212-227 `Net.forward`
- **What:** `h1 = (x @ self.steps(self.w1, QB).reshape(STACKS * L1, -1).T).view(n, STACKS, L1)[pick, stack]`: 65,536 multiplications per position, 7 of 8 thrown away.
- **Why:** a training run takes about 56 min.
- **How to change it:** inside `forward`: `o = torch.argsort(stack)`, split `x[o]` by the counts per stack, one product per stack, `torch.cat`, and put the result back in the old order. Do not sort in `Batches.make`: the export check and `compare` rely on its order, and the run would fail at its end.
- **Risk:** the part sizes differ in every batch, and PyTorch's MPS backend builds a graph per tensor shape, so it can also get slower (from knowledge of the backend, not run). Measure this first. The net will not be bit-identical.
- **How to check it:** old and new `forward` differ by less than 1e-5 on one batch. Then `python3 tools/train.py run PACK --name t --limit 5000000 --epochs 2 --k 200` before and after: positions per second.
- **Time:** code 45 min (ESTIMATE); a few minutes
- **Depends on:** I-14 changes the same function

### S-23: `bench` counts 832 MB of clearing in its nps
- **Status:** CONFIRMED
- **Where:** src/uci.c:268-288 `cmd_bench`
- **What:** the clock runs over 13 clears of the 64 MB table.
- **Why:** a constant part makes a slowdown look smaller. The -11.3 % for `QsTT` in docs/results.md came from this clock, so the true cost is larger. Its real-clock match stands.
- **How to change it:** add up `now_s() - t0` around `search_run` alone.
- **Risk:** nps before and after cannot be compared. The nodes stay 118129.
- **How to check it:** with the net, `Hash` 16 and 64 give about the same nps on an idle machine.
- **Time:** code 2 min; 2 min
- **Depends on:** S-25 moves page faults into the first search

### S-24: data generation searches positions where the move is forced
- **Status:** CONFIRMED (counted), value small
- **Where:** src/datagen.c:107-114 `play`; src/search.c:1371
- **What:** with a node limit a position with one legal move gets the full 10,000 nodes.
- **Why:** 1.21 % of the searches of data/v2 are positions in check with one legal move, which the trainer drops anyway (tools/nnuedata.c:132). Another 1.26 % are not in check and are training positions, so they must stay.
- **How to change it:** a word `forced` for the command: with one legal move and in check, play it, repeat the last score of the same side and set depth 1.
- **Risk:** the hash table is kept between moves, so the skipped search also prepared the next one. The data changes: only for a new set, recorded in meta.json.
- **How to check it:** tests/test_datagen.py with the word, and positions per second of two runs of 3,400 games.
- **Time:** code 30 min (ESTIMATE); 3 min
- **Depends on:** only together with other generator changes (I-13)

### S-25: engines clear an empty hash table at the start
- **Status:** CONFIRMED (same output), value small
- **Where:** src/search.c:293-305 `search_clear`; src/uci.c:663, 857
- **What:** `setoption EvalFile` and `ucinewgame` write 64 MB of zeros over a table that is empty since `calloc`.
- **Why:** match.py starts two engines per pair, and the suites start thousands. Memory touched at the start: 84.7 MB before, 17.6 MB after (MEASURED).
- **How to change it:** a flag `tt_used`, set at the top of `search_run`, cleared in `tt_resize` and `search_clear`; `memset` only if it is set.
- **Risk:** the pages are then touched during the first search, so a little of the cost moves onto the clock of the first game, for both sides. Bench does not change.
- **How to check it:** tests/test_bench.py and tests/test_datagen.py; then the time of tests/test_match.py.
- **Time:** code 5 min; two runs of the suite, 15 s each
- **Depends on:** I-07 writes the whole table at the start and cancels this

## I: Ideas for more playing strength

No match was played, so no item here has an Elo number. CONFIRMED means that the mechanism was seen in a run and that a prototype does what the text says. Every prototype was built at the start commit, compiles without a warning and gave bench 118129 (100755 with the net) with its option off, unless the item says otherwise. The prototypes are not kept, so the code that matters is in the item. All of them touch src/search.c, which has changed since the start commit (ThreatHist), so the line numbers have moved.

### I-01: the training target needs one K per phase, not K 200 for everything
- **Status:** CONFIRMED for the fault in the target; nothing was trained
- **Where:** tools/nnuedata.c:281-306 `nd_batch` (target in 304); tools/train.py:350-352 `loss_of`, 488
- **What:** the score part of the target is `1 / (1 + exp(-score / k))` with the same k for every position:
  ```c
  target[i] = w / (1.0f + expf(-(float)s->score / k)) + (1.0f - w) * s->result * 0.5f;
  ```
- **Why:** MEASURED on whole shards of data/v2, the K that fits the game results best (two independent fits agree within about 15 %):

  | Positions | Best K | Error at that K x 1000 | Error at K 200 x 1000 |
  |---|---|---|---|
  | countdown 12-9 | 101-103 | 58-64 | 68-75 |
  | countdown 4-1 | 94 | 32-37 | 42-47 |
  | after the drop, 16-20 pieces | 89 | 26.4 | 36.4 |
  | 9-10 pieces | 162 | 15.4 | 14.8 |
  | 6 pieces | 293 | 16.4 | 21.5 |
  | 5 pieces | 414 | 18.3 | 36.2 |
  | 4 pieces | 679 | 25.9 | 85.4 |

  So +200 before the drop is worth as much as about +320 with nine or ten pieces, and +500 with four pieces is usually a draw. The search compares leaves on both sides of the drop and before and after trades, so it prefers the wrong ones. One other global K was tried already (400 against 200: +3.24 +/- 6.63, NULL); one per phase was not.
- **How to change it:** `train.py run --calibrate`:
  1. nnuedata.c: a function `group_of(countdown, pieces)` with 14 groups: the four stacks before the drop from `nn_stack`, and ten by pieces after it: up to 3, 4, 5, 6, 7-8, 9-10, 11-12, 13-15, 16-20, 21 and more. Export `nd_groups(samples, idx, n, group[])`.
  2. `nd_batch` takes `const float *k` and uses `k[group_of(s->countdown, np)]`.
  3. train.py: `fit_k` takes up to 4 million training positions without check and with a score under 3,000 cp, and picks for each group the width from `np.geomspace(40, 1500, 120)` with the smallest log loss against the results. A group with fewer than 5,000 positions keeps `--k`.
  4. Print the 14 values and store them in the recipe. Without the flag all 14 are `--k`.
  The model side stays `sigmoid(cp / 200)`.
- **Risk:** the net's centipawns move against today's: a score of 100 becomes about 200 before the drop, 65 with six pieces and 28 with four. The margins of RFP, futility and delta and the 64 cp cap of the correction history stay as they are, so they get tighter before the drop and looser in small endings. If the match is a loss, repeat it with I-08 (`MarginPct`) before calling it REJECTED. The `decided` rule of the data generator (1,000 cp) will fire less often in small endings. `--resume` of an older run stops, because the recipe has a new key. Bench does not change (no engine code).
- **How to check it:** the control exists (same data, K 200, 20 epochs): nets/v2k200_0b4995467b97.nnue.
  `python3 tools/train.py pack data/v2 data/v2b.pack`, then
  `python3 tools/train.py run data/v2b.pack --name v2cal --k 200 --epochs 20 --calibrate`, then
  `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed2_20k.epd --pairs 10000 --go "go nodes 50000" --workers 0 --sprt 0 4 --a-opt EvalFile=nets/v2cal_HASH.nnue --b-opt EvalFile=nets/v2k200_0b4995467b97.nnue`.
  Pass: ACCEPT H1. The validation loss says nothing here, because the target changes.
- **Time:** code 1 h (ESTIMATE; a prototype was written here); training about 56 min (docs/results.md, the control), match up to 50 min (ESTIMATE, 5 min per 1,000 pairs, docs/plan_m6.md), packing not measured
- **Depends on:** B-21 first (default K). Best before the v3 net. I-08 waits for this one.

### I-02: 3,000 pairs are too few for the gains that are left
- **Status:** CONFIRMED (computed from the recorded results)
- **Where:** tools/campaign.py:56-72 `INSTRUMENT_M8["max_pairs"]`; docs/results.md, "Search round two (M8)"
- **What:** 12 of the 14 M8 tests ended NULL at the cap. The error there is +/- 3.4 to 3.5 Elo, as large as the gains one looks for.
- **Why:** if each test had kept its rate up to 10,000 pairs, 6 of the 12 would have reached a bound: QsTT (LLR +6.2), SingDouble (+6.7) and HistPrune (+4.6) upwards, TTEval (-5.6), NullR (-5.2) and Improving (-8.0) downwards. ESTIMATE, because the rates are uncertain. The M4 campaign had a cap of 20,000 and needed 9,000 to 11,000 pairs for IIR, ContHist, CaptHist and Delta, all CONFIRMED.
- **How to change it:** `"max_pairs": 10000` for the next campaign, with a new state file, because the cap is part of the instrument.
- **Risk:** a real NULL takes about 42 min in place of 12.5. Do not add new pairs to old ones.
- **How to check it:** the next campaign has fewer NULLs than 12 of 14.
- **Time:** code 1 min; measuring up to 42 min per test (ESTIMATE from 12.5 min per 3,000 pairs)
- **Depends on:** I-03 (new openings), so that the instrument changes once and not twice

### I-03: openings that are not decided already
- **Status:** CONFIRMED (counted in finished matches); the tool is not written
- **Where:** tools/gen_openings.py:34-58; openings/trapdoor_2-6_seed2_20k.epd
- **What:** an opening is the start position plus 2 to 6 random moves. Finished games are left out, lopsided ones are not.
- **Why:** both openings of a pair are then won by the same colour, and the pair says nothing. The pairs of runs/m8_bundle.json, split by the net's static score of the opening (MEASURED):

  | Score of the opening | Pairs that end 1-1 | LLR per 1,000 pairs |
  |---|---|---|
  | up to 200 cp | 61.1 % | 1.60 |
  | more than 200 cp | 93.7 % | 1.04 |
  | all 2,135 pairs | 73.4 % | 1.39 |

  38 % of the first 3,000 openings are beyond 200 cp by static score, 20 % beyond 300. The gain is about 15 % fewer pairs per decision. A second count with searched scores over six matches gave about 25 %, within wide errors.
- **How to change it:** new options `--engine build/trapdoor --net FILE --nodes 20000 --max-cp 200`. Before a FEN is kept, send `position fen` and `go nodes`, read the last `score`, and skip it above the limit or at a mate score. Use `tt_key()` for duplicates (B-14). Write a new file, openings/trapdoor_2-6_seed3_bal200.epd.
- **Risk:** a new file is a new instrument. Elo on it is larger for the same change, so nothing may be pooled or compared with old rows, and a running campaign must finish on its old file.
- **How to check it:** `node_match` with `--openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 3000 --b-opt QsTT=false --b-opt SingDouble=false --b-opt HistPrune=false`. Pass: the share of 1-1 pairs falls from 73 % to about 60 %.
- **Time:** code 30 min; writing 20,000 openings a few minutes on one core; check 12.5 min (all ESTIMATE from rates in docs/results.md)
- **Depends on:** B-14. Do it before the next campaign, not during one.

### I-04: `BadCaptLast`: captures that lose material after the quiet moves
- **Status:** CONFIRMED for the mechanism, gain unknown
- **Where:** src/search.c:583-587 `score_moves`, 570 `QUIETS_FROM`, 1078-1100 the move loop
- **What:** every capture scores above the killers and all quiet moves, also a queen that takes a defended pawn. SEE prunes (up to depth 6, and only below -100 x depth), but it never orders.
- **Why:** counted at depth 3 and more, non-PV, not in check, without the hash move (MEASURED, 11 bench positions, 400,000 nodes each, net):

  | | Losing captures searched | of them raise alpha | First quiet move after one raises alpha |
  |---|---|---|---|
  | before the drop | 22,932 | 8.1 % | 22.6 % |
  | after the drop | 11,150 | 5.2 % | 14.1 % |

  The subtrees of these captures hold about 9.6 % of all nodes.
- **How to change it:** option `BadCaptLast`, off by default. SEE runs only when the turn of a capture has come. After the first `m = i < n ? pick(ml, sc, n, i) : 0;`:
  ```c
  while (opt_bad_capt && !guard && !in_check && stage == GEN_QUIET && m &&
         sc[i] >= (int64_t)QUIETS_FROM * 32768 && !MOVE_PROMO(m) && !see_ge(p, m, 0)) {
      sc[i] -= (int64_t)20000000 * 32768;
      m = pick(ml, sc, n, i);
  }
  ```
  The prototype had no `!in_check`; without it a node in check demotes only if it has a hash move.
- **Risk:** more SEE calls, so NPS can fall. A capture by a piece that falls at the drop anyway now waits behind all quiet moves. If the match is a NULL, try `p->countdown == 0 || p->countdown > 4` once.
- **How to check it:** Tactics at 20,000 nodes with the option on: 212 of 212 without a net and 210 with it (unmodified: 210); `symtest 100 1` without a failure (MEASURED). `node_match --pairs 10000 --a-opt BadCaptLast=true`, pass ACCEPT H1; then `clock_match --pairs 3000 --a-opt BadCaptLast=true`, pass: the Elo interval does not lie below 0.
- **Time:** code 20 min (ESTIMATE); node clock up to 42 min, real clock about 2.1 h
- **Depends on:** before I-05 (same loop)

### I-05: `LMRCapt`: reduce late captures too
- **Status:** CONFIRMED for the mechanism, gain unknown
- **Where:** src/search.c:1157 `search`
- **What:** `if (opt_lmr && depth >= 3 && searched >= 3 && quiet && ...)`: only quiet moves are reduced. The tenth capture of a node gets the full depth.
- **Why:** moves from the fourth on, not in check, no check given, no promotion (MEASURED as in I-04):

  | | Moves | Raise alpha | Nodes per move |
  |---|---|---|---|
  | captures before the drop | 20,595 | 1.3 % | 26.4 |
  | quiet moves before the drop | 362,292 | 0.5 % | 5.1 |
  | captures after the drop | 990 | 2.0 % | 31.5 |
  | quiet moves after the drop | 380,818 | 0.6 % | 7.4 |

  Before the drop 98.7 % of the late captures fail at full depth. Against it: they raise alpha 2.6 times as often as late quiet moves, and they hold only about 13 % of the nodes, so the saving has a limit.
- **How to change it:** option `LMRCapt`, off by default, next to the reduction of quiet moves:
  ```c
  if (opt_lmr_capt && opt_lmr && !guard && depth >= 3 && searched >= 3 && !quiet &&
      !MOVE_PROMO(m) && !in_check && !gives_check) {
      int to = MOVE_TO(m), victim = p->board[to] == EMPTY ? PAWN : p->board[to] % 6;
      int adj = S->capt_hist[p->board[MOVE_FROM(m)]][to][victim] / 4096;
      R = LMR[depth < 64 ? depth : 63][searched < 64 ? searched : 63] - 1 - pv_node;
      R -= adj > 1 ? 1 : adj < -1 ? -1 : adj;
      R = R > nd - 1 ? nd - 1 : R;
      R = R < 0 ? 0 : R;
  }
  ```
  The search at full depth after a fail high is there already.
- **Risk:** a deep sacrifice is seen later.
- **How to check it:** Tactics at 20,000 nodes with the option on: 212 of 212 without a net and 211 with it (unmodified: 210); `symtest 100 1` without a failure (MEASURED). `node_match --pairs 10000 --a-opt LMRCapt=true`, pass ACCEPT H1. If I-04 was accepted, set `BadCaptLast=true` on both sides.
- **Time:** code 15 min (ESTIMATE); node clock up to 42 min, real clock only if it passes
- **Depends on:** I-04 first: with losing captures last, more captures count as late

### I-06: `QsCorr`: the correction history for the stand-pat score of quiescence
- **Status:** CONFIRMED for the mechanism, gain unknown
- **Where:** src/search.c:787 `qsearch`, against 948-952 `search`
- **What:** the main search moves the eval by up to 64 cp from the correction history. One ply further down the same position is judged without it: `best = stand = eval(p, &S->nn, ply);`
- **Why:** mean distance between eval and search score, capped at 300 cp (MEASURED as in I-04): depth 1-2 62.8 cp raw and 57.5 cp corrected, depth 3-5 84.6 and 75.4, depth 6 and more 86.7 and 77.0. So the error is 8 to 11 % smaller at main-search nodes. Quiescence nodes were not measured. CorrHist itself gave +13.28 Elo.
- **How to change it:** option `QsCorr`, off by default: put lines 950-951 into a helper `corrected(S, p, e)` and use it on `stand`.
- **Risk:** the table then learns partly from itself: the update takes `best - raw eval`, and `best` already holds the correction of the child. MEASURED on 14 positions at 90,000 nodes: the mean entry grows from 27.6 to 31.2 cp, in 12 of the 14. The cap of 64 cp limits it. One more table lookup per node, so NPS can fall.
- **How to check it:** Tactics at 20,000 nodes with the option on: 212 of 212 without a net and 211 with it (unmodified: 210); `symtest 100 1` without a failure (MEASURED). `node_match --pairs 10000 --a-opt QsCorr=true`, pass ACCEPT H1; then `clock_match --pairs 3000 --a-opt QsCorr=true`.
- **Time:** code 10 min (ESTIMATE); node clock up to 42 min, real clock about 2.1 h
- **Depends on:** I-10 (`CorrKing`) touches the same table; put that one first or into the same bundle

### I-07: `TTBucket`: four hash slots per key, and entries from earlier moves go first
- **Status:** CONFIRMED for the mechanism, gain unknown
- **Where:** src/search.c:461-492 `tt_read`, `tt_store`, `tt_store_qs`; 279-292 `tt_resize`; 216 `TTEntry.unused`
- **What:** there is one slot per key. A main-search entry always overwrites another position, whatever the depths are. A quiescence entry never overwrites a main-search entry, also not one from ten moves ago.
- **Why:** MEASURED at 400,000 nodes per position:

  | Hash | Stores that overwrite another position | of all stores, the lost entry was deeper |
  |---|---|---|
  | 1 MB (6 nodes per slot) | 39.0 % | 11.9 % |
  | 64 MB (0.1 nodes per slot) | 0.8 % | 0.2 % |

  And over one game at 500,000 nodes per move, the share of quiescence stores that find a deeper entry in their slot:

  | Move | Hash 16 | Hash 64 |
  |---|---|---|
  | 1 | 4.7 % | 2.7 % |
  | 11 | 49.4 % | 17.9 % |
  | 21 | 76.7 % | 32.2 % |
  | 40 | 96.1 % | 54.0 % |

  Nearly all of these come from earlier moves. `QsTT` costs 11 % NPS, and an entry that cannot be stored is paid for without a return. The matches so far ran with so few nodes per slot that they cannot have shown this. Long searches and 8 threads do.
- **How to change it:** option `TTBucket`, off by default.
  1. `aligned_alloc(64, size)` plus `memset` in `tt_resize`, so four slots fill one cache line and the present prefetch covers them.
  2. Use `unused` as `gen`, a counter that `search_run` raises before the helpers start.
  3. Read: look for the key in the four slots of `key & tt_mask & ~3`.
  4. Store: the slot with the same key, else the one with the smallest `depth - 8 * (uint8_t)(gen now - gen of the entry)`. A depth-0 entry takes only a slot whose value is 0 or less.
  5. Same key: keep the old entry if `depth < e.depth && (bound != BOUND_EXACT || depth <= 0)`, and give it the new `gen`. The prototype lacked the second half, and an exact quiescence entry replaced a deeper one 334 times in 23 searches.
- **Risk:** a miss reads four slots, in one cache line. The threads share the table without locks: `make race` and tests/test_threads.py must pass with the option on; neither was run. Writing the whole table at the start works against S-25.
- **How to check it:** Tactics at 20,000 nodes with the option on: 212 of 212 without a net and 210 with it (unmodified: 210); `symtest 100 1` without a failure (MEASURED). `node_match --pairs 10000 --a-opt TTBucket=true --a-opt Hash=1 --b-opt Hash=1`, pass ACCEPT H1; the same without the two `Hash` options must not be a loss; then `clock_match --pairs 3000 --a-opt TTBucket=true --a-opt Hash=4 --b-opt Hash=4`.
- **Time:** code 1 h (ESTIMATE); node clock up to 42 min twice, real clock about 2.1 h
- **Depends on:** S-04 and S-05 change the same prefetch, S-25 and S-20 the same allocation

### I-08: `MarginPct`: the pruning margins still belong to the hand-written eval
- **Status:** PLAUSIBLE
- **Where:** src/search.c:183-186 `RFP_MARGIN` 80, `FUT_MARGIN` 150, `DELTA_MARGIN` 200
- **What:** the values came from another engine and were accepted before the tuned eval and before the net. M8 repeated rejected options with the net, not the margins. `FUT_MARGIN` was tested in part, because FutDepth passed with it.
- **Why:** mean distance between eval and search score (MEASURED as in I-06): with the net 62.8 cp at depth 1-2 and 84.6 at depth 3-5, with the tuned hand eval 51.9 and 67.9. So 21 to 25 % more, which speaks for wider margins. The two columns come from different trees, so this is a hint.
- **How to change it:** spin option `MarginPct` (25 to 300, default 100) that scales the three values. `FUT_STEP` stays, because its tuning is planned already; so at depth 4 a value of 125 widens futility by 8 % only.
- **Risk:** wider margins mean more nodes per depth.
- **How to check it:** `node_match --pairs 10000 --a-opt MarginPct=125`, pass ACCEPT H1. If it wins, try 150; if it loses clearly, 80. Stop after three matches.
- **Time:** code 10 min (ESTIMATE); up to 42 min per value
- **Depends on:** after I-01 and the next net, which change the size of a centipawn

### I-09: test `PruneGuardCD=2` again, now with the net
- **Status:** CONFIRMED for the two misses, gain unknown
- **Where:** src/search.c:84-85 `opt_guard_cd`; tests/test_tactics.py; Makefile target `test`
- **What:** nothing in the project runs the tactics with the net. With nets/v12k200_df2c80e038b1.nnue the engine solves 210 of 212 at 5,000, 20,000, 50,000 and 100,000 nodes, and 212 at 300,000 (MEASURED). Without a net it is 212 at 20,000.
- **Why:** the two misses at 20,000 nodes and more are

  | Position | Right | Played |
  |---|---|---|
  | `r1b3nr/pQ2pkbp/3q4/1pp3p1/4Pp2/1PN2P2/P1P1B1PP/R1B1K1NR w KQ - 4 11` | e2c4 | e2d3 |
  | `rn3bnr/p2kp1pp/1p2qpb1/2p4P/4pB2/2NP1PP1/PPPQ4/R3KBNR b KQ - 0 11` | e6g4, mate in 2 | e4e3 |

  With `PruneGuardCD` 2 or 3 the whole suite is solved, 212 of 212, at 5,000, 20,000, 50,000 and 100,000 nodes (MEASURED). RFP off solves both too. The value 1 beat 2 by +37.22 +/- 10.79 (848 pairs, stopped early), but with the hand eval, before the net and before FutDepth.
  The evidence is weak: other options solve one of the two as well. Expect a rejection. The test is cheap, because it needs no code.
- **How to change it:** no code for the match. For the tests see G-07.
- **Risk:** none until it is measured
- **How to check it:** `node_match --pairs 10000 --a-opt PruneGuardCD=2`. ACCEPT H1 changes the default.
- **Time:** code none; up to 42 min
- **Depends on:** nothing

### I-10: `CorrKing`: a lost king is not an error of the eval
- **Status:** CONFIRMED, value small
- **Where:** src/search.c:1233-1241 `search` (update), 949-952 (use); src/eval.c:203-205
- **What:** a doomed king scores +-15000, which is below `MATE_BOUND`, so the correction history learns it like any other score:
  ```c
  if (opt_corr_hist && static_eval != EVAL_NONE && best > -MATE_BOUND && best < MATE_BOUND && ...
      int v = ((int)*ce * (256 - w * 8) + (best - static_eval) * CORR_GRAIN * (w * 8)) / 256;
  ```
- **Why:** one such update fills the entry, and all positions with the same pawns and countdown get the full 64 cp until 7 to 21 later updates have worn it down. It happens in 0.15 % of the updates (MEASURED, 23 searches).
- **How to change it:** option `CorrKing`, off by default: clamp `best - static_eval` to +-1000 before the update. This also covers the scores of I-15. The prototype skipped the update when `abs(best)` or `abs(static_eval)` was above 14000.
- **Risk:** low. With the option on the bench with the net is still 100755.
- **How to check it:** the prototype solved 212 of 212 tactics without the net and 210 of 212 with it, the same as the unmodified engine. `node_match --pairs 10000 --a-opt CorrKing=true`; a NULL is likely, so test it in one bundle with B-03.
- **Time:** code 10 min (ESTIMATE); up to 42 min
- **Depends on:** nothing

### I-11: `TimePeak`: more time at countdown 3 to 9
- **Status:** PLAUSIBLE, value small
- **Where:** src/search.c:1446-1447 `search_run`
- **What:** the plan is 30 % larger at every countdown from 1 to 10: `soft *= 1 + opt_time_drop / 100.0;`
- **Why:** how much a move from few nodes loses against a move from 2 million nodes, valued by the engine itself as a win rate x 1000 (MEASURED, 576 positions of data/v2):

  | Countdown | Loss at 30,000 nodes | Change with 100,000 |
  |---|---|---|
  | 1-2 | 3.7 | -2.0 +/- 2.8 |
  | 3-4 | 11.5 | -1.7 +/- 4.1 |
  | 5-8 | 16.3 | -13.7 +/- 3.9 |
  | 9-12 | 5.0 | -2.3 +/- 1.5 |
  | after the drop | 6.4 | -1.8 +/- 1.5 |

  A few positions carry most of the 13.7. The nearest measured idea, TimeDrop alone, was NULL with -1.52 +/- 4.95; it spreads the time over 1 to 10, this one adds more in a narrower window.
- **How to change it:** spin option `TimePeak` (0 to 300, default 0): `opt_time_drop + (countdown >= 3 && countdown <= 9 ? opt_time_peak : 0)` in place of `opt_time_drop`.
- **Risk:** less time after the drop. Bench does not change.
- **How to check it:** `clock_match --pairs 3000 --a-opt TimePeak=60`, pass ACCEPT H1.
- **Time:** code 5 min; about 2.1 h
- **Depends on:** nothing. Low priority.

### I-12: `ClockEval`: the eval fades as the 50-move clock runs
- **Status:** CONFIRMED for the effect in the data, gain unknown
- **Where:** src/search.c:762 and 787 `qsearch`, 881 and 948 `search`
- **What:** neither the net nor the search knows the clock before it reaches 100.
- **Why:** positions of data/v2 after the drop with a search score of 100 to 600 cp (MEASURED):

  | Halfmove clock | Positions | The better side scores | The score alone says |
  |---|---|---|---|
  | 0-4 | 40,057 | 0.889 | 0.813 |
  | 10-19 | 3,530 | 0.694 | 0.778 |
  | 20-29 | 1,728 | 0.627 | 0.775 |
  | 40-59 | 1,629 | 0.563 | 0.791 |

  But only 1.2 to 1.4 % of the match games end by the 50-move rule, so little can be won.
- **How to change it:** option `ClockEval`, off by default: after the drop `v = v * (200 - clock) / 200`, in a helper around the four calls of `eval` in search.c. Not inside `eval()`, because the net's table of kept scores does not know the clock. If 200 passes, try 100, which fitted the data better but takes half the eval away at clock 50.
- **Risk:** the winning side may push a pawn or trade earlier than is good. Hash entries still mix clocks, as now.
- **How to check it:** Tactics at 20,000 nodes with the option on: 212 of 212 without a net and 211 with it (unmodified: 210); `symtest 100 1` without a failure (MEASURED). `node_match --pairs 10000 --a-opt ClockEval=true`, pass ACCEPT H1.
- **Time:** code 10 min (ESTIMATE); up to 42 min
- **Depends on:** B-11 (the rule itself)

### I-13: fewer data games that the random opening decided
- **Status:** CONFIRMED for the share, gain unknown
- **Where:** src/datagen.c:73-144 `play`; tools/datagen.py
- **What:** a data game starts with 6 to 10 random moves and is played out whatever the score is.
- **Why:** the first search sees more than 300 cp in 36.2 % of 12,200 games of data/v2, and there the better side scores 97.8 % (MEASURED). The net is weakest before the drop, and only 23 % of the training positions are there (docs/plan_m6.md).
- **How to change it:** a word `balanced` for the `datagen` command and `--balanced` in datagen.py: if the first search of a game sees more than 300 cp, three of four such games are dropped and the next one starts; every fourth is kept. Draw that one in four before the game from its own random stream, so that data without the word stays byte for byte the same (checked for the prototype). Store the option in meta.json. Test for this word alone in `knows_options`, or older engines get refused for options they know.
- **Risk:** too few lopsided positions could make the eval of big advantages worse. With `--score-openings` a dropped game has already paid for its opening searches.
- **How to check it:** two data sets of the same size, one net each from the same recipe, then the match command of I-01 with these two nets. Pass: ACCEPT H1.
- **Time:** code 45 min with the test (ESTIMATE); two sets of 100 million positions about 10 h, two trainings about 21 min each (ESTIMATE from the rates in docs/results.md)
- **Depends on:** B-03 in the generator first. Only together with the v3 data.

### I-14: shared first-layer rows for the king buckets while training
- **Status:** PLAUSIBLE (one batch was run in a prototype, nothing was trained)
- **Where:** tools/train.py:188-238 `build_model`; src/nnue.h:53-62
- **What:** each of the 11 king buckets learns its 768 rows alone. Stockfish's trainer calls the cure a factoriser.
- **Why:** in 149,198 training positions bucket 0 (king a1-c1 before the drop) has 0.2 % of the views, and 69 % of its rows never occur; in buckets 1 to 3 it is 35 to 43 % (MEASURED). The rows of two buckets before the drop have almost nothing in common (mean cosine 0.05 to 0.11), although a knight on f3 means nearly the same for a king on e1 and on e2. With all 151.6 million positions fewer rows are rare, so the gain is a guess.
- **How to change it:** `train.py run --factor`: a parameter `shared` of 2 x 768 rows (before and after the drop) that starts at zero. The table for the forward pass is `(ft + shared[row % 768 + 768 * (row >= 4 * 768)]).clamp(-FT_CLIP, FT_CLIP)`. Before the file is written, copy this sum into `ft` and set `shared` to zero. The engine and the file format do not change.
- **Risk:** training gets slower by one table addition per step (not measured). `--resume` of an older run stops, because the recipe has a new key.
- **How to check it:** as I-01, with `--name v2fac --k 200 --epochs 20 --factor`. The target is the same, so the validation loss may filter first: the control ended at 8.196 to 8.193 (x 1000, runs/v2k200/curve.csv). Then the match.
- **Time:** code 30 min (ESTIMATE); training about 56 min, match up to 50 min
- **Depends on:** nothing, but not in the same first run as I-01: one change per net

### I-15: exact tables for all endings with up to four pieces, built in memory
- **Status:** PLAUSIBLE, value small for the work
- **Where:** new src/egtb.c; a probe in src/search.c after the terminal test; src/datagen.c
- **What:** the engine knows endings only through the net.
- **Why:** 36 squares make the tables small (counted): 3 pieces 72,080 positions; 4 pieces 16,538,280, or 4.1 MB at 2 bits; 5 pieces 1.93 billion, or 483 MB. In seven tables built for this audit no win needs more than 32 plies to the next capture, promotion or mate. 21 to 22 % of the games reach four pieces, but the result is mostly settled there.
- **How to change it:** a retrograde build in three steps: 3 pieces, 4 without pawns, 4 with pawns. Index: side, king pair (135 classes without pawns, 520 with), other squares. Probe only with countdown 0, no e.p. square and at most 4 pieces, and return +-(20000 - ply) or 0. At the root keep searching among the moves that hold the result, or it makes no progress. A pawn that the drop left on its last rank stays there for ever and must be in the index. Option `EndTables`, off by default, built at the first use.
- **Risk:** a wrong table is a wrong move. A win at a high 50-move clock can be a draw. +-20000 passes the `MATE_BOUND` test and would fill the correction history (I-10).
- **How to check it:** every value equals the best of its children, and a sample agrees with the oracle's move generator. Then `node_match --pairs 10000 --a-opt EndTables=true`, pass: no loss.
- **Time:** code about 3 h or more (ESTIMATE); up to 42 min
- **Depends on:** B-03, which covers the most common draws in 20 lines. Do that and look again.

### I-16: an opening book: how to build and measure one
- **Status:** PLAUSIBLE (a plan with counts, nothing built)
- **Where:** new tools/book.py and src/book.c, options `OwnBook` and `BookFile`
- **What:** the README names the book as open. All matches start from random openings, so none of them would show one.
- **Why:** the phase before the drop is always 24 plies, so a line can end at the drop. The training data never searches a countdown above 18, so the net is least sure in the first moves.
- **How to change it:**
  1. A tree per colour: one move for our side, the m best replies within 60 cp for the other. First version to countdown 12 (6 own moves): 63 own positions per root for m = 2, 364 for m = 3. To the drop it would be 4,095 and 265,720.
  2. Own positions with `go nodes 1000000`. For the replies search every child with 50,000 nodes (or use `MultiPV`, new on 22.12.2026). Then carry the scores up by minimax.
  3. File: sorted records of 16 bytes with `pos_tt_key` (it holds the countdown), move, score, depth, weight. Put a hash of the Zobrist table into the header.
  4. Probe at the root only, and check that the move is legal.
- **Risk:** the replies come from the engine that made the book, so a match against itself shows the best case. A new net makes the book old: keep the tool in git, not the file.
- **How to check it:** `python3 tools/gen_openings.py openings/first_moves_400.epd --min-plies 2 --max-plies 2 --count 400` (that file does not exist yet, and the command was not run), use these as roots and as openings, and play `clock_match` with this opening file, `--pairs 400 --a-opt OwnBook=true --a-opt BookFile=FILE`. 400 pairs give about +/- 9 Elo, so only a clear gain shows.
- **Time:** code about 3 h; building with 400 roots, one colour, to countdown 12 about 4.5 core hours for m = 2 and 26 for m = 3; match 17 min (all ESTIMATE from docs/results.md)
- **Depends on:** the last net of M6

### I-17: ideas for the drop that need a screen before any match
- **Status:** PLAUSIBLE, no evidence for a single one
- **Where:** src/search.c: `see_ge`, `qsearch`, the LMR and pruning conditions in `search`
- **What:** each would be one option, off by default:

  | Option | Idea | Doubt |
  |---|---|---|
  | `SeeDrop` N | SEE at countdown N or less: a rim piece that falls anyway is worth 0 | the net prices doomed pieces already |
  | `QsRescue` N | quiescence at countdown N or less also tries quiet moves from the rim inwards | `QsDropAll`, which is wider, lost its SPRT |
  | `DropLeaf` N | one full ply in place of quiescence at countdown 1 to N | the same |
  | `RimCorr` | a second correction history, keyed by the rim pieces and the countdown | costs NPS |
  | `LMRCD` N | one ply less reduction at countdown N or less | |
  | `CheckCD` N | check extension only near the drop against a king on the rim | `CheckExt` was rejected twice |
  | `PushKeep` | after the drop no pruning of a pawn push to the rank before promotion | 7 of 173 best moves are such pushes, none of the 12 worst misses |

- **Why:** all of them compiled in one prototype. In the tactics with the net (20,000 nodes) each scored 210 or 211 of 212, and the unmodified engine 210. That is noise and no reason for a match.
- **How to change it:** write a screen first: positions of data/v2 at countdown 2 to 9, the move of each option at 30,000 nodes, valued by a search of the child with 2 million nodes. Take the unmodified engine at 60,000 nodes as a second row, to see what twice the nodes are worth.
- **Risk:** the judge is the engine itself, so the screen is good for dropping ideas and not for picking them. With 16 rows expect about one false hit at two standard errors.
- **How to check it:** an option gets a match (`node_match --pairs 10000`) only if it beats the unmodified engine by two standard errors.
- **Time:** code 1.5 h, screen about 15 min on an idle machine (ESTIMATE); up to 42 min per match
- **Depends on:** everything above it in this chapter is worth more

## G: Gaps in tests, tools and documentation

### G-01: a timed match uses cores - 1 workers, and nothing records which instrument ran
- **Status:** CONFIRMED (output); the effect of the default on a result is not measured
- **Where:** tools/match.py:302, 340-357
- **What:** `workers = a.workers or max(1, (os.cpu_count() or 2) - 1)`, also with a real `--clock`. The JSON has the keys `ptnml`, `wdl` and `games`, and the summary says `A trapdoor vs B trapdoor`.
- **Why:** the working rule for timed runs is half the cores, because on a real clock NPS is strength. A forgotten `--workers` changes the instrument, and a saved result cannot show it. It does not say which option was tested either.
- **How to change it:** for a run on real time, that is `--clock` without `--nodes-time`, or `--go "go movetime N"` as docs/testing.md:287 uses for speed changes, default to `max(1, cpu_count() // 2)`. Print one line before the first game with workers, clock or go, nodes_time, openings, both option lists and the SPRT bounds, and write the same dict into the JSON.
- **Risk:** timed runs get slower by default. tests/test_match.py reads the JSON, so only add keys. Bench does not change.
- **How to check it:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed2_20k.epd --pairs 2 --clock 1+0.01 --json /tmp/a.json` prints the line, and the JSON has the settings.
- **Time:** code 20 min (ESTIMATE); no match time
- **Depends on:** `state_header()` of `--state`, added after the start commit, holds the same fields: print and store that dict

### G-02: the campaign runner cannot resume a test
- **Status:** CONFIRMED by reading for the present code; at the start commit match.py had no `--state` yet
- **Where:** tools/campaign.py:267-287
- **What:** the match command has no `--state`, Ctrl-C leaves through `sys.exit`, and the game file is `runs/campaign_<campaign>_<test>.json` whatever `--state` of the campaign is.
- **Why:** a test runs up to 20,000 pairs and starts again at pair 1 after a stop. `subprocess.run` kills its child about 0.25 s after Ctrl-C, which can cut off the summary of match.py. A trial run with a scratch state still writes over the real game file.
- **How to change it:** pass `--state runs/<name of the campaign state>.<test>.pairs.jsonl` (not next to the state: campaigns/ is in git), and build the `--json` path from the same name. Use `Popen`; on `KeyboardInterrupt` call `p.wait()` again. Treat exit code 130 as "stopped", not as "failed".
- **Risk:** a pairs file from other options must be refused; match.py checks its header. Bench does not change.
- **How to check it:** start a test with a scratch state, Ctrl-C, start again: it continues with the saved pairs.
- **Time:** code 30 min (ESTIMATE)
- **Depends on:** `--state` of match.py (in the repo since 1ae8786). The stub of G-20 replaces `subprocess.run`, so it changes in the same commit.

### G-03: a wrong `--json` path is noticed after the last game
- **Status:** CONFIRMED
- **Where:** tools/match.py:355-357; the same in tools/texel.c:544 (`--out`) and tools/gen_tactics.py:220
- **What:** the file is opened when everything is done. A path in a missing folder plays the whole match and ends with FileNotFoundError.
- **Why:** all game records are lost, and in a campaign the test counts as failed.
- **How to change it:** open `path + ".part"` before the first game, write it at the end, `os.replace`.
- **Risk:** none. Bench does not change.
- **How to check it:** `--pairs 4 --go "go nodes 200" --json /tmp/nodir/x.json` fails before the first game.
- **Time:** code 10 min (ESTIMATE)
- **Depends on:** nothing

### G-04: a match in a pipe prints a line only every 5 % of its cap
- **Status:** CONFIRMED (read)
- **Where:** tools/match.py:336
- **What:** `elif done % max(1, a.pairs // 20) == 0 or done == a.pairs:`
- **Why:** with a cap of 20,000 pairs that is one line per 1,000 pairs, about 42 min on the real clock (ESTIMATE from 0.8 games/s). A test that stops at pair 990 never prints one.
- **How to change it:** off a terminal print when 30 s have passed since the last line, and at the end.
- **Risk:** none. Bench does not change.
- **How to check it:** `... --pairs 20000 --go "go nodes 50000" | tee /tmp/log` shows a line within a minute.
- **Time:** code 10 min (ESTIMATE)
- **Depends on:** nothing

### G-05: the planted-bug tool leaves the `threads` suite out of its table
- **Status:** CONFIRMED
- **Where:** tests/plant_bugs.py:230-231 `SUITES`, 261
- **What:** `check()` fills `res["threads"]`, but `SUITES` has no "threads". A bug that only this suite catches is printed as `NOTHING` and counted as caught.
- **Why:** the table goes into docs/testing.md, and all six `threads:` bugs look uncaught there. The totals and the exit code are right.
- **How to change it:** add `"threads"` to `SUITES`.
- **Risk:** none. Bench does not change.
- **How to check it:** `python3 tests/plant_bugs.py /tmp/pb "threads:"`: every row says `caught` in a threads column, and the end says `6/6`.
- **Time:** code 2 min; one control run and 6 builds with all suites (not timed)
- **Depends on:** nothing

### G-06: no full planted-bug run since there were 27 bugs; now there are 95
- **Status:** CONFIRMED (counted)
- **Where:** docs/testing.md:57-60; tests/plant_bugs.py:3, 10-11
- **What:** the docs say "About 12 minutes. Result on 17.12.2026, all 27 caught". Later bugs were run in batches, against part of the suites.
- **Why:** nobody has shown that today's suites still catch all 95.
- **How to change it:** after G-05 run all of it once, add a row to docs/results.md, and replace the time in both places by the measured one.
- **Risk:** none. Bench does not change.
- **How to check it:** `python3 tests/plant_bugs.py /tmp/pb` ends with `95/95 planted bugs caught`.
- **Time:** code 5 min; the run 40 min or more (ESTIMATE from 546 s for 22 bugs with fewer suites)
- **Depends on:** G-05, best after the new checks from this chapter. New planted bugs in match.py, sprt.py, campaign.py or train.py need more: `build()` copies only texel.c and nnuedata.c, so the tool stops with FileNotFoundError, and `check()` must call the new suites.

### G-07: `make test` never plays the tactics with a net
- **Status:** CONFIRMED
- **Where:** Makefile:113-134 `test`; tests/test_tactics.py
- **What:** the suite runs the engine without `EvalFile`, so with the hand-written eval, which no longer plays in matches.
- **Why:** with nets/v12k200_df2c80e038b1.nnue the unmodified engine solves 210 of 212 at 5,000, 20,000, 50,000 and 100,000 nodes, and 212 at 300,000 (MEASURED). At 5,000 nodes it misses another pair of positions than at 20,000. A search change can lose more of them with the net and nobody sees it.
- **How to change it:** a second call with `--opt EvalFile=...` at 20,000 nodes and an option `--may-miss 3`. Not a fixed list of the two positions: harmless search changes make other ones late. nets/ is not in git: without the file the call prints "skipped, no net" and passes.
- **Risk:** a tolerance hides a single new miss, so print the misses. Bench does not change.
- **How to check it:** passes on the unmodified engine and prints two misses; with `PruneGuardCD=2` it prints none (seen).
- **Time:** code 30 min (ESTIMATE); one run of the suite
- **Depends on:** nothing. Useful before every item of sector I.

### G-08: "all options off = the M3 core, node for node" is no longer true
- **Status:** CONFIRMED
- **Where:** src/search.c:7-9; docs/design.md:133-135
- **What:** with every M4 and M8 option off, `QsDropAll` true, `PruneGuardCD` 2 and `TunedEval` false, bench gives 4,231,203 nodes for engines/m5, m5b and m6b, and 4,231,923 for m6c and the start commit (MEASURED).
- **Why:** the staged move list (2759fea) reads the history tables per stage. With `TunedEval` left on it is 5,323,015. Whoever uses the sentence as a check gets a false alarm.
- **How to change it:** "node-identical up to m6b (4,231,203); 4,231,923 since the staged move list", and name `TunedEval` false.
- **Risk:** none. Bench does not change.
- **How to check it:** set the options, then `bench`.
- **Time:** code 5 min
- **Depends on:** nothing

### G-09: docs/design.md contradicts the code
- **Status:** CONFIRMED
- **Where:** docs/design.md, lines in the table
- **What:**

  | Line | It says | The code |
  |---|---|---|
  | 81 | the hash table has depth-preferred replacement | src/search.c:473: another position is always replaced; depth only guards the same position |
  | 84-85 | no pruning or reductions yet | many are on by default |
  | 91-93 | quiescence searches every move at countdown 1 | only with `QsDropAll`, default false |
  | 130, 170, 254, 271, 352, 430 | "PROMPT 5.x", "PROMPT.md" | the file is private and not in the repo; the same for PLAN.md in tools/match.py:14 and oracle/trapdoor.py:8 |

- **Why:** a new session reads this file first.
- **How to change it:** correct the lines, mark the section as the state of M3 where it is history, and say in one line what the PROMPT numbers refer to.
- **Risk:** none. Bench does not change.
- **How to check it:** `grep -n "No pruning or reductions yet" docs/design.md` finds nothing, or a line under an M3 heading.
- **Time:** 15 min (ESTIMATE)
- **Depends on:** G-08

### G-10: README.md and docs/testing.md are stale in the build, test and training parts
- **Status:** CONFIRMED (read; the times were not measured again)
- **Where:** README.md, docs/testing.md, Makefile:12
- **What:**

  | Place | It says | Now |
  |---|---|---|
  | README.md:72, testing.md:5, Makefile:12 | `make test` takes 75 s, 65 s, about 90 s | three numbers, and suites were added |
  | README.md:67, testing.md:3 | builds release, debug, sanitize | also plain, race, texel, nnuedata |
  | README.md:79-86 | build targets | `plain`, `texel`, `nnuedata`, `test-full`, `clean` missing |
  | README.md:36-43 | layout | campaigns/, openings/, engines/, play.py, speed.py, campaign.py and freeze.sh missing; the tuner is C |
  | README.md:124-137 | `train.py run data/v1.pack --name v1` | the net in use is `--k 200 --epochs 20` on v1 and v2; the defaults are 400 and 30 |
  | docs/results.md:123, 219 | "12 positions" for tools/speed.py | 11: the tool skips the start position (S-13) |
  | testing.md:12-30 | "every suite below" | test_datagen.py and test_texel.py have no row |

- **Why:** the training command in the README does not make the net in use.
- **How to change it:** correct the lines; measure `make test` once on an idle machine and state the time in one place.
- **Risk:** none. Bench does not change.
- **How to check it:** `python3 tools/train.py run --help` against the README.
- **Time:** 20 min (ESTIMATE); one `make test`
- **Depends on:** nothing

### G-11: stale comments and usage lines
- **Status:** CONFIRMED
- **Where:** lines in the table
- **What:**

  | Place | It says | Now |
  |---|---|---|
  | tools/gen_tactics.py:3 | writes tests/fixtures/tactics.epd `--games 3000` | the test reads tactics.json, made with `--games 300 --seed 1 --max-nodes 20000` |
  | tools/match.py:3-4 | usage | `--a-opt` and `--b-opt` missing |
  | src/uci.c:306-308 | "M2 placeholder until the search lands" | the search is there: cut only these words, the rest describes `Player` |
  | src/search.c:21-24 | a garbled sentence about `QsDropAll` | the option is off since its match |
  | src/search.c:504-506 | the comment of `check_stop` stands above `elapsed` | |
  | tools/sprt.py:11, 38-40 | a server, items and a normalized Elo line of another project | this match.py prints no normalized Elo |

- **Why:** the documented command of gen_tactics.py takes about ten times as long, writes a new file, and the test still fails on the old one.
- **How to change it:** correct each line.
- **Risk:** none. Bench does not change.
- **How to check it:** read the lines; the command of gen_tactics.py changes the file that the test reads.
- **Time:** 15 min (ESTIMATE)
- **Depends on:** nothing

### G-12: no list of open items, and no frozen engine after m6c
- **Status:** CONFIRMED
- **Where:** docs/plan_m6.md:44-52, 80-103; README.md:24-25; docs/testing.md:277-285
- **What:** open steps stand in several files: weights for the positions before the drop, v3 data, the net as the default, the opening book, which part of each bundle carries it, the untuned M8 values. engines/ has nothing for M7 or M8.
- **Why:** the next "against the last milestone" match has no baseline.
- **How to change it:** a short section "Open" in README.md; `sh tools/freeze.sh 461e3d8 m8` and its row in docs/testing.md.
- **Risk:** none. Bench does not change.
- **How to check it:** `cat engines/m8/INFO` shows bench 118129.
- **Time:** 15 min (ESTIMATE); one build
- **Depends on:** nothing

The entries G-13 to G-24 come from 53 planted bugs, each one line, that were run against the suites that should see them. A changed bench or search hash does not count as caught, because every search patch changes them and they are pinned again. The new suites named here were written and run in this audit; the text describes what they check, so that they can be written again.

### G-13: no suite checks mate scores, the 50-move rule, repetition in the tree or the PV
- **Status:** CONFIRMED
- **Where:** src/search.c:452 and 457 (mate ply into and out of the hash table), 547, 878 and 1466 (repetition), 894 (50-move rule), 1197 (PV), 1253 (`mate N`)
- **What:** the suites compare the bench number, colour symmetry and the move of 212 tactics. None compares a mate score with a true distance or plays a PV.
- **Why:** MEASURED against bench, asserts, symmetry and tactics:

  | Planted bug | Bench | Other suites | New suite |
  |---|---|---|---|
  | no 50-move rule in the tree | same | pass | 89 of 200 wrong |
  | the 50-move draw also when the move mates | same | pass | 120 of 200 |
  | the search does not know the game before the root | same | pass | 80 of 80 |
  | the PV is copied from the wrong place | same | pass | 300 of 350 |
  | no repetition in the tree | changed | pass | 80 of 80 |
  | a mate score leaves the hash table without the ply | changed | pass | 57 of 350 |
  | null move without a piece | changed | pass | 17 of 350 not found |

- **How to change it:** tests/test_mate.py. Build the exact distance to mate of king and queen, and king and rook, against king on the 6x6 board by retrograde analysis (about 3 s). Then check:
  1. 350 positions with mate in 1 to 7 plies, `go nodes 100000`: no info line claims a shorter mate than the table, every PV is legal, and a mate PV ends in checkmate with the claimed length. Up to 10 may miss the exact distance; harmless changes of the search gave 0 to 4.
  2. 200 positions with the halfmove clock at `100 - d` (the mate counts) or `101 - d` (a draw), `go depth 9`. A mate claimed where the answer is a draw is an error; up to 5 of the mates may be missed, because larger reductions made two of them late.
  3. 80 positions where the only saving move repeats for the third time: that move, and score 0.
  4. 18 only-win tactics before the drop after a game in which the resulting board stood once: the move must stay, at most 3 misses.
- **Risk:** the tolerances depend on the strength of the search. With `HistPrune`, `Futility`, `LMR` or `Singular` off, or `TTHist` on, it still passes: at most 1 position not found in time (MEASURED). Bench does not change.
- **How to check it:** `python3 tests/test_mate.py build/trapdoor` passes on the start commit. One bug still gets through: a wrong sign of the ply in `score_to_tt` only makes mates longer. For that one add `assert(score_from_tt(score_to_tt(score, ply), ply) == score);` to `tt_store` (not built).
- **Time:** code 1.5 h (ESTIMATE, about 200 lines); no measuring
- **Depends on:** nothing. Write it before B-05 and B-11, which change this code.

### G-14: a move that uses a tenth of its time passes every suite
- **Status:** CONFIRMED
- **Where:** tests/test_go.py:97-103; the code is src/search.c:1431-1458 and src/uci.c:439-441
- **What:** the clock checks have only an upper limit, `took < limit + slack`.
- **Why:** MEASURED, tests/test_go.py passes with each of these: a tenth of the time, increments of the two sides swapped (in search.c or in uci.c), `movestogo` ignored. The bench does not change. Each of them loses Elo in every timed game.
- **How to change it:** tests/test_clock.py with the node clock, so the machine does not matter: `NodesTime 20`, `TimeNext 100`, `TimeHard 2`, `TimeMoves 22`, `TimeDrop 30`, `TimeNodes`, `TimeStable` and `TimeScore` off. For 6 positions (both colours; countdown above 10, at 1 to 10, and 0) and 7 clocks with different values for the two sides, the nodes of the move must lie between `plan` and `2 * plan`, with 1,024 nodes of slack (the engine looks at the clock every 1,024 nodes; name the constant in both places). `plan = (t / (movestogo or 22) + 0.75 * inc) * 20 nodes`, times 1.3 at countdown 1 to 10.
- **Risk:** a new time formula must change the test in the same commit. The scaling by stability, score and nodes stays untested: with that formula turned round (`time_scale`, src/search.c:1281-1297) everything passes. A second set of cases with one scaling option on would close it. Bench does not change.
- **How to check it:** 42 of 42 inside their plan on the start commit; with the four bugs 42, 12, 10 and 12 outside (MEASURED).
- **Time:** code 30 min (ESTIMATE); no measuring
- **Depends on:** nothing. Write it before I-11.

### G-15: a wrong bound in the hash table is seen by the bench only
- **Status:** CONFIRMED
- **Where:** src/search.c:914-917 (hash cut), 1230 (bound that is stored), 1327 (aspiration)
- **What:** no check compares a search score with an independent value.
- **Why:** MEASURED: an upper bound that cuts without a look at alpha, an entry one ply too shallow that cuts, and a fail low stored as exact pass symmetry, asserts and tactics.
- **How to change it:** a UCI command `exact DEPTH`. It switches off what may change a value (null move, RFP, futility, LMP, LMR, SEE and delta pruning, IIR, singular, HistPrune, ProbCut, razoring, check extension), searches with hash table, PVS and aspiration, and prints the score next to the one of `plain()`: full-width minimax with `qsearch(-INF, INF)` at the leaves. tests/test_exact.py compares 259 positions, 199 with few pieces and 60 full boards. The depth ends at most one ply after the drop: before it each ply has its own countdown in the key, later an entry of another ply can be read, and the two may differ without a bug (one ply after: 0 of 700 positions differ, two plies: 19 of 700).
- **Risk:** about 50 lines more in search.c, and a new pruning option must join the list. Bounds that quiescence stores are not covered: a fail low written as exact in `tt_store_qs` still passes. `exact` clears hash and histories, like `ucinewgame`. Bench stays 118129 (MEASURED).
- **How to check it:** `python3 tests/test_exact.py build/trapdoor`: 259 of 259, 0 differ.
- **Time:** code 1 h (ESTIMATE); no measuring
- **Depends on:** nothing. Write it before I-07 (TTBucket).

### G-16: the search depth behind the training records is never checked
- **Status:** CONFIRMED
- **Where:** src/datagen.c:111-113; tests/test_datagen.py:96, 169-185
- **What:** position, move, flags and result are proved with the oracle. Of a normal score the suite only asks that it is not too large; the comparison with `go` covers the scored openings only, which take another branch.
- **Why:** MEASURED: games searched with half the nodes, and records whose depth is always 1, pass tests/test_datagen.py and tests/test_traindata.py. So does a search that does not know the game before the position, in tests/test_datagen.py. A whole data set would have weaker labels without a sign.
- **How to change it:** tests/test_records.py: `datagen FILE 12 1 300`, then for each game `ucinewgame` and for every searched record `position startpos moves ...`, `go nodes 300`; move, depth and score must agree.
- **Risk:** it relies on one empty hash table per game, as now, and covers neither `--net` nor `decided` and `openings`. Bench does not change.
- **How to check it:** 648 records, 0 differ; with half the nodes 740 of 837 differ (MEASURED).
- **Time:** code 30 min (ESTIMATE); no measuring
- **Depends on:** nothing. Do it before the v3 data.

### G-17: the test of the "doomed king" filter never meets a doomed king
- **Status:** CONFIRMED
- **Where:** tests/test_traindata.py:144-146; tools/nnuedata.c:141-146
- **What:** `missing == counts["doomed king"] <= doomable` reads `0 == 0 <= 62` with the data of the suite, and passes.
- **Why:** MEASURED: with the line `if (fixed) return N_DOOMED;` removed the suite prints the same. Positions whose score is the fixed 15000 would then enter the training set.
- **How to change it:** ask for `0 < missing`, and put such a record into the data: another seed that reaches one, or a hand-made game added to a copy of the shard (countdown 2, White to move, king on e1 walled in by its own pieces, as in tests/test_nnue.py:222). An added game also changes the pinned counts (`3 * GAMES`, copies, split).
- **Risk:** none. Bench does not change.
- **How to check it:** passes with a count above 0 and fails with the line removed.
- **Time:** code 20 min (ESTIMATE, not written here); no measuring
- **Depends on:** B-04 may change which kings count

### G-18: an option that is on can break without a sign, and options that are off are never run
- **Status:** CONFIRMED
- **Where:** src/search.c:1124-1133 (`HistPrune`), 998-1022 (`ProbCut`), 90-136 (option table); tests/test_bench.py
- **What:** no suite sets a search option to another value; tests/test_go.py sets the time options only. `HistPrune` is on by default, but with it off the bench (118129), the bench with the net (100755) and the search hash are the same.
- **Why:** it starts to matter at depth 9: 551,317 against 551,675 nodes over the 11 positions of tools/speed.py, and 1,058,810 against 884,669 at depth 10 (MEASURED). Planted bugs in it, and a ProbCut that leaves its key in the repetition history, pass every suite.
- **How to change it:** (a) tests/test_options.py on the debug build: flip each check option, send each number to both ends of its range (48 settings), run `symtest 25 1` and `bench` each time; no crash, no asymmetry, and at the end the bench is the pinned one. (b) in `deepen`, after each iteration, `assert(S->keys[S->nkeys - 1] == root->rkey);`. (c) pin a second number, the node sum of those 11 positions at depth 13 (3,474,667 now).
- **Risk:** (a) proves "does not crash and does not leak", no more: a planted colour bug in `LMRStat` still passes. The number of (c) changes with every search patch; with `HistPrune` off it is 4,581,273. Bench stays 118129 with the assert (MEASURED).
- **How to check it:** `python3 tests/test_options.py build/trapdoor-debug` passes; with the leaked key it stops at `ProbCut=true` (seen). For (c) three planted HistPrune bugs change the sum at depth 10 or 13 (seen).
- **Time:** code 40 min (ESTIMATE); no measuring
- **Depends on:** nothing. Useful before every item of sector I.

### G-19: the SPRT model, the error margin and the pair order are not tested
- **Status:** CONFIRMED
- **Where:** tools/sprt.py:151, 181 `_selftest`; tools/match.py:244 (margin), 316 (`pool.imap`); tests/test_match.py
- **What:** no test plays a match with `--sprt`, and the self test of sprt.py pins no LLR.
- **Why:** with logistic in place of normalized Elo as the default model the self test passes, and 75 % in place of 98 % of the changes worth elo1 are accepted (MEASURED on simulated matches). On the counts in campaigns/m8_search.json the wrong model would change 7 of the NULL verdicts. tests/test_match.py passes with that bug, with a margin of one standard error, and with a game cut at `--max-plies` counted as a win for White (MEASURED on a quiet machine).
- **How to change it:** first, in five minutes, pin one value in the self test: `264 1157 2014 1274 291` at [0, 2] gives a normalized LLR of +1.277 (logistic: +1.760). And tests/test_runner.py, about 20 s: stub players that must hear their own clock and get their increment; a game cut at `--max-plies` is a draw; the Elo margin against the spread of 2,000 drawn samples; acceptance on simulated matches at [0, 30] (above 90 % at 30, below 10 % at 0); a slow first pair that must stay first; `Player=random` against `Player=greedy` in both roles, which must stop early with H0 and H1.
- **Risk:** none. Give it the engine as an argument, or tests/plant_bugs.py cannot use it. Bench does not change.
- **How to check it:** `python3 tests/test_runner.py` passes, and fails with each bug above (seen).
- **Time:** code 1 h (ESTIMATE); no measuring
- **Depends on:** nothing. B-06 changes the SPRT for one-sided matches.

### G-20: tools/campaign.py has no test
- **Status:** CONFIRMED
- **Where:** tools/campaign.py:205-300, above all 279 (options of both sides) and 291 (verdict)
- **What:** no file under tests/ and no line of the Makefile names it.
- **Why:** it decides which options become the base. If the base goes to one side only, every later test measures the sum of all confirmed options and is confirmed as well.
- **How to change it:** tests/test_campaign.py: import the module, replace `subprocess.run` by a stub that keeps the command line and writes a chosen ptnml. Check five verdicts (CONFIRMED, REJECTED, NULL, SKIPPED, CONFIRMED), the options of both sides per test, that a finished campaign plays nothing, and that another bench and another instrument are refused.
- **Risk:** none, no game is played. The stub must follow G-02.
- **How to check it:** passes now; with "only one side gets the base" and with "a rejected test counts as NULL" it fails (seen).
- **Time:** code 40 min (ESTIMATE); no measuring
- **Depends on:** nothing. Do it before B-01, B-06, B-08, B-09 and G-02, which change this file.

### G-21: `make test` never compiles the AVX2 code on this Mac
- **Status:** CONFIRMED
- **Where:** src/nnue.c:272, 388-398, 439; Makefile:132
- **What:** the suites cover NEON and plain C. The third version of the same function is checked by hand only.
- **Why:** MEASURED: with a shift of 8 in place of 9 at src/nnue.c:398 tests/test_nnue.py passes on all builds of `make test`. On an AVX2 build under Rosetta it fails. An x86 box would play and label with another net function.
- **How to change it:** on Darwin/arm64 add `cc -arch x86_64 -mavx2 -mbmi -mbmi2 -mpopcnt -std=c11 -O3 -DNDEBUG -o build/trapdoor-avx2 src/*.c -lpthread -lm` and give the binary to tests/test_nnue.py and tests/test_bench.py. Skip it with a printed line when `arch -x86_64 /usr/bin/true` fails.
- **Risk:** needs Rosetta. It proves results, not speed. Bench does not change.
- **How to check it:** `build/trapdoor-avx2 bench` gives 118129 and tests/test_nnue.py passes on it (MEASURED under Rosetta).
- **Time:** code 15 min (ESTIMATE); no measuring
- **Depends on:** nothing. Do it before S-01 and S-21.

### G-22: the net writer and the learning rate of train.py are not tested
- **Status:** CONFIRMED
- **Where:** tools/train.py:241-265 `write_net`, 276-283 `rate`
- **What:** tests/test_traindata.py covers the packer and the reader. The step from float weights to the file is left to the report of the training run.
- **Why:** MEASURED: a bias of the first small layer in the wrong unit, and a learning rate that never falls, pass the suites.
- **How to change it:** tests/test_netfile.py, numpy only: random float weights (H 64) through `write_net`, `eval` of 300 positions within 4 cp on average of the same net in floating point (3.25 seen); the learning rate rises for 1,000 steps and falls to a hundredth.
- **Risk:** none. Bench does not change.
- **How to check it:** passes now, fails with both bugs (seen).
- **Time:** code 40 min (ESTIMATE); no measuring
- **Depends on:** a new net format changes the reader in tests/test_nnue.py too

### G-23: nothing checks that a "doomed" king is really lost
- **Status:** CONFIRMED. The wrong scores are B-04; this is the missing test.
- **Where:** src/eval.c:96-113 `doomed`; tests/test_nnue.py:222-225 (one position)
- **What:** `eval` answers 15000 by rule, with a net too, and no suite asks the oracle.
- **Why:** MEASURED: 360 random positions with that score, 120 each at countdown 1, 2 and 3, solved by the oracle to the drop: 0, 17 and 11 are wrong, all of them draws, all with both kings on the rim. With `cd / 2` in place of `(cd + 1) / 2` in `doomed` (one move too few for the side to move) 126 are wrong, 83 of them with only one king on the rim; symmetry, tactics and texel pass with that bug.
- **How to change it:** tests/test_doomed.py: random games to countdown 1 to 3, keep positions not in check with `eval` of 15000, solve them with `value()` of tools/gen_tactics.py. Until B-04 is decided leave out positions with both kings on the rim. With that, 0 of this sample are wrong; the larger table in B-04 has 2 wrong ones of 31 at countdown 2, so allow a few there.
- **Risk:** about 35 s (MEASURED), one process. Bench does not change.
- **How to check it:** passes after the restriction.
- **Time:** code 30 min (ESTIMATE); no measuring
- **Depends on:** B-04

### G-24: terms of the hand-written eval, the greedy player and the option list have no check
- **Status:** CONFIRMED
- **Where:** src/eval.c (passed pawns); src/uci.c (`Player greedy`, the option list at 846)
- **What:** a passed pawn that is stopped by its own pawns in place of the enemy's passes symmetry, tactics and texel (MEASURED). So does a greedy player that gives material away, and a list without `Hash`, in tests/test_fen.py.
- **Why:** the hand eval is still what plays without a net.
- **How to change it:** about 10 pairs of positions that differ in one term, with the expected sign of the difference. The other two are covered by G-19 and G-18.
- **Risk:** none. Bench does not change.
- **How to check it:** the pawn bug above makes the table fail.
- **Time:** code 30 min (ESTIMATE); no measuring
- **Depends on:** nothing

## Refuted

- **A net that scores a minor piece against a lone pawn too high, as a fault of its own:** the scores near 190 cp stay even when the search knows the draw, so there is nothing separate to repair. It is a check for the net of I-01.

## Order of work

The screen of `ThreatHist` (added after the start commit) comes before all of this, on the present openings and the present cap.

**Done by 22.12.2026:** B-01, B-02, B-06 to B-09, B-14, B-15, B-18, B-21, B-25,
G-01, G-02, G-20 and S-13 (tools); B-10 to B-12, B-16, B-17, B-19 and B-22 to B-24
(bugs); G-05, G-07 to G-11, G-13 to G-19, G-21 and G-22 (checks and text); I-02 and
I-03 (the match instrument); S-01 to S-05, S-07 to S-09, S-11 and S-12 (speed, measured in
docs/results.md). Round M9 (docs/results.md) confirmed I-04, I-06 and I-08 (80 instead of
the expected 125) and switched them on with B-03; I-05 and I-12 were NULL; in round M10 I-07 was CONFIRMED with a 1 MB hash (no gain with 64 MB), I-10 was NULL, and I-09 and B-05 (`RepRoot`) were REJECTED; I-01 and I-14 are options of `train.py`, one net each is trained: the net of I-01 was rejected in its first match
(docs/results.md), the match of the net of I-14 was stopped undecided at 6,285 pairs (+1.96 +/- 3.05). S-16 with B-20 is in `match.py`, and I-13 and S-24 are options of `datagen.py`.
B-04 and all of I-17 failed a screen without a match (docs/results.md) and are closed.
The entries above still describe the state before.

1. **Tools first (about half a day of code, no matches):** G-20, then B-01, B-02, B-08, B-09 and B-18 in one go, B-06 step 1, G-01, G-02, B-07, G-16, G-17. Every later number and data set goes through these tools, and B-01 can spoil a run that takes hours without a sign. G-05 is one word.
2. **Checks for the search:** G-13, G-15, G-18, G-07, G-14, G-21, G-19. They catch what the bench hides, so they come before any search or net change. Then G-06 once.
3. **Speed:** S-13 first, because the present tool cannot show the gains after the drop. Then S-01 and the group S-02 to S-09 with S-11, one commit per change and one speed run at the end of each group: +9 to 10 % together. Leave out S-06 and S-10, which showed no gain alone; the measured sum still contains both. S-12 after that, and until then no PGO build with a net. S-14 only with 8 threads in mind.
4. **Small fixes in the search that need no match:** B-11, B-12, B-24. If B-11 with its part in quiescence changes the bench, it needs a match too.
5. **The instrument of matches, changed once:** B-14 and I-03 (new openings), I-02 (10,000 pairs) and B-06 step 2 (the SPRT formula). Not during a campaign. New state files; older results may not be pooled with new ones.
6. **Search matches:** B-03 first and before any new training data, because its wrong scores become labels. Then I-09 (no code), I-04, I-05, I-10, I-06, I-07, I-12. Each behind its own option, off by default.
7. **The next net:** B-21, then I-01 on the present data. If I-01 loses, repeat it with I-08 before a verdict. After that v3 data with B-01, B-03, B-15, G-16 and I-13 in place, then I-14 in a second training.
8. **Last, if at all:** B-04, B-05, B-13, I-11, I-15, I-16, I-17.

**Can share a match or a run**
- I-04, I-05, I-06 and I-10 each get their own node-clock match. The ones that pass can share one real-clock match.
- S-02 to S-09 give the same output: one real-clock match for all of them, or none, because the speed tool decides.
- B-10, B-11, B-12, B-19, B-22, B-23, B-24, B-25 and all documentation items need no match.
- B-05 and B-13 can share a real-clock match with other small options (B-13 only in a bundle).

**Same lines, so not in parallel**

| Lines | Items |
|---|---|
| tools/campaign.py, `main` | B-01, B-02, B-06, B-08, B-09, B-18, G-02 |
| tools/match.py, start and `wait_for` | B-01, B-20, S-16, S-17, G-01, G-03, G-04 |
| src/eval.c, king lost | B-04, S-03, I-10 |
| src/position.c, `pos_make` | S-02, S-08 |
| src/position.c and src/uci.c, FEN and moves | B-10, B-22, B-23 |
| src/search.c, prefetch and hash table | S-04, S-05, S-06, S-20, S-25, I-07 |
| src/search.c, top of `search` and `qsearch` | B-03, B-05, B-11, I-06, I-12 |
| src/search.c, move loop | I-04, I-05 |
| src/nnue.c | S-01, S-15, S-21 |
| tools/train.py | B-07, B-21, I-01, I-14, S-22 |
| src/datagen.c and tools/datagen.py | B-01, B-02, B-15, I-13, S-24 |

The search patches of sector I were written against the start commit. The option `ThreatHist`, added since then, touches the same history code, so the line numbers there have moved. The speed patches (S-01 to S-11) were also put on commit 8491a42: no conflict, bench 118129 and 100755 with the net.
