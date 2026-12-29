# Second audit of the engine and its tools

Date: 23.12.2026. Start commit: v1.1, `87dda5d426071873e2d5e97087aba1cc11ad34b3`. The search for findings ran on `6cde631`, a few hours older; the code files have the same line numbers in both, and every file and line named here was checked to exist in v1.1. Machines: Apple M5 Pro with macOS 27.2 for everything that needs no clock, and a rented Intel Xeon Gold 6330 with Linux and clang 21 for speed and matches. The Mac was busy all day, so there is no speed number for Apple Silicon in this file.

Fifty agents searched, ten for each of the five sectors. Five others then tried to refute every finding without seeing how sure the first ones were. CONFIRMED means that it was run and seen. For an idea or a net it means only that the mechanism works, not that it gains Elo. PLAUSIBLE means that no hole was found, but something was not run or the gain is inside the noise.

| Sector | CONFIRMED | PLAUSIBLE | REFUTED |
|---|---|---|---|
| B bugs | 11 | 0 | 1 |
| S speed | 12 | 4 | 0 |
| I ideas | 23 | 1 | 2 |
| N nets | 25 | 3 | 1 |
| G gaps | 27 | 2 | 0 |

Numbers are marked MEASURED or ESTIMATE. There is an Elo number only where a match was played; everything else says "Elo unknown". IDs start at 101; an ID with two digits, like I-15, is a finding of the first audit in docs/hunt.md. Prototype patches are named like `S-02-3.patch`; that number counts the search areas and is not the ID of an entry. They are kept outside the repository, because most of them need the tests of their entry before they can go in. Paths under data/, runs/ and engines/ are local training data and results, which are not in the repository either.

**Not covered:** real training (there was no PyTorch on the machine, so the training code was read, and only its C part was run), Apple Silicon speed, a Windows run, the GitHub workflow, a chess GUI other than python-chess, the play page in a browser, more than four search threads, and the box scripts as a whole on a new machine.

**Fixed in v1.1 while the audit ran, so not listed:** the chances of `UCI_ShowWDL` were fitted for the old net, and the README said that the Linux build was untried.

## Overview, best value for the effort first

| ID | Title | Status | Severity or gain | Code time | Measuring time |
|---|---|---|---|---|---|
| S-101 | AVX-512 first small layer with one register per output | CONFIRMED | +3.6 % on game positions, +4.7 % on bench positions, MEASURED on a Xeon Gold 6330 with AVX-512; nothing on other targets | 10 min code (patch ready) | 2 min measuring |
| S-105 | AVX2 first layer: add two input groups in 16 bits before madd | CONFIRMED | +2.8 to +3.1 % on game positions, MEASURED with an AVX2 build on a Xeon Gold 6330; nothing with AVX-512 or AVX-VNNI | 15 minutes, patch ready | none |
| S-103 | on x86 the profile-guided build is 6 to 7 % faster, and the docs say PGO gives no speed | CONFIRMED | +7.1 % against `make release` with AVX-512, +5.9 % with AVX2, MEASURED on a Xeon Gold 6330; about +3 % is left on top of all other patches (calculated from separate runs) | 15 min text | 2 min measuring |
| S-104 | force three hot functions inline (+2.5 % with AVX-512, +0.7 % with AVX2) | CONFIRMED | +2.5 % on game positions with AVX-512, +0.7 % with AVX2, MEASURED on a Xeon Gold 6330 (clang 21); Mac not measured | 5 min code | 2 min measuring |
| S-102 | `pick` takes the highest score several moves at a time | CONFIRMED | +1.7 to +1.9 % on game positions with AVX-512, +0.4 % with AVX2, MEASURED on a Xeon Gold 6330; none on Apple Silicon | code 10 min | measuring 5 min |
| I-109 | pull a fail-high score towards beta | CONFIRMED | 7 to 10 % fewer nodes per position (MEASURED), Elo unknown | 15 min code | up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md) |
| I-107 | futility for late quiet moves on the reduced depth is not there | CONFIRMED | 5 to 10 % fewer nodes to a depth (MEASURED), Elo unknown | built | up to 42 min measuring |
| I-101 | the balanced opening file is not balanced for the present net | CONFIRMED | more signal per pair, about a quarter fewer pairs (ESTIMATE, wide error); no Elo of its own | code 10 min | writing the file about 2 min on 9 workers (ESTIMATE: 10,000 positions took under 1 min on 2 workers, about 60,000 lines must be judged); no match of its own |
| N-103 | train on the later scores of the game, and give the result almost no weight | CONFIRMED | expected gain: the cleanest target of all, a small positive step is likely; Elo unknown | code done | about 10 min per net, match up to 42 min (ESTIMATE, rate of docs/hunt.md) |
| N-101 | rank nets by the results of held-out games, with a free K for each net and group | CONFIRMED | no gain of its own; ranks nets of the same shape in seconds, Elo unknown | code done | 20 min for the test |
| S-107 | ask for 2 MB pages for the hash table, the score table and the histories on Linux | CONFIRMED | +1.2 % on game positions, +1.6 % on bench positions, MEASURED on a Xeon Gold 6330 with Linux set to `madvise`; part of it is a faster `ucinewgame`; none on macOS | code done | measuring done; no training |
| S-106 | PEXT slider index on x86 with BMI2 | CONFIRMED | +1.0 % on game positions with AVX-512, about +0.5 % with AVX2, MEASURED on a Xeon Gold 6330; none on Apple Silicon | 5 minutes of code | patch exists; 1 minute measuring |
| B-101 | the last match of the box plan gives the reference engine the new net | CONFIRMED | medium: the last match of the plan does not measure what its text says, but no published result is affected | 10 min code | no measuring |
| B-103 | a toggle confirmed only with a 1 MB hash is switched on in the last match | CONFIRMED | medium: the last match would play with an option that docs/results.md says stays off; the measured cost is about zero | 10 min code | none |
| B-104 | the box plan still runs the finished M10 campaign, and its search jobs fail | CONFIRMED | medium: hours of a rented box go to a job that ends at once, and only filler data uses them | 30 min code | none |
| G-115 | the box runbook asks for a reference engine that no commit gives | CONFIRMED | medium: only a new box run is affected, but its one final number would be wrong | 20 min code and text | no measuring |
| B-106 | match.py hangs for ever when one of its workers is killed | CONFIRMED | medium: no wrong result, but an unattended match or campaign stands still with no message | 15 min code and test | no match |
| B-107 | spsa.py goes on with another net under the same file name | CONFIRMED | low: it needs a net replaced under a tuning that is in progress, but then the values mix two evals with no message | 5 min | no match |
| G-101 | no test packs or batches a pawn that can promote in place | CONFIRMED | medium: training data would be wrong without a message, but only about 0.07 % of the positions | 30 min code, seconds to run | none |
| G-102 | no data test ever sees a promotion in place | CONFIRMED | medium: with two of the bugs the generator writes illegal games, and no suite sees it | code done for test_datagen | 30 min more for the two filters (ESTIMATE); a few seconds of test time per build (ESTIMATE); no training |
| G-103 | No suite checks mate and stalemate that hang on a promotion in place | CONFIRMED | medium: a wrong mate or an illegal move would pass every suite; the present code is right | 15 min code | 1 min 40 s to compute the fixture again (gen_divide_fixtures.py uses all cores but one), no training |
| G-107 | quiescence can ignore a threatened king (promotion in place) and every behaviour test passes | CONFIRMED | medium: only a hash that is pinned again after every search change guards this | 15 min code | seconds to run, no training |
| G-108 | a search that scores winning material as a draw passes the behaviour tests | CONFIRMED | medium: only signatures that every search change pins again guard this | 10 min code | seconds to run, no training |
| G-104 | no test plays a campaign with a clock, the instrument of every round since M8 | CONFIRMED | medium: a campaign on another instrument would look normal; the present code is right | done in the patch | no match |
| G-111 | match.py's measuring setup is not pinned (workers on a real clock, openings in the state header) | CONFIRMED | medium: guards the instrument of every match; the present code is right | 30 min | none |
| G-109 | the symmetry gate searches to depth 4, so it never runs singular extension or ProbCut | CONFIRMED | medium: singular extension is on by default and has no symmetry check | 20 min code | a few seconds per run, no training |
| I-102 | in check, quiescence searches every quiet evasion | CONFIRMED | 3 to 4 % fewer nodes per position (geometric mean, MEASURED), Elo unknown | 10 min code | about 42 min match |
| I-104 | stand pat ignores the score in the hash table | CONFIRMED | 4 to 11 % fewer nodes to a depth in two samples (MEASURED), Elo unknown | 15 min code | about 42 min match |
| I-110 | correct the depth after a reduction, using both static evals | CONFIRMED | 3 to 5 % fewer nodes per position (geometric mean, MEASURED), Elo unknown | 20 min code | up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md) |
| B-102 | a fail low writes an arbitrary move into the hash table | CONFIRMED | Elo unknown; low to medium as a defect: no wrong result was shown, only a doubtful move in the table | 5 min code | about 42 min match |
| I-108 | negative extension at cut nodes | CONFIRMED | 1 to 3 % fewer nodes per position (geometric mean, MEASURED), Elo unknown; the related SingNeg was NULL twice | code done | up to 42 minutes of match |
| I-103 | a lost king (-15000) counts as "not mated", so pruning drops the king's escape | CONFIRMED | corrects a wrong bound in the hash table; Elo unknown, and the finding's own screen shows no gain | code 10 min | measuring up to 42 min, no training |
| I-106 | delta pruning uses hand-eval piece values, and the net values a piece far higher | CONFIRMED | Elo unknown | built | up to 42 min measuring |
| S-109 | compile the generator once per colour | CONFIRMED | +0.8 % on bench positions, MEASURED once on a Xeon Gold 6330 with AVX-512; game positions and Mac not measured | patch exists | Mac measurement 2 minutes |
| S-110 | has_legal: ray table, and the full generator out of line | CONFIRMED | +0.6 % on bench positions, MEASURED once on a Xeon Gold 6330 with AVX-512; game positions and Mac not measured | patch exists | none |
| S-112 | AVX-512 form of the second and third layer | CONFIRMED | about +0.6 % on game positions and +0.9 % on bench positions on top of S-101, from two separate runs on a Xeon Gold 6330 with AVX-512 | none beyond S-101 (patch ready) | none |
| S-111 | write piece moves four at a time | CONFIRMED | +0.5 % on bench positions, MEASURED once on a Xeon Gold 6330 with AVX-512, just above the noise; game positions and Mac not measured | patch exists | none |
| I-113 | the time numbers were set once and never bracketed or tuned; a third of the clock stays unused | CONFIRMED | Elo unknown | no code | SPSA about 2 h and the match about 2 h on the Mac (ESTIMATE from 12.5 min per 3,000 node-clock pairs and 0.8 games/s, docs/results.md), less on a larger box |
| N-104 | train on positions that the search asks the net about, not only on positions of games | CONFIRMED | expected gain: the largest gap in the data that was found; Elo unknown | code done | kill test about 45 min; full data 5.5 h; match up to 42 min (ESTIMATE, rate of docs/hunt.md) |
| N-105 | half the width after the drop (H 256 before, 128 after) | CONFIRMED | expected gain: some speed after the drop against a weaker late half; Elo unknown | engine code written; 1 h for tests | kill test about 50 min; full training 1 h |
| G-112 | python-chess refuses the engine for a normal board | CONFIRMED | medium: every script that uses python-chess in the plain way fails at the first move | 5 min code | no measuring |
| G-116 | The random tests almost never reach a promotion in place | CONFIRMED | medium: the largest rules test does not reach the hard cases of the newest rule | 30 min code | no training |
| G-119 | nothing in make test runs spsa.py or wdl.py | CONFIRMED | medium: a wrong sign costs hours of games and looks like a tuning without a gain; the present sign is right | 1 h code (ESTIMATE) | none |
| G-106 | `--balanced` may drop games for one side only | CONFIRMED | medium: training data skewed to one side without a sign, if the option is used | 20 min | about 10 s run time |
| G-114 | a change to the engine never starts a Linux or GCC build | PLAUSIBLE | medium: Linux faults show up only on a rented box | 15 min code | one CI run of a few minutes (ESTIMATE, not measured) |
| G-121 | late move and futility pruning may drop a promotion in place unnoticed | CONFIRMED | low: no proved mate was lost in 6,000 boards, and a pinned hash does change | 10 min code | no extra run time worth naming |
| B-108 | ending a `go infinite` also cuts an earlier search that is still running | CONFIRMED | low: only scripts that queue two go lines are touched, no UCI GUI does that | 15 min code and test | no match |
| N-120 | why the net of I-01 lost, and the same test without training | CONFIRMED | a free test of an old open question; Elo unknown, probably near zero | code done | match up to 42 min (ESTIMATE, rate of docs/hunt.md) |
| N-102 | the net is already two nets, so halves of finished nets can be joined and measured | CONFIRMED | no direct gain; shows for about 20 to 25 min of matches (ESTIMATE) which half to work on, Elo unknown | code done | About 10 min per match on the Apple M5 Pro (ESTIMATE, 5 min per 1,000 pairs in docs/plan_m6.md) |
| I-122 | `go movetime` stops after about three quarters of the time | CONFIRMED | about 25 % more thinking time with `go movetime`, no effect with a clock; Elo unknown | code 10 min | measuring about 30 min (ESTIMATE: 100,000 nodes per move, about twice the node-clock games of 12.5 min per 3,000 pairs) |
| I-114 | the engine seems to lose more per move in the first 12 plies than late, and gets no extra time there | PLAUSIBLE | Elo unknown; the related TimeDrop was NULL alone (-1.52 +/- 4.95) | code done (patch) | measuring 45 min per value; no training |
| B-110 | setoption refuses a tab or a double space | CONFIRMED | low: no known GUI or tool of the project sends such a line, and the error is printed | 5 min code | no match |
| B-111 | train.py run crashes after the first epoch if the pack has no validation position | CONFIRMED | low: only very small packs, and it stops loudly | 2 minutes of code | no measuring, no training |
| B-112 | play.py accepts a foreign host name, so DNS rebinding reaches the local server | CONFIRMED | low: only while play.py runs, and only the game and CPU time are reachable | 10 min code | none |
| B-105 | SEE does not see a pawn that can promote in place | CONFIRMED | low: wrong exchange value in rare positions, and no changed score with the default net was found | 30 min code with a test | no match on its own |
| S-116 | the trainer builds the first-layer table twice per step (CPU training: +13 %) | CONFIRMED | +13 % (+7.3 to +18.6) steps per second for training on a CPU with `--factor`, MEASURED on a Xeon Gold 6330 with made-up batches; the last two rounds of nets were trained on such a machine without a GPU; not measured on a GPU or a Mac | 5 min of code (patch ready) | 3 min of measuring, no training |
| S-113 | the packed tables alone | PLAUSIBLE | about +0.3 %, MEASURED on a Xeon Gold 6330, not clearly above the noise; Mac not measured | code done | measuring 2 min |
| S-108 | SEE looks up the same two slider attacks twice | PLAUSIBLE | about +0.4 %, MEASURED on a Xeon Gold 6330, not clearly above the noise | done as a patch | none |
| S-115 | SEE is asked for moves whose answer is already known | PLAUSIBLE | none seen on game positions; +0.26 % (+0.16 to +0.43) on bench positions, inside the noise, Xeon Gold 6330 | done as a patch | none |
| S-114 | neighbouring accumulator slots collide in the low 12 address bits | PLAUSIBLE | at most about +0.3 % with AVX-512, not above the noise; none with AVX2 | code 2 min | measuring 2 min |
| N-109 | train each half alone (`--phase`), and start from a net file | CONFIRMED | a tool for N-107 and N-112; small gain of its own, Elo unknown | code done | 15 min for one real run of the trainer. Training 4 to 15 min per half before the drop |
| N-110 | a tool that kills net ideas in 90 seconds without PyTorch | CONFIRMED | a cheap filter for ideas before the drop; no Elo of its own | code done | 30 min for the test (ESTIMATE) |
| N-111 | test a new input in a minute before a net is trained, and drop four of the six ideas now | CONFIRMED | saves training rounds on inputs the net already knows; no Elo of its own | code done as a prototype | 30 min to clean up; about 1 min per run |
| N-107 | a larger first layer before the drop only (H 512 / 256) | CONFIRMED | failed its second kill test on 27.12.2026 with 22M positions before the drop; with 59.5M it passed the limit on 28.12.2026. Its match on a node clock gave +2.55 +/- 2.21 on 29.12.2026, below the limit of +5: closed (docs/plan_net.md) | engine done, 1 h for a format 2 test | Training 25 min. Match about 2 h with 9 workers (ESTIMATE, about 13 s per game) |
| N-106 | a narrow expert for few pieces: the last stacks read only 128 of the 256 sums | CONFIRMED | expected gain: a few percent of work saved, quality open; Elo unknown | engine done, 1 h for the test | Training 10 min for both nets. Match about 3.5 h with 9 workers (ESTIMATE, 0.8 games per second) |
| N-112 | a real 6x6 net after the drop: 36 squares and a table for every king square | CONFIRMED | expected gain: small, exact king squares after the drop; Elo unknown | trainer and tests 2 h (ESTIMATE) | Training 35 min for both runs. Match about 2 h (ESTIMATE, as in N-107) |
| N-115 | at countdown 1 the net should also see the board without its rim | CONFIRMED | expected gain: real but only at countdown 1, which is 1.2 % of the positions; Elo unknown | code 3 to 4 h (ESTIMATE) | training a few minutes, match about 50 min (ESTIMATE, 5 min per 1,000 pairs, docs/plan_m6.md) |
| N-121 | `--init` hands down dead outputs: five nets of one line have the same three | CONFIRMED | expected gain: very small, one of 16 outputs in three stacks; Elo unknown | code done | test 20 min, no extra training time in a normal round |
| N-122 | train with a loss exponent above 2 | PLAUSIBLE | cheap to try; Elo unknown | done as a patch | training about 1 h (ESTIMATE from 56 to 78 min for the M6 nets on the Mac); match up to about 2 h on an idle Mac (ESTIMATE) |
| N-118 | label the old 212M positions again with the new net, for nets that start from zero | CONFIRMED | only for nets that start from zero; hours of computing, Elo unknown | code done | kill test about 35 min; relabeling of v2 11.8 h on the M5 Pro |
| N-108 | H 512 at the old price of the small layers: multiply two halves in place of squaring | CONFIRMED | expected gain: doubtful until a larger pack shows it, because 12 % more work must be won back; Elo unknown | engine 2 h with AVX, trainer 1 h | kill test 20 min, full training about 40 min (ESTIMATE), match about 4 h with 9 workers (ESTIMATE, about 13 s per game) |
| N-116 | the net also says how far it may be wrong, and the margins follow | CONFIRMED | step A: probably no gain. Step B: open; Elo unknown | step A done | match up to 42 min per value. Step B 3 h of code, a few minutes of training (ESTIMATE) |
| N-128 | countdown 1 uses the king buckets for after the drop, and their dead rim rows | CONFIRMED | expected gain: smaller and riskier than N-115 for the same countdown; Elo unknown | code 1.5 h (ESTIMATE) | training 10 min for both runs, match about 50 min (ESTIMATE) |
| N-125 | an input set of its own for the last eight plies | CONFIRMED | expected gain: small, and only with much more data; Elo unknown | code done | kill test 6 min; training 10 to 15 min per pack of rounds 2 and 3, longer with v2 (ESTIMATE); match up to 42 min |
| N-113 | last layers of their own for each of the last four plies | CONFIRMED | expected gain: probably none, the kill test limit of 0.3 is far above what the probe finds; Elo unknown | code done | kill test about 6 min; training 10 to 15 min on the M5 Pro (ESTIMATE, 0.91M positions/s without `--factor`); match up to 42 min |
| N-114 | a gain on everything that stands on the rim, one per countdown | CONFIRMED | expected gain: small, the probe is well below the limit of 0.3; Elo unknown | code done but for one test | kill test 5 min more; training 10 to 20 min (ESTIMATE, two sums per colour); matches up to 42 min and, at 0.8 games/s, about 3.5 h for 5,000 pairs |
| N-119 | teach the net to rank quiet moves after the drop | PLAUSIBLE | expected gain: unclear, better ranking did not mean a stronger net so far; Elo unknown | code 3 h | two full trainings of 6 epochs about 8 and 20 min on 70M positions, match up to 42 min (all ESTIMATE) |
| N-123 | a policy head: not for move ordering, at most for reductions | CONFIRMED | a good reason not to build a policy head; the table itself +0.52 +/- 0.54 in the screen, Elo unknown | code done | match up to 42 min. The head would take a day (ESTIMATE) |
| N-117 | `NetCorr`, a correction learnt during the search on the net's own features | CONFIRMED | expected gain: near zero by its own screen; Elo unknown | code done | 20 min for tests/test_options.py and test_threads.py. Match up to 42 min (docs/hunt.md) |
| N-127 | the 16 outputs also squared, as 32 inputs of the second small layer | CONFIRMED | expected gain: close to none; Elo unknown | engine 1 h with AVX | trainer 30 min, kill test 8 min, match about 4 h (ESTIMATE) |
| N-124 | a few "state rows", added like the countdown: rescue count before the drop, hanging pieces and mobility after it | CONFIRMED | expected to fail its own speed limit of 5 %; Elo unknown | engine done as a prototype | trainer and tests about 3 h; one training round; one match |
| N-129 | attack pairs on the small board, summed from scratch: cheap here, but only after its kill test | PLAUSIBLE | expected gain: small by the probe, for a file twice as large; Elo unknown | kill test 2 h of code and 10 min | the rest about a day, and one training round |
| I-119 | exact tables for 3 and 4 pieces, because the engine fails to mate in won pawnless endings (old ID I-15) | CONFIRMED | small: about 4 of 20,000 match games are affected directly (MEASURED); useful for exact labels (I-120) | code about 3 h (ESTIMATE) | match up to 42 min (rate from docs/results.md); no training |
| I-120 | the net calls drawn bishop-and-pawn endings won | CONFIRMED | a real error of the eval in a not so rare ending; Elo unknown | 1.5 h code (ESTIMATE) | training about 56 min, match up to 50 min (rates from docs/results.md) |
| I-118 | option MopUp, a small eval term that drives the lone king to the right corner | CONFIRMED | KBNK 39 to 53 mates of 60 at 50,000 nodes (MEASURED); almost no Elo, because about 1 game in 10,000 is lost this way | 30 min code with a test | match up to 42 min |
| I-121 | see a repetition one move before it happens (upcoming repetition) | CONFIRMED | at most 0.8 % fewer nodes (MEASURED upper bound), better draw scores after the drop, Elo unknown | 2 h code | up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md) |
| I-115 | reduce killer moves one ply less | CONFIRMED | 5 to 13 % more nodes to a depth (MEASURED), Elo unknown | code done | up to 42 minutes of match |
| I-123 | reduce a move off the rim less before the drop | CONFIRMED | +6 to 7 % nodes (MEASURED), Elo unknown; the related LMRCD leaned negative in the screen | code done | up to 42 minutes of match |
| I-124 | at countdown 1 and 2, order a piece that walks onto the rim last | CONFIRMED | 13 % of the moves searched at countdown 1 are throw-aways, but no fewer nodes (MEASURED); Elo unknown, probably near zero | code done (patch; drop values 1 and 2 before merging | 10 min); measuring up to 42 min; no training |
| I-111 | quiet history keyed by the pawn structure | CONFIRMED | no steady change in nodes, a cost in speed that was not measured, Elo unknown | 30 min code | up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md) |
| I-116 | LMRDeep's deeper depth is dropped in the PV re-search | CONFIRMED | acts on 1 to 7 % of the PV re-searches, +3 % nodes (MEASURED), Elo unknown | code done | up to 42 minutes of match |
| I-117 | after the drop every ending without pawns shares one correction entry | CONFIRMED | about 3 % of the nodes are affected, so very small; Elo unknown (`CorrPiece`, which also separates these endings, was NULL) | code done | up to 42 min (ESTIMATE, as above) |
| I-125 | history bonus for the quiet move before a fail low | CONFIRMED | no fewer nodes (MEASURED), Elo unknown; the related TTHist was NULL twice | 20 min code | up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md) |
| I-126 | reduce quiet checks that lose material | CONFIRMED | 0 to 5 % fewer nodes (MEASURED), Elo unknown; weak premise | code done | up to 42 minutes of match |
| G-117 | the trainer's CPU gradient function is never called by a test | CONFIRMED | low: only training on a CPU uses it, and the present code is right | 20 min | none |
| G-118 | the AVX-512 and AVX-VNNI net code is not built by make test on the Mac | CONFIRMED | low: a wrong branch would be found by test_nnue.py on the first box that builds it | 20 min code; a few seconds per run | none |
| G-105 | clock inputs from a GUI are untested (negative time, one-sided clock) | CONFIRMED | low: a guard for rare GUI input, the present code is right | 20 min | none |
| G-110 | `movetime` and the time scaling have no lower or upper pin | CONFIRMED | low: the clock is still kept, only the use of the time would change | 30 min | none |
| G-120 | test_wdl.py passes with the two tables of the model swapped | CONFIRMED | low: only the shown chances, not the moves | done in the patch | none |
| G-122 | `go` on a game that is already drawn is untested | CONFIRMED | low: a GUI normally ends such a game itself | 10 min | none |
| G-123 | PartialIter=false is run by no test that can see it | CONFIRMED | low: an option that is on by default, and its other value showed no fault | 15 min code | under 1 min per run |
| G-124 | no hashfull and seldepth, and long searches are silent between depths | CONFIRMED | low: display only, no effect on the moves | 30 min | 3 min speed check |
| G-125 | `go searchmoves` and `go mate` are accepted and silently do something else | CONFIRMED | low: analysis only; at least a message is worth its 5 minutes | 1 h | no measuring |
| G-126 | docs/design.md does not know LMRDeep, which is on by default | CONFIRMED | low: text only | 10 min | none |
| G-127 | docs/testing.md gives the wrong worker default for timed matches | CONFIRMED | low: text only, the tool does the right thing | 2 min | none |
| G-128 | Windows does not build, and only three missing library functions are in the way | CONFIRMED | low: a missing port that README names, not a fault | 30 min code with the job | no measuring time |
| G-113 | no way to give the engine a game from chess.com | CONFIRMED | low: a missing tool, nothing is wrong | 15 min with the patch | no measuring |
| G-129 | the play page can only play from the start, and nothing can be taken out | PLAUSIBLE | low: a missing feature of the play page | 1 h | no measuring |
| B-109 | the info lines do not name the move that PartialIter plays | REFUTED | low: cosmetic, 2 of 60 runs in one position by the finding's own count, and documented | 10 min code | no match |
| N-126 | a second, small net (H 64) where one side is far ahead in material | REFUTED | not worth building; the reason given for it is wrong by its own measurement | kill test 15 min. Only if it passes: 3 to 4 h of code | a match of about 3.5 h (ESTIMATE) |
| I-105 | the centipawn margins were accepted with v12k200; b2n needs wider ones | REFUTED | no gain to expect; a gain of 1 to 2 Elo is not excluded | code 2 min | up to 42 min on the M5 Pro (docs/hunt.md: 12.5 min per 3,000 pairs, ESTIMATE since b2n) |
| I-112 | the 64 cp cap cuts a fifth to two fifths of all corrections, but a larger cap is not better | REFUTED | no gain to expect from a larger cap | code none | up to 42 min per match (the figure of docs/hunt.md for this instrument, ESTIMATE) |

## Matches

Thirteen options (B-102 and twelve of sector I) were played on the rented box in the night from 23.12.2026 to 24.12.2026, one after the other, on the node clock with SPRT [0, 4]. Both sides had the speed patches. docs/results.md has the settings and the last matches.

| Option | Finding | Games | W / D / L | Elo | Ptnml | LLR | Verdict |
|---|---|---|---|---|---|---|---|
| `FailLowMove` | B-102 | 12,738 | 2,461 / 7,979 / 2,298 | +4.45 +/- 2.98 | 57 / 1228 / 3653 / 1357 / 74 | +2.956 | CONFIRMED |
| `FailBlend` | I-109 | 17,528 | 3,043 / 11,367 / 3,118 | -1.49 +/- 2.48 | 86 / 1730 / 5200 / 1669 / 79 | -2.956 | REJECTED |
| `FutLMR` | I-107 | 7,690 | 1,453 / 4,930 / 1,307 | +6.60 +/- 3.76 | 27 / 717 / 2217 / 851 / 33 | +2.956 | CONFIRMED |
| `QsTTStand` | I-104 | 11,708 | 2,182 / 7,501 / 2,025 | +4.66 +/- 3.05 | 49 / 1094 / 3423 / 1227 / 61 | +2.947 | CONFIRMED |
| `QsEvasion` | I-102 | 20,000 | 3,480 / 13,041 / 3,479 | +0.02 +/- 2.28 | 82 / 1930 / 5967 / 1947 / 74 | -1.301 | NULL |
| `Hindsight` | I-110 | 20,000 | 3,565 / 12,898 / 3,537 | +0.49 +/- 2.31 | 92 / 1918 / 5944 / 1962 / 84 | -0.652 | NULL |
| `SingCutNeg` | I-108 | 20,000 | 3,482 / 12,991 / 3,527 | -0.78 +/- 2.30 | 76 / 1969 / 5982 / 1870 / 103 | -2.411 | NULL |
| `KingLost` | I-103 | 20,000 | 3,565 / 12,957 / 3,478 | +1.51 +/- 2.23 | 79 / 1784 / 6181 / 1883 / 73 | +0.841 | NULL |
| `DeltaVal=150` | I-106 | 8,640 | 1,627 / 5,535 / 1,478 | +5.99 +/- 3.55 | 28 / 802 / 2539 / 895 / 56 | +2.971 | CONFIRMED |
| `PawnHist` | I-111 | 20,000 | 3,549 / 13,036 / 3,415 | +2.33 +/- 2.28 | 90 / 1832 / 6008 / 1994 / 76 | +1.930 | NULL |
| `PriorBonus` | I-125 | 20,000 | 3,551 / 12,946 / 3,503 | +0.83 +/- 2.29 | 65 / 1955 / 5939 / 1949 / 92 | -0.165 | NULL |
| `LMRKiller` | I-115 | 14,154 | 2,438 / 9,193 / 2,523 | -2.09 +/- 2.76 | 65 / 1436 / 4152 / 1367 / 57 | -2.967 | REJECTED |
| `TimeEarly=50` | I-114 | 5,076 | 925 / 3,357 / 794 | +8.97 +/- 4.39 | 12 / 410 / 1578 / 511 / 27 | +2.946 | CONFIRMED |
| `DeltaVal=200` against 150 | I-106 | 20,000 | 3,520 / 13,059 / 3,421 | +1.72 +/- 2.27 | 83 / 1849 / 6027 / 1968 / 73 | +1.093 | NULL |
| `TimeEarly=100` against 50 | I-114 | 8,068 | 1,459 / 5,283 / 1,326 | +5.73 +/- 3.33 | 20 / 622 / 2627 / 735 / 30 | +2.953 | CONFIRMED |
| `TimeEarly=150` against 100 | I-114 | 20,000 | 3,446 / 13,154 / 3,400 | +0.80 +/- 2.04 | 49 / 1567 / 6728 / 1601 / 55 | -0.074 | NULL |

The five options that passed are in the engine and on by default. The others are not in the engine; their patches are kept outside the repository. With the speed patches they gave +23.70 +/- 2.92 Elo against v1.1 in 10,000 games at 5+0.05 on a real clock. The entries below were written before these matches, so "Elo unknown" there is out of date for the thirteen options.

**Done since the report was written:** B-102, B-112, G-113, G-129, I-101, I-104, I-106, I-107, I-114, S-101, S-102, S-104 to S-112, S-114 and S-115.

## B: Bugs

### B-101: the last match of the box plan gives the reference engine the new net

- **Where:** tools/box_plan.py:35 (NET), 183, function Plan.finish
- **What:** The final match passes `--b-opt EvalFile={NET}` to engines/base/trapdoor. Commit 7191503 changed NET from v12k200 to b2n, so the reference now plays with b2n and not with its own net.
- **Why:** The file header and docs/box.md say the reference has the search and the net of 1.0. With the generated command the gain of b2n is on both sides. If no round net wins, both sides play b2n. The one number that the run exists for then leaves out the net, and `box_step.py verdict` does not show it. The matches in docs/results.md (+48.01 and +40.70) used v12k200 for the reference, so they are not affected.
- **Change:** Give the reference its own constants in tools/box_plan.py: `REF_NET = "nets/v12k200_df2c80e038b1.nnue"` and `REF_OPTS = " --b-opt LMRDeep=false"`. finish() passes REF_NET as net_b of "final" and adds REF_OPTS to its options. This works for a base frozen from 3347631, which has b2n and LMRDeep built in, and it is how the match for v1.1 was played. B-10-1.patch (no EvalFile for side B) is not enough: it uses the net inside the base, and no commit has both the final promotion rule and the old net. If v1.1 becomes the reference, set REF_NET to b2n, drop REF_OPTS and correct the header and docs/box.md.
- **Evidence:** MEASURED, box_plan.build() for 96 threads and 30 h prints for "final": `match.py build/trapdoor engines/base/trapdoor ... --a-opt EvalFile=runs/box/b2.nnue ... --b-opt EvalFile=nets/b2n_f7bba62ca0b1.nnue`. `git log -G'^NET' -- tools/box_plan.py` shows the change in 7191503.
- **Checked again:** Built the plan for 96 threads and 30 h: the job "final" has `--b-opt EvalFile=nets/b2n_f7bba62ca0b1.nnue` for engines/base/trapdoor, and git log shows that 7191503 changed NET. The proposed patch removes the option, but it helps only if the base binary has the old net built in, and no commit has the final promotion rule together with that net (3347631 comes after 7191503 and 01b2db0).
- **Status:** CONFIRMED. Medium: the last match of the plan does not measure what its text says, but no published result is affected
- **Risk:** The constants must be changed when another reference is chosen. LMRDeep=false needs a base that knows this option (3347631 does).
- **Test:** A new check that imports tools/box_plan.py (tools/box_selftest.py does not do that today): the "final" job of box_plan.build() must name REF_NET for side B, and not NET.
- **Effort:** 10 min code, no measuring
- **Depends on:** G-115 (which commit the reference is built from)

### B-102: a fail low writes an arbitrary move into the hash table

- **Where:** src/search.c:1522-1524, search (used at 1565 and 1586)
- **What:** `best_move = m` is set for every new best score, also when no move raises alpha. A fail-low node then stores the move with the highest upper bound over the move already in the table. qsearch does it the other way (sets the move only above alpha).
- **Why:** MEASURED on bench: 367 of 2,695 fail-low stores (14 %) replaced a different stored move, 105 of them from a lower or exact bound entry. The test `!best_move` in the correction history update (line 1565) can never be true, and 397 fail lows (15 %) skipped that update because the arbitrary move was a capture. Old B-13 saw the root case only (playing such a move); it is open, low. The new reason: it happens at every node and feeds move ordering, IIR, singular and the correction history.
- **Change:** in the move loop of search, move `best_move = m;` inside `if (s > alpha) {`. `tt_store` already keeps the old move when it gets 0. Prototype: B-03-1.patch. New bench and search signatures.
- **Evidence:** MEASURED, default net. `bench`: 58667 before, 49085 after. 40 positions from openings/trapdoor_2-6_seed2_20k.epd, each from a cleared table: `go depth 9` 963,706 and 572,983 nodes (-41 %), `go depth 13` 14,404,911 and 7,251,212 (-50 %). With `IIR=false` on both sides `go depth 9` gives 1,210,514 and 1,031,226 (-15 %), so most of the saving comes from nodes that have no table move now and are reduced by IIR. Fewer nodes to a depth are therefore no proof of strength. Tactics at 20,000 nodes: 211 of 212 with the hand-written eval and 209 of 212 with the net, the same before and after. test_mate and test_exact pass. Elo unknown.
- **Checked again:** Counters in a copy gave the same numbers on bench: 2,695 fail-low stores, 367 replaced another move, 105 of them from a lower or exact entry, 397 skipped the correction update. With the patch bench is 49085, and tactics (hand-written eval 211 of 212, net 209 of 212, both as before), mate and exact pass. 40 positions to depth 9: 963,706 and 572,983 nodes, but with IIR off on both sides 1,210,514 and 1,031,226, so most of the saving comes from extra IIR reductions.
- **Status:** CONFIRMED. Elo unknown; low to medium as a defect: no wrong result was shown, only a doubtful move in the table
- **Risk:** strength can go either way. test_exact and test_tactics cover correctness.
- **Test:** `python3 tools/match.py build/failmove build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4` (build/failmove = the patched engine). Without `--pairs` match.py plays only 100 pairs. At most about 42 min, ESTIMATE from 12.5 min per 3,000 pairs (docs/hunt.md, older net). If it fails, test it again with IIR for a node only when the table has no entry at all.
- **Effort:** 5 min code, about 42 min match.
- **Depends on:** none

### B-103: a toggle confirmed only with a 1 MB hash is switched on in the last match

- **Where:** tools/box_step.py:72-83, function options (used by tools/box_plan.py:182)
- **What:** options() takes every CONFIRMED result of a campaign and ignores its "both" field. TTBucket was confirmed with Hash=1 on both sides. With the default 64 MB hash it gained nothing (-0.56 +/- 4.10, docs/results.md), so it is off by default.
- **Why:** The gate of the final match reads campaigns/m10_search.json and adds `--a-opt TTBucket=true` at the normal 64 MB hash. So "everything against the reference" does not play the engine as it is released. This happens even if the search jobs fail (B-104), because the old state is still there.
- **Change:** Patch B-10-2.patch: `if r["verdict"] == "CONFIRMED" and "both" not in r:`.
- **Evidence:** MEASURED: `python3 tools/box_step.py options campaigns/m10_search.json` prints `--a-opt LMRDeep=true --a-opt TTBucket=true`. With the patch it prints `--a-opt LMRDeep=true`.
- **Checked again:** `python3 tools/box_step.py options campaigns/m10_search.json` prints `--a-opt LMRDeep=true --a-opt TTBucket=true`, with the patch only LMRDeep. The state entry has `both: Hash=1`. Since then docs/results.md has the 64 MB match, -0.56 +/- 4.10, and says that the option stays off.
- **Status:** CONFIRMED. Medium: the last match would play with an option that docs/results.md says stays off; the measured cost is about zero
- **Risk:** A later "both" test that should count would be left out too. That is the careful side.
- **Test:** box_selftest.py: a state with a CONFIRMED entry that has "both" adds no option.
- **Effort:** 10 min code
- **Depends on:** none; G-115 names the same trap in its text

### B-104: the box plan still runs the finished M10 campaign, and its search jobs fail

- **Where:** tools/box_plan.py:37 (CAMPAIGN), 160-168 Plan.search, 189-222 build
- **What:** campaigns/m10_search.json is complete and was started with another binary (bench 120,903). The jobs "search" and "search-rest" still run `campaign.py --campaign m10`, which stops at the bench check before it looks for open tests.
- **Why:** Both jobs end as failed. The plan gives this campaign the hours left after data, nets and matches (1.2 to 19.2 h in docs/box.md), and only filler data uses them. tools/box_dryrun.py cannot see it, because it starts a new state with --only.
- **Change:** In box_plan.build(): load the campaign state and call `campaign.plan(st, tests)`. If it is empty, add neither search job, add their hours to the data rounds, call finish() with `after=[last]`, and still set `p.state` for the gate. When a next round is defined, CAMPAIGN names it. Update the "Plan" section of docs/box.md.
- **Evidence:** MEASURED on build/trapdoor of 6cde631 with a copy of the state: `python3 tools/campaign.py --campaign m10 --state COPY` gives `campaign: ... has bench 121,326, the campaign was started with 120,903. Rebuild the campaign's commit, or start a new state file.` and exit 1.
- **Checked again:** Ran campaign.py with a copy of the state: bench 121,326 against 120,903, exit 1. All 12 tests of the round have a verdict. The plan for 96 threads and 30 h still has the filler "search" and "search-rest" with 10.7 hours.
- **Status:** CONFIRMED. Medium: hours of a rented box go to a job that ends at once, and only filler data uses them
- **Risk:** The hours table changes. tools/box_dryrun.py covers the queue; tools/box_selftest.py does not build a plan.
- **Test:** A new check that imports tools/box_plan.py (tools/box_selftest.py does not do that today): with a state that holds every test, the plan has no search job.
- **Effort:** 30 min code
- **Depends on:** none; G-115 also asks for the change of docs/box.md

### B-105: SEE does not see a pawn that can promote in place

- **Where:** src/search.c:528-579, see_ge
- **What:** after the drop a pawn on its last rank can capture by promoting in place. `pos_attackers` sees it only as a pawn, which attacks nothing on the 6x6 board, so see_ge leaves it out of every exchange, for both sides.
- **Why:** Position `8/3P4/8/8/3r1Q2/2q5/4K1k1/8 w - - 0 20`, move f4d4: queen takes rook, queen takes back, then d7=Q takes the queen. see_ge(f4d4, 0) returns 0 (loses material), correct is 1. QsSEE, SEEPrune and BadCaptLast act on that value. With the hand-written eval quiescence skips the move (891, and 910 with QsSEE off). With the default net the quiescence score is 1202 either way, so no harm was shown there. The other way round, a move into the reach of an enemy pawn of this kind looks safe: in `8/5k2/8/8/3n1R2/6K1/3p4/8 w - - 0 20` f4d4 is worth 300 to see_ge, but -180 after d2=Q takes back.
- **Change:** Use B-04-1.patch: pawns of `pos_in_place` of both colours count as queens in see_ge (added to `diag`, `line` and `att`, taken out of the pawn step). The branch is marked unlikely, so other positions pay little. B-03-2.patch does the same and also adds the knight reach, but it then ranks that knight as a queen. Both give the same exchange values in the positions above.
- **Evidence:** MEASURED with a small harness that includes search.c. Before: see_ge 0, qsearch 891 (QsSEE=1) and 910 (QsSEE=0). After: see_ge 1, qsearch 910 both. Same for `8/3P4/8/8/3p1R2/2q5/4K1k1/8 w - - 0 20` (458 and 482, after: 482). Patched: bench 58667, tactics 211 of 212, symmetry passes. perftbench and speed not run.
- **Checked again:** A harness around search.c gave see_ge(move, 0) = 0 in all three positions and 1 with either patch; by row 10 of docs/rules.md the pawn may promote and take back. With the hand-written eval quiescence changes from 891 to 910, 458 to 482 and 475 to 510. With the default net it is the same with and without the fix (1202, 1005, 648). Both patches keep bench 58667; for B-04-1.patch perftbench, symmetry and tactics are also unchanged.
- **Status:** CONFIRMED. Low: wrong exchange value in rare positions, and no changed score with the default net was found
- **Risk:** a wrong x-ray update; test_symmetry and test_tactics. Small cost in see_ge after the drop.
- **Test:** Add the positions above as see_ge checks (for example in search_check). Then `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64`. No match: the case is too rare to measure.
- **Effort:** 30 min code with a test, no match on its own.
- **Depends on:** none

### B-106: match.py hangs for ever when one of its workers is killed

- **Where:** tools/match.py:520, main (`pool.imap`)
- **What:** multiprocessing.Pool replaces a killed worker, but the pair it held is lost. `imap` waits for that index, so no later pair is counted or saved. spsa.py checks for this; match.py does not.
- **Why:** input: a match with `--workers 2 --pairs 30 --go "go nodes 3000"`, one worker killed after 2 saved pairs (as the out-of-memory killer does). Actual: 40 s later the process still runs, 2 of 30 pairs saved, no message. Correct: an error. A campaign started by hand stands still with it. The box queue restarts a silent job only after 20 minutes (`QUIET`, read).
- **Change:** G-06-2.patch: remember the worker PIDs, take results with `results.next(1)`, and on a timeout with a changed set of PIDs exit with a message. `--state` then goes on.
- **Evidence:** MEASURED. Unpatched: `40 s later: exit None, saved 2 of 30, last pair saved 40 s ago`. Patched: `40 s later: exit 1, saved 2 of 30`. The patched match.py also passes tests/test_runner.py and the `--state` part of test_match.py.
- **Checked again:** Killed one of two workers after 2 saved pairs of 30: the unpatched match.py still ran 25 s later with 3 pairs saved and no message. The patched one stopped after 1.5 s with exit 1 and "a worker was killed; the same command goes on". tests/test_runner.py passes with the patch.
- **Status:** CONFIRMED. Medium: no wrong result, but an unattended match or campaign stands still with no message
- **Risk:** `pool._pool` is private (spsa.py uses it too). The pair order stays; test_runner.py checks it.
- **Test:** in tests/test_match.py start a match with 2 workers, kill one child of the match process after the first saved pair, expect exit 1 within 30 s.
- **Effort:** 15 min code and test; no match.
- **Depends on:** none

### B-107: spsa.py goes on with another net under the same file name

- **Where:** tools/spsa.py:101-102, main
- **What:** the state header stores `--opt` values with `match.shown`, which keeps only the file name. match.py stores the hash of such a file.
- **Why:** run with `--opt EvalFile=runs/n.nnue --state runs/s.json`, replace runs/n.nnue by another net, run the same command. Actual: `goes on after 4 pairs`, exit 0. Correct: refused, `different: opt`. tools/box_plan.py names the net of a round by a fixed name (runs/TAG.nnue), so a repeated pick step can change it under a tuning state (read).
- **Change:** G-06-1.patch: put `match.file_id(v)` into the header when the value is a file, as `state_header` of match.py does.
- **Evidence:** MEASURED, both behaviours above, before and after the patch. `match.py --state` refuses the same change today: `belongs to another match, different: a`.
- **Checked again:** Started a tuning, stopped it, put another net under the same file name and gave the same command: the unpatched spsa.py printed `goes on after 50 pairs`, the patched one refused with `different: opt`.
- **Status:** CONFIRMED. Low: it needs a net replaced under a tuning that is in progress, but then the values mix two evals with no message
- **Risk:** an old state with an `--opt` file is refused once, because the header has a new form. Finish a running tuning first.
- **Test:** With G-119 (a test that runs spsa.py): the two runs above; the second must exit 1.
- **Effort:** 5 min; no match.
- **Depends on:** none

### B-108: ending a `go infinite` also cuts an earlier search that is still running

- **Where:** src/uci.c:830 and src/uci.c:839, reader (threshold in stop_upto, src/uci.c:768)
- **What:** `stopped` is one mark that ends every go up to a number. When a later command or the end of the input ends a queued `go infinite`, the mark also ends the running or queued finite go before it.
- **Why:** input `go depth 9`, `go infinite`, then end of input (start position, built-in net, one thread). Actual: the first answer is `bestmove b1c3` after 1024 nodes. Correct: `bestmove d2d4` after 15462 nodes, as `go depth 9` alone gives. A `position` line in place of the end of input does the same. This breaks the promise of the header that any other command waits for the search. Only scripts that queue two go lines without stop are touched; a UCI GUI does not.
- **Change:** apply B-06-1.patch. A second mark `ended` is raised by stop, quit, a later command and the end of the input; `stopped` only by stop and quit. cmd_go points `lim.stopped` at `ended` for an infinite go and at `stopped` otherwise. `stop` and `quit` still end everything read before them.
- **Evidence:** MEASURED. `printf "go depth 9\ngo infinite\n" | build/trapdoor` on 6cde631 prints `info nodes 1024`, `bestmove b1c3` twice. With the patch: `info nodes 15462`, `bestmove d2d4`, then `info nodes 1024`, `bestmove d2d4`. With `stop` as third line both builds cut both searches (intended). With the patch: bench 58667, perftbench 14272527, tests/test_go.py passes on release and debug, the random stress passes.
- **Checked again:** `go depth 9` and `go infinite`, then the end of the input: the first answer is b1c3 after 1024 nodes, alone it is d2d4 after 15462 nodes. A `position` line as third line does the same. With the patch the first answer is d2d4 after 15462 nodes, bench and perftbench are unchanged and tests/test_go.py passes on the release build.
- **Status:** CONFIRMED. Low: only scripts that queue two go lines are touched, no UCI GUI does that
- **Risk:** a `go infinite` that nothing ends would hang; tests/test_go.py covers the later command and the end of the input.
- **Test:** in tests/test_go.py send `go depth 9` and `go infinite` in one write, then close the input; the first answer must have the move and node count of `go depth 9` alone.
- **Effort:** 15 min code and test, no match
- **Depends on:** none

### B-110: setoption refuses a tab or a double space

- **Where:** src/uci.c:671-683, set_option
- **What:** `cmd_position` and `cmd_go` accept tabs and repeated spaces, `setoption` does not. It looks for the exact text `name ` and ` value`, and it does not skip spaces before the name.
- **Why:** `setoption name  Hash value 16` (two spaces) gives `info string error unknown option  Hash`. `setoption<TAB>name<TAB>Hash<TAB>value<TAB>16` gives `setoption needs name NAME value VALUE`. `setoption name Hash<TAB>value 16` gives `unknown option`. UCI says that any run of white space separates tokens. The option keeps its old value. The error line is printed, so tools/match.py would not miss it.
- **Change:** B-07-2.patch: turn tabs into spaces in `args`, then `while (nm && nm[5] == ' ') nm++;` before the name is cut.
- **Evidence:** MEASURED. The three lines above give the errors on base. With the patch all three are accepted without a line, `isready` answers `readyok`. bench 58667, perftbench 14272527, tests/test_options.py, test_go.py and test_multipv.py pass.
- **Checked again:** The three lines give `unknown option  Hash`, `setoption needs name NAME value VALUE` and `unknown option` on the base; with the patch all are accepted. bench, perftbench and tests/test_options.py are unchanged or pass. The error is always printed, so nothing fails in silence.
- **Status:** CONFIRMED. Low: no known GUI or tool of the project sends such a line, and the error is printed
- **Risk:** a tab inside an `EvalFile` path becomes a space. tests/test_options.py covers the normal forms.
- **Test:** in tests/test_options.py, send the three lines and require no `info string error`.
- **Effort:** 5 min code, no match.
- **Depends on:** none

### B-111: train.py run crashes after the first epoch if the pack has no validation position

- **Where:** tools/train.py:509, cmd_run (also line 482 with --init)
- **What:** `val_loss = sum(parts) / len(val_order)` divides by zero when PACK.val is empty. `pack` writes such a pack without a warning, and `run` does not check it.
- **Why:** A small pack (a smoke test) can have 0 validation positions, because only one game start in 50 goes to validation. The first epoch is trained, then `ZeroDivisionError` comes before last.pt is saved. Correct: stop before training with a message. For a full 200-game shard the chance is about 0.98^200 = 2 % (ESTIMATE), so large runs are not affected.
- **Change:** in cmd_run, after `n_train, n_val = ...`: `if not n_val: sys.exit("no validation positions: pack more games")`.
- **Evidence:** MEASURED: `build/trapdoor datagen tiny/shard_00000.tdd 4 1 300`, then `python3 tools/train.py pack tiny tiny.pack` prints `train 203` and `val 0`. cmd_run on that pack with a stand-in for torch: `ZeroDivisionError: division by zero` at tools/train.py:509 after the first epoch, nothing saved. Not run with the real torch.
- **Checked again:** `pack` of a 4-game shard gave train 203 and val 0. cmd_run of tools/train.py on that pack, with a stand-in for torch, went through the epoch and then stopped at line 509 with ZeroDivisionError before any save. Not run with the real torch.
- **Status:** CONFIRMED. Low: only very small packs, and it stops loudly
- **Risk:** none seen; tests/test_traindata.py covers pack, not run.
- **Test:** `python3 tools/train.py run tiny.pack --name x --batch 64 --epochs 1` on the pack above, on a machine with torch: must stop with the message.
- **Effort:** 2 minutes of code, no measuring, no training.
- **Depends on:** none

### B-112: play.py accepts a foreign host name, so DNS rebinding reaches the local server

- **Where:** tools/play.py:222-236, make_handler (do_GET, do_POST)
- **What:** do_POST only compares Origin with the Host header that the client sent, and do_GET checks nothing. A web page whose name is changed to resolve to 127.0.0.1 has matching Origin and Host.
- **Why:** While play.py runs, such a page can read the game, move, reset it and start searches. No files or commands are reachable, the damage is the game and CPU time.
- **Change:** In both handlers answer 403 unless the Host header is `127.0.0.1:PORT` or `localhost:PORT` (PORT from self.server.server_port).
- **Evidence:** MEASURED with Host `rebind.example:8799` and the same Origin: GET /api/state 200, POST /api/move 200 (e2e4 was played), POST /api/engine 200. A different Origin gives 403. The DNS step itself was not run.
- **Checked again:** With a foreign Host header and the same Origin: GET /api/state 200, POST /api/move 200 (e2e4 was played), POST /api/engine 200. With the right Host and a foreign Origin: 403. The DNS step was not run, and the server listens on 127.0.0.1 only.
- **Status:** CONFIRMED. Low: only while play.py runs, and only the game and CPU time are reachable
- **Risk:** Someone who opens the page under another name (a port forward with its own host name) gets 403.
- **Test:** Request with a foreign Host, expect 403.
- **Effort:** 10 min code
- **Depends on:** none

## S: Speed with the same output

All patches in one build (S-101, S-102, S-104 to S-112, S-114 and S-115), `S-ALL.patch`. Bench 58667, perftbench 14272527 and all node counts are the same as before. MEASURED on the Xeon with tools/speed.py, 12 rounds, Hash 64:

| Build | Game positions | Bench positions |
|---|---|---|
| AVX-512 | +14.24 % (+13.95 to +14.46) | +19.68 % (+19.40 to +19.88) |
| AVX2 | +8.37 % (+8.08 to +8.44) | +10.74 % (+10.58 to +10.99) |
| AVX-512, both sides built with PGO | +10.02 % (+9.75 to +10.20) | not measured |

The same code against itself gave +0.04 % (-0.16 to +0.23) on game positions and +0.07 % (-0.10 to +0.25) on bench positions. The gains of S-103 (PGO) and S-104 overlap, so they do not add up. None of this was measured on another processor, and several patches change x86 code only.

### S-101: AVX-512 first small layer with one register per output

- **Where:** src/nnue.c:531, layer1 (AVX-512 branch, lines 552-569); take_stack, line 115; struct Stack, line 49
- **What:** The loop broadcasts every group of four inputs and loads 64 weights for it, 256 loads for H 256. With one register per output (16 of the 32) the inputs are loaded 64 at a time and each weight is read as the memory operand of dpbusd, 136 loads, followed by one 16-way horizontal add.
- **Why:** faster evaluation with the same output on CPUs with AVX-512.
- **Change:** S-02-3.patch (applies to 6cde631 and measured on v1.1). Stack gets w1_rows (the weights again in file order, output by output, 32 KB per stack at the largest H), take_stack fills it, the AVX-512 branch of layer1 is replaced, layer1 takes the Stack. NEON, AVX2 and plain code are unchanged.
- **Evidence:** MEASURED, Intel Xeon Gold 6330 (AVX-512), Linux, clang 21: tools/speed.py with S-02-3.patch, game positions +3.59 % (+3.24 to +3.83), 2,270,004 identical nodes; bench positions +4.66 % (+4.36 to +4.87), 3,324,853 identical nodes. bench 58667, perftbench 14272527, tests/test_nnue.py passed against a plain build. Mac: not measured; the changed loop is not compiled there.
- **Checked again:** The AVX-512 code ran on the Mac with its instructions emulated in C, with and without VNNI: bench 58667, perftbench 14272527, tests/test_nnue.py passes, and the address and undefined sanitizers report nothing. 15 extra nets with H 32 to 1024 and weights at both ends of 8 bits gave the same scores and search as the plain build, 0 symtest failures. All loads are aligned and end with the arrays, because H is a multiple of 32.
- **Status:** CONFIRMED. +3.6 % on game positions, +4.7 % on bench positions, MEASURED on a Xeon Gold 6330 with AVX-512; nothing on other targets
- **Risk:** A wrong order in the horizontal add changes scores; tests/test_nnue.py and bench catch it, but only on a machine with AVX-512. `make test` on a Mac never compiles this code. The new array adds 256 KB. Zen 4 and Zen 5 were not measured.
- **Test:** tests/test_nnue.py on a native build on an AVX-512 machine against build/trapdoor-plain; `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000`
- **Effort:** 10 min code (patch ready), 2 min measuring
- **Depends on:** none

### S-102: `pick` takes the highest score several moves at a time

- **Where:** src/search.c:906-920, `pick`
- **What:** `pick` walks the rest of the list one score after the other, and each step waits for the one before it. AVX-512 can compare eight scores at once (AVX2 four), then look up where the maximum stands.
- **Why:** The loop takes about 3 % of the cycles in a search of the game positions. The move order stays the same: the new code returns the first index of the highest score, like the old loop, even if two scores were equal.
- **Change:** apply S-06-5.patch. It adds `best_at(sc, n, i)` with an AVX-512 path (masked loads and maximum, then a masked compare for the index), an AVX2 path and the old scalar loop for all other targets, and `pick` calls it. Apple Silicon takes the scalar loop, so its code does not change in meaning.
- **Evidence:** MEASURED, Intel Xeon Gold 6330 (AVX-512), Linux, clang 21, tools/speed.py (old against new v1.1). Bench 58,667, perftbench 14,272,527, node counts identical.

  | Build and patch | Positions | Speed | 95 % interval |
  |---|---|---|---|
  | native (AVX-512), S-06-5.patch | bench, depth 13 | +3.90 % | +3.66 to +4.10 |
  | native (AVX-512), S-06-5.patch | games | +1.88 % | +1.73 to +2.23 |
  | AVX2 only, S-06-4.patch (same AVX2 code) | bench, depth 13 | +0.94 % | +0.61 to +1.21 |
  | AVX2 only, S-06-4.patch | games | +0.37 % | +0.30 to +0.57 |

  `make sanitize` with clang on the same machine, native and AVX2: bench and perftbench as above, no report. On Apple Silicon the release build with S-06-5.patch gives the same bench and perftbench.
- **Checked again:** `best_at` against a plain loop on 834,000 lists of 1 to 300 scores, with equal and extreme values, in blocks of the exact size: 0 wrong for the scalar, AVX2 (Rosetta) and emulated AVX-512 code, and no sanitizer report. bench and perftbench are unchanged on the Mac and AVX2 builds of S-06-5.patch, and in the emulated AVX-512 build of S-ALL.patch.
- **Status:** CONFIRMED. +1.7 to +1.9 % on game positions with AVX-512, +0.4 % with AVX2, MEASURED on a Xeon Gold 6330; none on Apple Silicon
- **Risk:** three versions of one function. A wrong one changes the node count, which bench shows for the version of the machine it runs on. Run bench on an AVX2 build too (`-mavx2`) and on the Mac.
- **Test:** existing: bench and perftbench. No match needed.
- **Measure later:** S-06-4.patch also holds a NEON path (two scores at a time) that nobody has measured. It may well be no faster than the scalar loop on Apple cores, so it is left out of S-06-5.patch. On an idle Mac, about 2 min (ESTIMATE from the box runs): apply S-06-4.patch to a copy, `make release`, then `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000`.
- **Effort:** code 10 min, measuring 5 min.
- **Depends on:** none

### S-103: on x86 the profile-guided build is 6 to 7 % faster, and the docs say PGO gives no speed

- **Where:** Makefile:122, target pgo; Makefile:94, target dist; docs/results.md:466-476 and 240; README.md:50; tools/box_setup.sh:87-104 (already picks the fastest build)
- **What:** The "PGO gives no speed" result was measured on an Apple M5 Pro only, with a training net of random weights (an older run there with a trained net gave +3.27 %). On x86, with the built-in net in the training, today's `make pgo` gives a clear gain. README names only `make release`, and `make dist` builds both slices without a profile.
- **Why:** The same search uses 9 % fewer instructions. PGO inlines update_fast, see_ge, score_quiets, corrected, tt_read and others that the release build calls.
- **Change:** 1. README.md, after `make release`: "On x86 Linux with clang, `make pgo` builds build/trapdoor-pgo, about 7 % faster." 2. docs/results.md: add the table below and limit the old sentence to Apple M5. 3. Nothing to change for rented boxes: tools/box_setup.sh already takes the PGO build when it is the fastest. 4. For the dist x86_64 slice, first measure PGO on an Intel Mac; do not change dist without that.
- **Evidence:** MEASURED, Xeon 6330, clang 21, Mac: not measured.

  | Build against release | Positions | Speed (95 %) |
  |---|---|---|
  | native, `make pgo` | 60 from games, 50,000 nodes | +7.12 % (+6.68 to +7.27) |
  | native, `make pgo` | bench, depth 13 | +7.17 % (+6.93 to +7.38) |
  | -mavx2 -mbmi -mbmi2 -mpopcnt, same PGO steps | 60 from games | +5.86 % (+5.55 to +6.12) |

  The 60 game positions are not in the training. bench = 58667 on the PGO builds.
- **Checked again:** The lines in the Makefile and the docs are right, and both intervals are far above the noise. `make pgo` with S-ALL.patch on the Mac also gives bench 58667. Part of the advice is already done: tools/box_setup.sh builds with gcc, with clang and with clang and a profile, and keeps the fastest.
- **Status:** CONFIRMED. +7.1 % against `make release` with AVX-512, +5.9 % with AVX2, MEASURED on a Xeon Gold 6330; about +3 % is left on top of all other patches (calculated from separate runs)
- **Risk:** A new source needs a new profile; `make pgo` needs Python and llvm-profdata. tests/test_bench.py on build/trapdoor-pgo catches a changed search.
- **Test:** On the box: `make CC=clang pgo && python3 tools/speed.py build/trapdoor build/trapdoor-pgo --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000`.
- **Measure later:** no patch; on the Mac, idle: `make pgo && python3 tools/speed.py build/trapdoor build/trapdoor-pgo --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000` (ESTIMATE about 2 min)
- **Effort:** 15 min text; 2 min measuring
- **Depends on:** none, but it overlaps with S-104 and the other speed patches: together they give +14.24 % on release builds and +10.02 % when both sides are PGO builds, so the gains do not add up

### S-104: force three hot functions inline (+2.5 % with AVX-512, +0.7 % with AVX2)

- **Where:** src/nnue.c:409, update_fast; src/search.c:820, score_moves; src/search.c:862, score_quiets
- **What:** The release build calls these three from the hottest code. Marking them `static inline __attribute__((always_inline))` changes three lines and gets part of the PGO gain in `make release` and `make dist`.
- **Why:** update_fast runs in most evaluations and the two scoring functions in most nodes. PGO inlines them, the plain -O3 -flto build of clang 21 does not (seen with perf: the symbols are gone from the PGO profile).
- **Change:** S-09-1.patch.
- **Evidence:** MEASURED, Xeon 6330, clang 21, tools/speed.py, bench 58667, perftbench 14272527. Mac: not measured.

  | Patch | Build, positions | Speed (95 %) |
  |---|---|---|
  | S-09-1.patch (all three) | native, games | +2.57 % (+2.40 to +2.86) |
  | S-09-1.patch | native, bench depth 13 | +2.65 % (+2.40 to +2.80) |
  | S-09-1.patch | avx2, games | +0.66 % (+0.45 to +0.95) |
  | S-09-3.patch (update_fast only) | native, games | +1.41 % (+1.27 to +1.67) |
  | S-09-4.patch (two scoring functions) | native, games | +1.16 % (+0.82 to +1.35) |

  With the patch tests/test_nnue.py passed on the release build; the debug and gcc builds also give bench 58667.
- **Checked again:** Read the patch: three function headers, no change of the logic. bench and perftbench are unchanged on the Mac and AVX2 builds, and it compiles without a warning for 14 targets with two clang versions. Apple clang also keeps the three functions out of line in today's release build, so the patch changes the Mac code too.
- **Status:** CONFIRMED. +2.5 % on game positions with AVX-512, +0.7 % with AVX2, MEASURED on a Xeon Gold 6330 (clang 21); Mac not measured
- **Risk:** The inliner of another compiler may already do this (no gain) or lay out the code worse. No change of the search: tests/test_bench.py and tests/test_nnue.py catch it. A PGO build should gain little more from it (ESTIMATE, not measured).
- **Test:** `make test`, then the speed command on the Mac before the commit.
- **Measure later:** S-09-1.patch, in a patched copy: `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000`
- **Effort:** 5 min code; 2 min measuring
- **Depends on:** none, but it overlaps with S-103: a PGO build already inlines the three

### S-105: AVX2 first layer: add two input groups in 16 bits before madd

- **Where:** src/nnue.c:570-596, layer1 (AVX2 branch without AVX-VNNI); the check goes in take_stack, src/nnue.c:115
- **What:** Each group of 4 inputs now costs maddubs, madd and add. When the weights allow it, the maddubs results of two groups can be added with add_epi16 first, so two groups need one madd and one add.
- **Why:** This is the hot loop of the net for every x86 CPU without VNNI, and the macOS x86 file is built like this. u is at most 127, so a 16-bit lane cannot overflow when the four weights that meet there have absolute values that sum to 258 or less. The built-in net b2n reaches at most 150. A net that does not pass keeps the old loop, so the output is the same for every net.
- **Change:** S-03-1.patch. A flag `two` in Stack, set in take_stack; layer1 takes it and has a second loop for it.
- **Evidence:** MEASURED, Intel Xeon Gold 6330 (AVX-512), Linux, clang 21, tools/speed.py (-mavx2 -mbmi -mbmi2 -mpopcnt): bench positions +3.86 % (+3.53 to +3.98), game positions +3.09 % (+2.65 to +3.25). bench 58667, perftbench 14272527. symtest 300 games with b2n on the AVX2 build: 0 failures. tests/test_nnue.py passes; its H 64 net (small weights) takes the new loop and the other two take the old one. With the flag forced on for every net the test fails, so it guards the condition. Mac: not measured. AMD and Haswell: not measured.
- **Checked again:** The bound is exact: 127 * 258 = 32,766 fits in 16 bits and 127 * 259 does not. Nets whose four weights sum to exactly 258 and 259 score like the plain build under Rosetta, as do 13 others with H 32 to 1024. With the limit planted at 259 the net at 259 fails, but tests/test_nnue.py still passes.
- **Status:** CONFIRMED. +2.8 to +3.1 % on game positions, MEASURED with an AVX2 build on a Xeon Gold 6330; nothing with AVX-512 or AVX-VNNI
- **Risk:** A wrong bound would change scores only for some nets and positions. tests/test_nnue.py catches a missing check, but not a limit that is one too high.
- **Test:** `make test-avx2` on the Mac (Rosetta, results only). Add two nets to tests/test_nnue.py: every output with the weights 64, 65, 65, 64 repeated (sum 258) and with 65, 65, 64, 64, 65, 64, 65, 64 repeated (sum 259), a first-layer bias of 700 so that the inputs are at 127, and b1 near minus 127 times the sum of the weights.
- **Effort:** 15 minutes, patch ready
- **Depends on:** none. S-03-1.patch does not apply on top of S-02-5.patch (S-112), because both change the head of layer1; S-ALL.patch holds the merged form

### S-106: PEXT slider index on x86 with BMI2

- **Where:** src/bitboard.h:48-58, rook_att and bishop_att; src/bitboard.c:127, fill_table (the index in line 132)
- **What:** With BMI2 the table index can be _pext_u64(occ, mask) in place of the magic multiply and shift. Other targets keep the magics.
- **Why:** Slider lookups run in move generation, pos_attackers, checkers and threats. PEXT is one instruction on Intel. On AMD Zen 1 and Zen 2 it is very slow, so the patch excludes them.
- **Change:** Take one of the patches. S-04-9.patch changes only the index: `#if defined(__BMI2__) && !defined(__znver1__) && !defined(__znver2__)` in the two lookups and in fill_table, with immintrin.h. S-05-4.patch does the same and also packs the tables (S-113). S-03-2.patch has no guard for Zen 1 and Zen 2 and should not be used.
- **Evidence:** MEASURED, Xeon 6330 (AVX-512), Linux, clang 21: tools/speed.py with S-04-9.patch, game positions gives +0.98 % (+0.82 to +1.22). Mac: not measured; arm64 code is the same source path as before.
- **Checked again:** Under Rosetta the three patches give bench 58667 and perftbench 14272527. With S-04-9.patch inside S-ALL.patch, tests/test_perft.py, 273 of 273 divide positions and 2,000 fuzz games agree. Every index stays inside its block, and builds for Zen 1 and Zen 2 keep the magics.
- **Status:** CONFIRMED. +1.0 % on game positions with AVX-512, about +0.5 % with AVX2, MEASURED on a Xeon Gold 6330; none on Apple Silicon
- **Risk:** In a PEXT build the collision check of fill_table can never fail, so only the other builds test the magics; perft and tests/test_divide.py check the PEXT tables. A binary built with -mbmi2 but without -march for the machine, such as the x86 part of `make dist`, would be slow on Zen 1 and Zen 2. That file is for Intel Macs, so it matters only if somebody uses the same flags for Linux. Speed on AMD was not measured.
- **Test:** `make test`; no match needed (same moves).
- **Effort:** 5 minutes of code, patch exists; 1 minute measuring.
- **Depends on:** none; S-113 changes the same lines

### S-107: ask for 2 MB pages for the hash table, the score table and the histories on Linux

- **Where:** src/search.c:363, tt_resize; src/search.c:396, search_threads; src/search.c:341, main_thread; src/nnue.c:67, nnue_kept
- **What:** The hash table part is the known S-20 (PLAUSIBLE, never built or measured). New: it is measured now, and the same request covers `nnue_kept` (2 MB) and each thread's `Search` (about 5 MB, mostly histories), which add more than the hash table alone.
- **Why:** Where Linux gives huge pages only on request (`madvise`, as on the box), these tables lie in 4 kB pages and reads at random places miss the TLB. With the request, active dTLB load walks on the bench positions fell from 257M cycles to under 1M. Nothing changes where the setting is `always`, or on macOS.
- **Change:** S-07-5.patch. Under `__linux__`, align each block to 2 MB and call `madvise(..., MADV_HUGEPAGE)` before its first write.
- **Evidence:** MEASURED, Intel Xeon Gold 6330 (AVX-512), Linux, clang 21, THP `madvise`. tools/speed.py with S-07-5.patch: bench 58667, perftbench 14272527, node counts identical, +1.57 % (95 %: +1.34 to +1.83), 12 rounds, depth 13. With `--fens`: +1.16 % (+1.03 to +1.31), 50,000 nodes on 60 game positions. Part of both numbers is a faster clear of the hash table at `ucinewgame`, which the tool counts for every position; in a game it happens once. By one `perf` run this may be about a third of the gain on the game positions (rough). tests/test_nnue.py and tests/test_threads.py (release, debug, race) passed on the box. `AnonHugePages` during a search: 0 kB before, 71,680 kB after with 1 thread, 90,112 kB with 4. A start with `isready` and `quit` took 0.04 s against 0.08 s (5 runs each). Mac build of the patch: bench 58667, perftbench 14272527. Mac speed: not measured, and none is expected.
- **Checked again:** Read the patch: the search is the same, each block is asked for before its first write, and a refused request does no harm. The Mac and AVX2 builds give bench 58667 and perftbench 14272527. The Linux lines passed only a syntax check here, their run is the one on the Xeon.
- **Status:** CONFIRMED. +1.2 % on game positions, +1.6 % on bench positions, MEASURED on a Xeon Gold 6330 with Linux set to `madvise`; part of it is a faster `ucinewgame`; none on macOS
- **Risk:** Where the system setting `defrag` is `madvise` (as on the box), a fragmented machine may pause while it builds huge pages at start or on `setoption Hash`; not seen. A hash of 1 MB now takes 2 MB, and each thread is rounded up from 5.4 to 6 MB. An old Linux loader may not place the static blocks on a 2 MB border; then they get fewer huge pages and nothing breaks (read, not run). Bench does not change; `make test` on Linux covers the build.
- **Test:** on Linux, `grep AnonHugePages /proc/PID/smaps_rollup` during a search, then `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64`. Not measured: Hash 256, several threads, many engines at once.
- **Effort:** code done; measuring done; no training
- **Depends on:** replaces S-20

### S-108: SEE looks up the same two slider attacks twice

- **Where:** src/search.c:554, see_ge
- **What:** The attacker set is `pos_attackers(..., WHITE, occ) | pos_attackers(..., BLACK, occ)`. Each call does a bishop and a rook lookup on the same square with the same occupancy.
- **Why:** Every `see_ge` call that passes the two early returns does two slider lookups for nothing.
- **Change:** S-08-2.patch: build `att` from the knight, king and two pawn masks plus one `bishop_att(to, occ) & diag` and one `rook_att(to, occ) & line`. `diag` and `line` are already there.
- **Evidence:** MEASURED: bench 58667, perftbench 14272527. tools/speed.py with S-08-2.patch: +0.35 % (+0.10 to +0.67) bench positions, `--fens` +0.43 % (+0.19 to +0.62). Intel Xeon Gold 6330 (AVX-512), Linux, clang 21. Mac: not measured.
- **Checked again:** The new attacker set was compared with the old one in every `see_ge` call of 60 game positions at 60,000 nodes, with 8 sets of options: never different. bench and perftbench are unchanged. Both intervals are above 0, but their lower ends (+0.10 and +0.19) lie inside the noise of the same code against itself (up to +0.25).
- **Status:** PLAUSIBLE. About +0.4 %, MEASURED on a Xeon Gold 6330, not clearly above the noise
- **Risk:** A wrong pawn mask changes the search; the bench signature shows it.
- **Test:** `build/trapdoor bench` = 58667.
- **Effort:** done as a patch
- **Depends on:** none

### S-109: compile the generator once per colour

- **Where:** src/movegen.c:32, gen
- **What:** gen() reads the side at run time, so pawn direction, promotion masks and start rank are selects or branches inside the loops. An always-inline gen_side(..., us) called with a constant us gives each colour its own code.
- **Why:** gen_noisy, gen_quiet and has_legal take about 14 % of the cycles together with gen_search.
- **Change:** S-04-2.patch: rename gen to gen_side with a `const int us` parameter; gen() calls gen_side with WHITE or BLACK by p->side.
- **Evidence:** MEASURED, Xeon 6330 (AVX-512), Linux, clang 21: tools/speed.py with S-04-2.patch +0.80 % (+0.61 to +1.27), bench positions. Mac: not measured.
- **Checked again:** The patch only turns the side into a constant. bench and perftbench are unchanged on the Mac and AVX2 builds. With S-ALL.patch, perft, 273 of 273 divide positions and 2,000 fuzz games agree, also in the debug and sanitize builds.
- **Status:** CONFIRMED. +0.8 % on bench positions, MEASURED once on a Xeon Gold 6330 with AVX-512; game positions and Mac not measured
- **Risk:** More code (the generator twice per caller). The gain can differ on another compiler or CPU. Perft, divide and fuzz cover the output.
- **Test:** `make test`
- **Effort:** patch exists; Mac measurement 2 minutes.
- **Depends on:** none

### S-110: has_legal: ray table, and the full generator out of line

- **Where:** src/movegen.c:238, has_legal; src/movegen.c:58-59, gen; src/movegen.c:138-140, e.p. test; src/bitboard.c:144, bb_init
- **What:** has_legal looks up two magics for an empty board, and its rare slow path (the whole generator, inlined, with a 1 KB list) shares a frame with the fast path. gen uses the same empty-board lookups for the pin snipers. The e.p. test copies a whole Pos only to remove one pawn bit.
- **Why:** This costs time on a path that returns early in most calls.
- **Change:** S-04-3.patch: tables ROOK_RAYS[64] and BISHOP_RAYS[64] filled in bb_init and used in gen and has_legal; a noinline has_legal_list() for the slow path; e.p. as `!(pos_attackers(p, ksq, them, occ) & ~(1ULL << capsq))`.
- **Evidence:** MEASURED, Xeon 6330 (AVX-512), Linux, clang 21: tools/speed.py with S-04-3.patch +0.56 % (+0.51 to +0.85), bench positions. The three parts were not measured one by one. Mac: not measured.
- **Checked again:** Read all three parts: the ray tables are filled after the lookups they come from, and only the captured pawn can stand on the e.p. target square. bench and perftbench are unchanged on the Mac and AVX2 builds. With S-ALL.patch, perft, 273 of 273 divide positions and 2,000 fuzz games agree.
- **Status:** CONFIRMED. +0.6 % on bench positions, MEASURED once on a Xeon Gold 6330 with AVX-512; game positions and Mac not measured
- **Risk:** Low. Perft and divide cover pins, e.p. and stalemate.
- **Test:** `make test`
- **Effort:** patch exists.
- **Depends on:** none; S-113 changes neighbouring lines in bb_init, so the second of the two patches needs one hunk by hand

### S-111: write piece moves four at a time

- **Where:** src/movegen.c:22-27, add_targets
- **What:** The one-move-per-turn loop has an exit that depends on the number of targets. Writing blocks of four and returning n + popcount gives the same list with fewer mispredicted branches.
- **Why:** It costs time in every knight, bishop, rook and queen move loop.
- **Change:** S-04-1.patch. Up to three slots behind the returned end are written. Lists have room: MAX_MOVES 512, BASE_MOVES 256 against at most 218 legal moves, and every caller appends at the end.
- **Evidence:** MEASURED, Xeon 6330 (AVX-512), Linux, clang 21: tools/speed.py with S-04-1.patch +0.51 % (+0.31 to +0.78), bench positions. Sanitize build of S-04-8.patch: same bench and perftbench, fuzz clean. Mac: not measured.
- **Checked again:** Checked every list that a generator fills: 512 entries against at most 446 moves in the search and the tools, and 256 against 218 in `has_legal`, so three slots behind the end always exist. The sanitize builds (Mac and AVX2) report nothing in bench, perftbench, divide and 2,000 fuzz games.
- **Status:** CONFIRMED. +0.5 % on bench positions, MEASURED once on a Xeon Gold 6330 with AVX-512, just above the noise; game positions and Mac not measured
- **Risk:** A future caller with a list that is filled to the last slot would be overrun; the sanitize build catches it only if a test fills such a list.
- **Test:** `make test`
- **Effort:** patch exists.
- **Depends on:** none

### S-112: AVX-512 form of the second and third layer

- **Where:** src/nnue.c:608, layers23
- **What:** An AVX-512 build runs the AVX2 code here: four ymm sums with dpwssd, then packs and permutes. With zmm registers the 32 outputs are two sums, the clamped values go to 16 bits with one instruction each, and the last layer is one madd.
- **Why:** about half the instructions in these two layers, same output.
- **Change:** S-02-5.patch holds S-101 and this; the second part is the block under `#if USE_AVX512` at the top of layers23, with the AVX2 code in the `#else`. No new data: w2_pairs and w3 are already aligned to 64.
- **Evidence:** MEASURED on the machine of S-101, both parts together against v1.1: game positions +4.24 % (+3.86 to +4.65), a second time +4.27 % (+4.12 to +4.34); bench positions +5.58 % (+5.48 to +5.70), identical nodes. S-101 alone gave +3.59 % and +4.66 %, so this part adds about 0.6 % and 0.9 % (difference of separate runs, not measured directly). bench 58667, perftbench 14272527, tests/test_nnue.py passed, also on an address and undefined sanitizer build; on the Mac the NEON build and an AVX2 build under Rosetta still pass. Mac speed: not measured.
- **Checked again:** The code ran on the Mac with emulated AVX-512 instructions, with and without VNNI: bench 58667, tests/test_nnue.py passes, no sanitizer report, and 15 extra nets with H 32 to 1024 score like the plain build. The loader already refuses nets whose sums could leave 32 bits. The gain of this part is the difference of two runs, and their intervals do not overlap.
- **Status:** CONFIRMED. About +0.6 % on game positions and +0.9 % on bench positions on top of S-101, from two separate runs on a Xeon Gold 6330 with AVX-512
- **Risk:** the clamps and the shift must stay as they are; tests/test_nnue.py catches a difference. AVX-512 only.
- **Test:** as in S-101
- **Effort:** none beyond S-101 (patch ready)
- **Depends on:** S-101 (the patch contains it)

### S-113: the packed tables alone

- **Where:** src/bitboard.c:15 and 144-167 `bb_init`; src/bitboard.h:38
- **What:** The part of S-05-4.patch (see S-106) that is not specific to x86: blocks of 2^bits entries in place of a fixed stride of 4096 and 512.
- **Why:** The tables shrink from 2.25 MB to 0.82 MB, so fewer pages and no large holes. This is the only part that changes the Apple silicon and the Zen 1/2 build.
- **Change:** S-05-5.patch (already inside S-05-4.patch).
- **Evidence:** MEASURED, Intel Xeon Gold 6330, Linux, clang 21, with magics: bench positions +0.36 % (+0.18 to +0.72), game positions +0.31 % (+0.12 to +0.38). Bench 58667, perftbench 14272527. Mac: not measured.
- **Checked again:** The block sizes add up to exactly 102,400 and 5,248 entries. bench and perftbench are unchanged on the Mac and AVX2 builds, alone and merged by hand with all other patches, also in the sanitize build. Both lower ends (+0.18 and +0.12) lie inside the noise (up to +0.25).
- **Status:** PLAUSIBLE. About +0.3 %, MEASURED on a Xeon Gold 6330, not clearly above the noise; Mac not measured
- **Risk:** A wrong block size would overlap two squares. The check in `fill_table` and perft catch that.
- **Test:** `python3 tests/test_perft.py build/trapdoor`
- **Measure later:** S-05-5.patch, `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64` (Apple silicon)
- **Effort:** code done; measuring 2 min
- **Depends on:** none. It is part of S-05-4.patch (S-106) and is not in S-ALL.patch. On top of S-110 one hunk in bb_init has to be merged by hand

### S-114: neighbouring accumulator slots collide in the low 12 address bits

- **Where:** src/nnue.h:95-101, struct NNSlot; used in src/nnue.c:435-473 `sums`
- **What:** `sizeof(NNSlot)` is 4,224 bytes, so a slot and the one a ply up are 128 bytes apart modulo 4,096. An update writes `me->v` while it reads `near->v`, and Intel holds back a load that looks like an earlier store in the low 12 bits.
- **Why:** 896 bytes of padding make the distance 1,024 modulo 4,096. `ld_blocks_partial.address_alias` falls from 91.4 to 82.6 million and user cycles fall by 0.7 %. The control with 3,968 bytes (distance 0) was 0.4 % slower than now. The gain is barely above the noise, and only the AVX-512 build shows it.
- **Change:** in `NNSlot`, after `view[2]`, add `char apart[896];` with a comment. Patch: S-01-1.patch. NNState grows by 229 kB per thread.
- **Evidence:** MEASURED, tools/speed.py, Intel Xeon Gold 6330 (AVX-512), Linux, clang 21; Mac: not measured. `--fens`: +0.28 % (+0.07 to +0.33) and, repeated, +0.27 % (+0.02 to +0.46). Bench positions: +0.18 % (-0.03 to +0.38). `--isa avx2 --fens`: -0.06 % (-0.41 to +0.21). bench 58667, perftbench 14272527, tests/test_nnue.py passed on the release build. perf stat: three runs each, `-e cycles:u,ld_blocks_partial.address_alias:u`.
- **Checked again:** The sizes are right: a slot grows from 4,224 to 5,120 bytes and the state of a thread by 229 kB. bench and perftbench are unchanged. The gain is not proven: the lower ends on game positions are +0.02 and +0.07, inside the noise (up to +0.25), and the AVX2 build shows none (-0.06 %).
- **Status:** PLAUSIBLE. At most about +0.3 % with AVX-512, not above the noise; none with AVX2
- **Risk:** almost none for the output. A later change of NNSlot or NN_MAX_H moves the distance again. More memory per thread.
- **Test:** `python3 tests/test_nnue.py build/trapdoor`, bench, then `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000` on the Mac before taking it.
- **Effort:** code 2 min, measuring 2 min
- **Depends on:** none

### S-115: SEE is asked for moves whose answer is already known

- **Where:** src/search.c:1426, search (SEE pruning in the move loop)
- **What:** For a quiet move with `from` and `to` outside the threat map, `see_ge` with a threshold of 0 or less is always true (a slider behind `from` would attack `from`). For a capture that just passed `see_ge(p, m, 0)` in the BadCaptLast loop, the lower threshold `-SEECapt * depth` is also true.
- **Why:** 718,185 of 1,304,224 quiet moves at SEE pruning are on unattacked squares, and 53,991 captures were just tested. Together that is 35 % of 2,187,816 `see_ge` calls. Most of them return early, so the time saved is much smaller than that share.
- **Change:** S-08-1.patch: a flag `good_capt` per loop turn, and skip `see_ge` for it, or for a quiet move when `opt_threat_hist && have_thr` and neither square bit is set in `thr`.
- **Evidence:** MEASURED: bench 58667, perftbench 14272527. tools/speed.py with S-08-1.patch: +0.26 % (+0.16 to +0.43) bench positions, `--fens` +0.04 % (-0.13 to +0.28). Intel Xeon Gold 6330 (AVX-512), Linux, clang 21. Mac: not measured.
- **Checked again:** A build that still asks `see_ge` for every skipped move found no wrong skip in 60 game positions at 60,000 nodes with 8 sets of options (about 0.7 to 1.0 million skipped quiet moves and up to 70,000 captures per set). The search is the same, but the gain on game positions is +0.04 % (-0.13 to +0.28), so none is shown there.
- **Status:** PLAUSIBLE. None seen on game positions; +0.26 % (+0.16 to +0.43) on bench positions, inside the noise, Xeon Gold 6330
- **Risk:** A later change to `see_ge` (for example pins, or a promotion in place during the exchange) can break both shortcuts. The bench signature catches most of that.
- **Test:** `build/trapdoor bench` = 58667.
- **Effort:** done as a patch
- **Depends on:** none. S-08-4.patch holds this and S-108, and also skips the map of threats when no quiet move is left to score

### S-116: the trainer builds the first-layer table twice per step (CPU training: +13 %)

- **Where:** tools/train.py:286-290 `Net.table`, 303-307 `Net.half`, 309-331 `forward` and `forward_cpu`
- **What:** `half()` calls `self.steps(self.table(), QA)` and is called twice per step. With `--factor`, `table()` picks `self.shared[self.shared_row]`, and the gradient of that index runs on one core (the problem the docstring of `build_model` names for the other index picks).
- **Why:** `tools/box_plan.py` always trains with `--factor`. PyTorch profiler, 5 steps on the CPU: `_index_put_impl_` 60 ms before, gone after; total CPU time 804 to 689 ms.
- **Change:** S-10-1.patch. `table()` builds the shared rows with `expand` and `cat` (the first `PRE_BUCKETS` buckets take rows 0-767, the others 768-1535), the buffer `shared_row` goes away, and each forward computes the stepped table once and passes it to both `half()` calls.
- **Evidence:** MEASURED on Intel Xeon Gold 6330 (AVX-512), Linux, torch 2.16.0 CPU, 4 threads; Mac: not measured. Made-up batches of 16,384, H 256, `--factor`, full step (forward, backward, AdamW, clip), 10 alternating rounds of 6 steps: `old 162.3 ms, new 144.7 ms, speed +13.3 % (+7.3 to +18.6)`, 95 % bootstrap over rounds. An earlier run of the same change without the buffer removal: +11.3 %, rounds +4.2 to +17.0. Forward output differs by 0.0. Gradients are bit equal except `shared`, 1.5e-07 relative (order of float sums), so a trained net is close to the old one but not bit equal. The engine is not touched.
- **Checked again:** Read the patch: both halves use the same table, and nothing else uses the removed buffer. The new way to build the shared rows gives the same order as the old index (checked with numpy), and the file compiles. PyTorch is not installed here, so the time and the gradients were not measured a second time.
- **Status:** CONFIRMED. +13 % (+7.3 to +18.6) steps per second for training on a CPU with `--factor`, MEASURED on a Xeon Gold 6330 with made-up batches; the last two rounds of nets were trained on such a machine without a GPU; not measured on a GPU or a Mac
- **Risk:** A wrong bucket order in the shared rows. No test in the suite runs torch. Compare old and new `forward` on one batch (difference 0). The end of `train.py run` checks the net against the engine. The gain on a GPU or a Mac is unknown: run the probe there before and after.
- **Test:** `python3 tools/train.py run PACK --name t --factor --limit 2000000 --probe 60` before and after (writes nothing; add `--device cpu` for the CPU path).
- **Effort:** 5 min of code (patch ready), 3 min of measuring, no training
- **Depends on:** none (changes the lines that S-22 of the first audit names)

## I: Ideas for strength

### I-101: the balanced opening file is not balanced for the present net

- **Where:** openings/trapdoor_2-6_seed3_bal200.epd; tools/gen_openings.py:76, main (`--engine`, `--net`, `--max-cp`)
- **What:** The file was filtered at 200 cp with 20,000 nodes and the net of 22.12.2026 (commit b59e476). The built-in net is now b2n, and by b2n many of its openings are far beyond the limit. New reason to revisit I-03: the net changed.
- **Why:** Of the first 10,000 openings (the ones matches play) b2n puts 6,000 above 100 cp, about 4,000 above 150 and 2,160 above 200. These are decided far more often and carry less signal. By b2n score of the opening, over all recorded pairs, the share won by the same colour in both games is 11 % up to 100 cp, 25 % from 100 to 150, 40 % from 150 to 200 and 61 % above 200. The information per pair (effect squared over variance) is 6.8e-4 over all pairs. Up to 150 cp two counts gave 9.2e-4 and 10.4e-4, so about a quarter to a third fewer pairs for the same decision (ESTIMATE from that ratio). The two counts disagree on the group from 100 to 150 cp (9.0e-4 and 12.9e-4), so 150 is a reasonable limit and not a tuned one.
- **Change:** 1. Write a new file: `python3 tools/gen_openings.py openings/trapdoor_2-6_seed4_b2n150.epd --count 20000 --seed 4 --engine build/trapdoor --net nets/b2n_f7bba62ca0b1.nnue --max-cp 150`. `--net` is needed: without it the tool judges with the hand-written eval, although the engine has a built-in net. 2. Point the next campaign at it with a new instrument dict in tools/campaign.py. That dict must also name the net b2n, because `INSTRUMENT_M8`, from which M9 and M10 inherit, still names `v12k200`. Change `OPENINGS` in tools/box_plan.py and the SPSA command too. 3. After a new built-in net, write a new file again; say so in the header of gen_openings.py.
- **Evidence:** MEASURED, Apple M5 Pro. `go nodes 20000` with the built-in b2n and LMRDeep on the first 10,000 lines, then joined with the pairs of the 13 local runs on this file (M9 campaign, the M9 bundle, v12cal, v12fac). The pairs were played by older engines and nets, so the judge is independent of the games. Each run's effect is taken with the sign of its total score. Bootstrap over openings, 1,000 draws, information ratio against all pairs: up to 100 cp 1.34 (95 %: 0.63 to 2.26), up to 150 cp 1.37 (0.87 to 1.99), up to 200 cp 1.25 (0.98 to 1.58). The share of decided pairs is solid; the size of the gain is not.
- **Checked again:** Searched the first 10,000 openings again with b2n and 20,000 nodes: 5,999 above 100 cp, 4,024 above 150, 2,162 above 200. Joined with the 13 stored runs: 11.2, 25.0, 40.2 and 61.5 % of the pairs won by the same colour, and information per pair 1.04e-3 up to 150 cp against 6.79e-4 for all. The split between the two middle groups came out different (12.9e-4 and 2.5e-4), so the best limit is not settled.
- **Status:** CONFIRMED. More signal per pair, about a quarter fewer pairs (ESTIMATE, wide error); no Elo of its own
- **Risk:** A new file is a new instrument: no pooling with old rows, running campaigns finish on the old file, and Elo figures on it are larger for the same change. tests/test_campaign.py covers the file hash in the state.
- **Test:** After writing the file, count with b2n that no line is above 150 cp. In the next campaign the share of same-colour pairs should be near 16 %, not 30 %.
- **Effort:** code 10 min; writing the file about 2 min on 9 workers (ESTIMATE: 10,000 positions took under 1 min on 2 workers, about 60,000 lines must be judged); no match of its own
- **Depends on:** none

### I-102: in check, quiescence searches every quiet evasion

- **Where:** src/search.c:1081-1091, qsearch
- **What:** in check, `all` turns off every kind of pruning, so each quiet evasion is searched, also after another move has already shown that the side is not mated. A common rule is to skip the other quiet evasions from then on.
- **Why:** the tree gets a little smaller. The size depends on the sample: the sum of nodes fell by 24, 14 and 2 % in three samples and rose by 2 % in a fourth. The mean per position is 3 to 4 % less. Whether the lost accuracy costs more than the saved nodes give is open.
- **Change:** option `QsEvPrune`, off by default. In the move loop: `if (opt_qs_evprune && p->checkers && !guarded(p) && best > -MATE_BOUND && !is_capture(p, m) && !MOVE_PROMO(m) && !IN_PLACE(m)) continue;`. It does not act at countdown 1 and not for a `king_hit` threat without check. Add it to the list of switched-off options in `search_exact`. Prototype: I-06-1.patch (also holds I-104).
- **Evidence:** MEASURED with the patch, default net. Bench 58667 with the options off. 60 positions (30 openings, 30 at countdown 0 and 9), `go depth 11`: 7,754,822 nodes without, 5,917,116 with (-24 %). Fewer nodes to a depth is not proof of strength. Tactics at 20,000 nodes: 212 of 212 with, 211 without. test_mate passes. `symtest 1000 1`: 0 failures. The exact test differs in 18 of 558 without the `search_exact` line and in 0 with it.
- **Checked again:** Ran all three patches: bench 58667 with the option off, 49100 with it on (it is called `QsEvade` in I-01-1.patch). The version without the `king_hit` case is node for node the same in two patches. Without the entry in `search_exact` the exact test fails, as claimed; mate tests and symtest pass. Node sum 0.864 on the 60 speed positions but 1.016 on 100 other positions (geometric mean 0.956 and 0.972), so most of the claimed -24 % comes from a few positions.
- **Status:** CONFIRMED. 3 to 4 % fewer nodes per position (geometric mean, MEASURED), Elo unknown
- **Risk:** a quiet evasion that wins (a discovered attack, a block that traps) is missed at the leaves, also a rescue from the rim at countdown 2. test_mate, test_tactics, test_exact.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt QsEvPrune=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build. One option is enough; the three prototypes differ only in whether a `king_hit` threat without check counts as a check.
- **Effort:** 10 min code, about 42 min match.
- **Depends on:** none

### I-103: a lost king (-15000) counts as "not mated", so pruning drops the king's escape

- **Where:** src/search.c:1371 (`CUT_QUIETS`), 1418 and 1437, `search`
- **What:** Move pruning starts once `best > -MATE_BOUND`. A move that lets the own king fall can score -15000 (`KING_LOST_SCORE`, the static eval of a doomed king). That is no mate score, so futility, LMP, SEE and history pruning switch on and can remove the quiet move that takes the king off the rim. `PruneGuardCD=1` does not cover countdown 2, which is White's last chance to move the king.
- **Why:** Such a node returns "king lost" for a position that is not lost, and stores it in the hash table as an upper bound. Example of an inner node: `r1b1k2r/ppp2p2/2nPp1pp/8/4P3/4B3/PPP1B1PP/R2QK1NR w KQkq - 0 12`, depth 1: the node returned -15000 although e1d2 scores above +500. Over 600 positions at 20,000 nodes, 1,087 pruned nodes returned a lost king with the own king on the rim; in 582 of them an escape that was never searched scores above -14000. Almost all are at countdown 2 (582 of 1,084). The root and PV nodes are not pruned, so the root itself sees the escape.
- **Change:** I-05-1.patch: in the three places replace `best > -MATE_BOUND` by `best > -NN_MAX_SCORE` (14,000, below the fixed king score; the net stays inside it). It does not change nodes after the drop, apart from mate scores, which the old test already excluded. A narrower variant, not built: keep the pruning and only exempt king moves from the rim while `best <= -NN_MAX_SCORE`.
- **Evidence:** MEASURED. Probe (counter at the end of `search`, each unsearched escape checked with a null window at -14000): `PROBE lost=1087 missed=589 false=582 cd2=582/1084 cd3=0/3`, the same in two runs; bench of the probe build stays 58,667. Prototype: bench 61,692 (was 58,667, +5 %), perftbench 14,272,527. test_mate passes. Tactics at 20,000 nodes: hand eval 211/212 (the known late one), built-in net 210/212 (unchanged engine: 209/212). Screen at 30,000 nodes per position: 7 of 600 moves differ; judged at 700,000 nodes the win rate x 1000 over all 600 changes by -0.51 +/- 0.40 (judge: prototype) and -0.48 +/- 0.41 (judge: unchanged engine). So the screen shows no gain. The judge is the engine itself.
- **Checked again:** Called `search` on the named position at depth 1 with a null window: from alpha 800 up the engine returns -15000 and stores it as an upper bound, the patched build returns 627. Patch: bench 61,692, perftbench 14,272,527, mate and exact tests pass, tactics with the net 210/212 against 209. A counter over 160 positions at depth 10 found 1,666 such nodes with the king on the rim and 933 with an unsearched escape, 893 of them at countdown 2.
- **Status:** CONFIRMED. Corrects a wrong bound in the hash table; Elo unknown, and the finding's own screen shows no gain
- **Risk:** more nodes where the king is truly lost. The bench signature changes (tests/bench_signature.txt, and check the search signature files). The changed condition also acts on any score below -14,000 from the hand eval, which only the king score reaches in practice (ESTIMATE).
- **Test:** add the position above to a search test once there is a way to reach an inner node; today `make test` cannot see it. Match, old against new binary: `python3 tools/match.py OLD NEW --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --clock 2+0.02 --nodes-time 1000 --workers 17 --sprt 0 4`. About 42 min on the Apple M5 Pro (ESTIMATE, from I-17 of docs/hunt.md), less if the test stops early. PruneGuardCD=2 lost a match (M10) but it turns off all pruning at countdown 2; this change is targeted.
- **Effort:** code 10 min, measuring up to 42 min, no training
- **Depends on:** none

### I-104: stand pat ignores the score in the hash table

- **Where:** src/search.c:1052-1072, qsearch
- **What:** quiescence reads the TT entry for a cut and for its move only. When the entry has a bound on the other side of the static eval (a lower bound above it, an upper bound below it), that score is a better stand pat. `TTEval` does this for pruning in `search` (NULL -2.55), not in quiescence.
- **Why:** the static eval can be far off near the drop, and the entry can come from a deeper search of the same position and countdown. Stockfish uses the hash score in quiescence in the same way.
- **Change:** option `QsTTStand`, off by default: keep the score and bound read from the entry; after `QsCorr`, if neither score is near +-KING_LOST_SCORE and `bound & (ts > stand ? BOUND_LOWER : BOUND_UPPER)`, set `best = stand = ts`. Prototype: I-06-1.patch.
- **Evidence:** MEASURED with the patch. 60 positions, half of them near the drop, `go depth 11`: 5,749,222 nodes against 7,754,822 (-26 %). Second look, MEASURED on the 60 speed positions at depth 11 and on 100 other positions from stored games at depth 10: node sum 0.964 and 0.894, geometric mean 0.984 and 0.925. For comparison, `AspWindow` 24 and 26, which should do nothing, gave 1.01 to 1.06 on the same sets. Tactics with the net 210 of 212 (209 without). test_mate, the exact test and symtest pass with the option on. Effect on move quality not measured.
- **Checked again:** Built the patch: bench 58667 off; with the option the exact, mate and symmetry tests pass, tactics with the net 210/212 against 209. Node sum 0.964 on the 60 speed positions and 0.894 on 100 other positions, so the claimed -26 % is one sample. `TTEval`, the same idea in the main search, was NULL (-2.55).
- **Status:** CONFIRMED. 4 to 11 % fewer nodes to a depth in two samples (MEASURED), Elo unknown
- **Risk:** a bound from a search with another history of repetitions spreads further; mate and king-lost scores are guarded only as above. test_mate, test_exact.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt QsTTStand=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build.
- **Effort:** 15 min code, about 42 min match.
- **Depends on:** none

### I-106: delta pruning uses hand-eval piece values, and the net values a piece far higher

- **Where:** src/search.c:1087, qsearch (`stand + PIECE_VALUE[victim] + DELTA_MARGIN <= alpha`)
- **What:** delta assumes that a capture gains at most PIECE_VALUE (100 to 900) plus 160. With b2n a knight or bishop on b2-g7 is usually worth 600 to 900 cp, so quiescence skips captures that would raise alpha. A piece on the rim before the drop is worth less than the limit, so there delta is already wide enough.
- **Why:** a piece of the side not to move was removed from positions with a static eval within 300 cp, and the eval gain was compared with the limit PIECE_VALUE + 160. b2n, before the drop, piece on an inner square: knight median gain 627 (limit 460), 92 % above it; bishop 659 (480), 87 %; rook 757 (640), 67 % of only 15; queen 1098 (1060), 64 %. Piece on the rim before the drop: 196, 217, 26 and 947, with 0, 2, 0 and 19 % above. After the drop: 868, 891, 994 and 1375, 93 to 97 % above. With v12k200 the inner pieces gained 462, 472, 575 and 878. Delta was accepted with the hand eval (M4).
- **Change:** spin option DeltaVal (50 to 400, default 100) that scales PIECE_VALUE[victim] in this line (in the patch). Better than the patch: scale it only when the countdown is 0 or the victim stands on b2-g7. Try 150.
- **Evidence:** MEASURED, static eval only, 1,200 positions from stored games. Removing a piece is not a capture, so the numbers show the size of the net's piece values, not the share of wrong prunes. DeltaVal=150 for all victims: bench 57328, node sum x0.965 and x0.978 in two samples, +2.6 % in a third: no clear change. Tactics at 20,000 nodes: 212/212 with the hand-written eval, 209/212 with the net, the same as unchanged.
- **Checked again:** Repeated the piece test on 1,200 positions from stored games. On inner squares before the drop the median gains are 627, 659, 757 and 1098 for knight, bishop, rook and queen, as claimed. Pieces on the rim before the drop are worth far less to the net (196, 217, 26, 947), and there 0 to 19 % exceed the limit. DeltaVal=150: bench 57328, node sum 0.965 and 0.978 in two samples.
- **Status:** CONFIRMED. Elo unknown
- **Risk:** bigger quiescence trees. Off means unchanged bench.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt DeltaVal=150 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --pairs 10000`
- **Effort:** built; up to 42 min measuring
- **Depends on:** none

### I-107: futility for late quiet moves on the reduced depth is not there

- **Where:** src/search.c:1366 (`futile`) and the move loop
- **What:** futility and LMP look at the full depth only. A late quiet move that LMR will search at depth 4 or less can be skipped when eval plus the margin of that depth does not reach alpha.
- **Why:** this is standard in strong engines. It is not in the M4, M8 or M10 lists.
- **Change:** option FutLMR (in the patch): after make, for a quiet move without check with searched >= 3 and depth >= 2, take ld = depth - 1 - LMR[depth][searched] and skip if ld <= 4 and peval + FUT_MARGIN + FUT_STEP * max(ld - 1, 0) <= alpha. The list in `search_exact` needs no new entry: the option acts only with Futility and LMR, which are switched off there.
- **Evidence:** MEASURED: bench 55856 (-4.8 %), 150 positions at depth 10: 4,938,439 nodes (-7.8 %), another best move in 43, tactics 211/212, the same miss as the unchanged build.
- **Checked again:** Built the patch: bench 55856 with the option on, 58667 off. Node sum 0.948 and 0.902 in two samples, clearly outside the noise of two control settings (1.01 to 1.06). Exact, mate and symmetry tests pass with it on; tactics with the net 209/212, as unchanged.
- **Status:** CONFIRMED. 5 to 10 % fewer nodes to a depth (MEASURED), Elo unknown
- **Risk:** prunes a quiet rescue from the rim before the drop (only countdown 1 is guarded). tests/test_tactics.py.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt FutLMR=true --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --pairs 10000`
- **Effort:** built; up to 42 min measuring
- **Depends on:** none

### I-108: negative extension at cut nodes

- **Where:** src/search.c:1338, search
- **What:** When the TT move is not singular, there is no multicut and the TT score is below beta, a cut node still searches the TT move at full depth. `SingNeg` only covers the case TT score >= beta.
- **Why:** Common case: 56,032 of 473,877 singular tests (12 %). Other engines reduce the TT move here. The expected effect is a smaller tree with little loss. `SingNeg` was NULL (+0.19 +/- 2.39), but it acts on another branch (30,001 tests).
- **Change:** Option `SingCutNeg`: after the `SingNeg` branch add `else if (opt_sing_cut && cut) se_ext = -1;`. With `SingNeg` off this also covers cut nodes whose TT score is at or above beta. Add `&& tt_score < beta` if the two cases should be tested apart. If it passes, try -2.
- **Evidence:** MEASURED, instrumented counts above. Nodes to depth 10 over 170 positions: base 6,005,295, on 5,807,317 (-3.3 %).
- **Checked again:** Counted again in own code: 22,496 of 204,626 singular tests are in this case (11 %) at depth 12, 4,693 of 50,406 at depth 10. Node sum 0.885 and 0.955, geometric mean 0.988 and 0.969. Tactics unchanged, exact, mate and symmetry tests pass. The patch also reduces at a cut node when the hash score is at or above beta, because `SingNeg` is off.
- **Status:** CONFIRMED. 1 to 3 % fewer nodes per position (geometric mean, MEASURED), Elo unknown; the related SingNeg was NULL twice
- **Risk:** A good TT move is seen a ply later. tests/test_tactics.py and test_symmetry.py pass.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt SingCutNeg=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build.
- **Effort:** code done; up to 42 minutes of match
- **Depends on:** none

### I-109: pull a fail-high score towards beta

- **Where:** src/search.c:1586 search, 1114 qsearch
- **What:** The search is plain fail-soft. Stockfish returns a weighted mean of score and beta on a fail high: in the main search with weight depth against 1, and a similar one in quiescence (https://github.com/official-stockfish/Stockfish/blob/master/src/search.cpp).
- **Why:** Shallow fail highs overstate the score, and the TT keeps them. Ethereal stays fail-soft, so this is not universal.
- **Change:** `I-10-1.patch` adds the option `FailBlend`, off by default. The bench stays at 58667 and perftbench at 14272527 with it off (MEASURED). Before `tt_store` in `search`: if `ply && best >= beta` and neither score is a king-lost or mate score, `best = (best * depth + beta) / (depth + 1)`. In `qsearch` before the store: `best = (best + beta) / 2` under the same guard. The patch tests only `best` there; add the test of `beta`, or a mate score in beta gives a meaningless mean.
- **Evidence:** Own script: the 60 positions of tests/fixtures/speed_fens.txt, `ucinewgame`, `go depth 11`, default net, option against none (base 4,752,935 nodes). MEASURED: node sum x0.878, geometric mean per position x0.928, other best move in 20 of 60. `symtest 100 1` with the option: 0 failures. `tests/test_tactics.py` with `EvalFile=<builtin>` at 20,000 nodes: 210 of 212 (default: 209).
- **Checked again:** Built the patch: node sum 0.878 on the 60 speed positions (as claimed) and 0.895 on 100 other positions, geometric mean 0.928 and 0.902. That is the largest steady saving of this group. The exact test passes with the option on, so the entry in `search_exact` is not needed. In `qsearch` the patch checks only the score, not beta.
- **Status:** CONFIRMED. 7 to 10 % fewer nodes per position (MEASURED), Elo unknown
- **Risk:** Changes what SingDouble, LMRDeep and the aspiration window see; their numbers were set without it. test_exact, test_mate and symtest pass with the option on, because the blended score stays a valid lower bound.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --a-opt FailBlend=true`, pass ACCEPT H1.
- **Effort:** 15 min code; up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md)
- **Depends on:** none; if two pass, bundle them in one real-clock match

### I-110: correct the depth after a reduction, using both static evals

- **Where:** src/search.c:1259-1260, search
- **What:** A child does not know it was reduced. Stockfish gives a ply back after a large reduction when the opponent's position did not get worse, and takes one when both evals say the reduced line is quiet for the side that moved (https://github.com/official-stockfish/Stockfish/blob/master/src/search.cpp, described there as a use of the prior reduction).
- **Why:** It moves effort from reduced lines that the eval already rejects to those it doubts. LMRDeep acts after the reduced search; this acts inside it.
- **Change:** `I-10-1.patch` adds the option `Hindsight`, off by default. All five prototypes in it keep `bench` at 58667 and `perftbench` at 14272527 with the options off (MEASURED). Per ply keep the LMR reduction `red[ply+1] = R` around the reduced search only. After IIR, with both evals known and `sum = static_eval + seval[ply-1]`: `red >= 3 && sum <= 0` gives depth+1, `red >= 2 && depth >= 2 && sum > 150` gives depth-1.
- **Evidence:** Own script: the 60 positions of tests/fixtures/speed_fens.txt, `ucinewgame`, `go depth 11`, default net, option against none (base 4,752,935 nodes). MEASURED: node sum x0.888, geometric mean per position x0.952, other best move in 17 of 60. `symtest 100 1` with the option: 0 failures. `tests/test_tactics.py` with `EvalFile=<builtin>` at 20,000 nodes: 209 of 212 (default: 209).
- **Checked again:** Built the patch: node sum 0.888 on the 60 speed positions (as claimed) and 0.939 on 100 others, geometric mean 0.952 and 0.974. Exact, mate and symmetry tests pass, tactics with the net 209/212 as unchanged. The conditions match the described Stockfish rule.
- **Status:** CONFIRMED. 3 to 5 % fewer nodes per position (geometric mean, MEASURED), Elo unknown
- **Risk:** Search can grow along forced lines; the prototype allows the extension only while `ply < 2 * root_depth`. The margin 150 cp is a first guess and not tuned.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --a-opt Hindsight=true`, pass ACCEPT H1.
- **Effort:** 20 min code; up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md)
- **Depends on:** none; if two pass, bundle them in one real-clock match

### I-111: quiet history keyed by the pawn structure

- **Where:** src/search.c:820-885, score_moves and score_quiets
- **What:** A table [pawn structure][piece][to] added to the quiet ordering score. Stockfish has it as pawn history (https://github.com/official-stockfish/Stockfish/blob/master/src/search.cpp). Here pawns only key the correction history.
- **Why:** The best piece squares depend on the pawns. After the drop the 6x6 board changes which squares matter. The key has no countdown, so it separates the two phases only when a pawn falls with the rim, which is common but not certain; add `countdown != 0` to the key.
- **Change:** `I-10-1.patch` adds the option `PawnHist`, off by default. All five prototypes in it keep `bench` at 58667 and `perftbench` at 14272527 with the options off (MEASURED). `int16_t pawn_hist[1024][6*64]`, key from both pawn sets seen by the mover, updated with `gravity` at quiet cuts (bonus for the cut move, malus for the earlier quiets), added in both scoring functions, cleared in `search_clear`.
- **Evidence:** 60 positions of tests/fixtures/speed_fens.txt, `go depth 11`, default net: node sum x0.907, geometric mean x0.950, other best move in 18 of 60. 100 other positions from stored games at depth 10: x1.058 and x1.020. So there is no steady saving. For comparison, `AspWindow` 24 and 26, which should do nothing, gave 1.01 to 1.06 on the same sets. symtest: 0 failures. Tactics with the net at 20,000 nodes: 209 of 212 (default: 209). All MEASURED.
- **Checked again:** Built the patch: the table works and the symmetry, exact and mate tests pass, tactics unchanged. The node saving did not repeat: sum 0.907 on the 60 speed positions, 1.058 on 100 others (geometric mean 0.950 and 1.020). The key holds the pawns only, so it changes at the drop only if a pawn falls with the rim.
- **Status:** CONFIRMED. No steady change in nodes, a cost in speed that was not measured, Elo unknown
- **Risk:** Costs a hash of the pawns per scored list, so nodes per second may fall (not measured; cache the row per node). 786 KB more per thread. `search_check` compares both scoring functions and catches a mismatch.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --a-opt PawnHist=true`, pass ACCEPT H1. Then the same with `--clock 5+0.05` and `--workers $(($(sysctl -n hw.ncpu)/2))` without `--nodes-time`, because of the speed cost.
- **Effort:** 30 min code; up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md)
- **Depends on:** none; if two pass, bundle them in one real-clock match

### I-113: the time numbers were set once and never bracketed or tuned; a third of the clock stays unused

- **Where:** src/search.c:72 (TimeDrop, TimeMoves, TimeHard, TimeNext), search_run
- **What:** TimeMoves was tried at 30 and 22 only, and 22 won (+9.34 +/- 6.88, docs/results.md), so the best value may be lower. TimeHard and TimeNext say "not tuned". tools/box_plan.py (line 53) plans to tune TimeMoves, TimeNext and TimeDrop, but the SPSA run of 23.12.2026 had nine search numbers and no time number.
- **Why:** TimeNext depends on how fast the next depth gets more costly, and the search changed much since M7 (M8 to M10, LMRDeep, net b2n). In real-clock games the side to move still has a median of about 35 to 40 % of the base clock when the game ends.
- **Change:** no code. Run SPSA on the four numbers, then one real-clock match of the tuned values against the old ones.
- **Evidence:** MEASURED from stored move times (clock rebuilt as base - used + increment, both sides). runs/timed_m7_time.json (5+0.05, 2,000 games): median clock left at game end 0.40 of base, lowest decile 0.20. runs/m9_bundle_real.json (5+0.05, 4,516 games): 0.35 and 0.16. Share of time in the second file: 37 % before the drop, 11 % in the first 10 plies after it, 52 % later. 57 % of those games go more than 60 plies past the drop. These games were played with older nets and search.
- **Checked again:** Computed the clocks again from the stored move times: median clock left 0.35 of the base (lowest decile 0.16) in 4,516 games and 0.40 (0.20) in 2,000 games, as claimed. docs/results.md has only the values 22 and 30 for TimeMoves, and the SPSA run had no time number. tools/box_plan.py already lists TimeMoves, TimeNext and TimeDrop for a tuning, so the plan is not new, only not done.
- **Status:** CONFIRMED. Elo unknown
- **Risk:** more time early leaves less for the long endgames after the drop, and a high TimeHard can bring a low clock near zero. The match counts "Time forfeit". tests/test_clock.py and test_go.py set these options themselves.
- **Test:** `python3 tools/spsa.py build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --param TimeMoves=22,8,40,2 --param TimeNext=60,20,150,8 --param TimeHard=4,2,8,1 --param TimeDrop=30,0,120,12 --pairs 30000 --state runs/spsa_time.json`, then tools/match.py with the printed options as `--a-opt`, `--clock 5+0.05`, 3,000 pairs. A node clock does not see real time pressure, so only the second match decides.
- **Effort:** no code; SPSA about 2 h and the match about 2 h on the Mac (ESTIMATE from 12.5 min per 3,000 node-clock pairs and 0.8 games/s, docs/results.md), less on a larger box
- **Depends on:** none (I-11 of docs/hunt.md, TimePeak, is a separate idea)

### I-114: the engine seems to lose more per move in the first 12 plies than late, and gets no extra time there

- **Where:** src/search.c:1898-1902, search_run (time plan; `TimeDrop` acts only at countdown 1 to 10)
- **What:** A move from few nodes costs much more win rate at plies 0 to 12 than after the drop. Add an option that gives more time at countdown 12 to 24, and tune it in a match. The same number is the first measured price for the book of I-16.
- **Why:** I-11 measured the loss per countdown on data/v2, which has no search above countdown 18, so the first plies were never looked at. Here: the move of 200,000 nodes against the move of 4,000,000, both judged with 2,000,000 nodes. Plies up to 12: another move in 38 % of 120 positions, loss 21.8 +/- 5.7 (win rate x 1000, one standard error). Plies 26 and later: 23 %, 3.9 +/- 2.4. Only positions with the deep score inside 200 cp: 29.5 +/- 7.8 (83 positions) against 5.7 +/- 5.0 (51). By ply: 0-5 17.0 +/- 11.3, 6-9 16.1 +/- 7.1, 10-12 33.0 +/- 12.0.
- **Change:** Patch I-09-1.patch: option `TimeEarly` (percent, default 0): `if (root->countdown >= 12) soft *= 1 + opt_time_early / 100.0;`. Try 50, then 100. For a book instead, follow I-16 and start at the start position (d2d4 at every node count tried).
- **Evidence:** MEASURED, Apple M5 Pro, built-in b2n, LMRDeep on, Hash 64. Positions: a random point of random games from the local match records (openings plus at most 30 moves), 120 early and 120 late. The patch: bench 58667, perftbench 14272527; `go wtime 20000 btime 20000 winc 200 binc 200` from the start takes 0.68 s with TimeEarly 0 and 1.19 s with 100. Limits: the judge is the same engine; 200,000 nodes is at or below what a 5+0.05 move gets.
- **Checked again:** Smaller repeat on own positions (move of 50,000 nodes against 1,000,000, judged with 500,000, 150 early and 150 late): another move in 45 against 21 %, loss 9.3 +/- 5.4 against 2.9 +/- 1.3. The direction is the same, but the difference is within the error. The patch works: bench 58667, and the first move takes 0.95 s instead of 0.71 s with TimeEarly 100.
- **Status:** PLAUSIBLE. Elo unknown; the related TimeDrop was NULL alone (-1.52 +/- 4.95)
- **Risk:** Time taken early is missing at countdown 1 to 10. With default 0 the search is the same; tests/test_clock.py covers time losses.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4 --a-opt TimeEarly=50` (about 42 min per 10,000 pairs, from the node-clock rate of 12.5 min per 3,000 in docs/hunt.md), then one real-clock match if it passes.
- **Effort:** code done (patch); measuring 45 min per value; no training
- **Depends on:** none; run after I-101 if the instrument is changed anyway

### I-115: reduce killer moves one ply less

- **Where:** src/search.c:1469-1472, search
- **What:** A killer that comes 4th or later (after the TT move and captures) is reduced like any quiet move; only its history can give back a ply.
- **Why:** Late killers raise alpha in 13 % of the cases, against 0.3 to 0.4 % for other late quiets. No earlier test tried this. A third of them are moves from the rim inwards at countdown 1 to 6 (26 to 31 % raise alpha); the other killers do so in 6 %. So this option and I-123 act largely on the same moves.
- **Change:** Option `LMRKiller`: `R--` if the move is `killers[ply][0]` or `[1]`.
- **Evidence:** MEASURED counts, not matched by depth or move number, so part of the gap comes from early move numbers. Nodes: +2.9 % in one sample, +13 % and +5 % in two others (geometric mean +10 and +2 %).
- **Checked again:** Counted again: late killers raise alpha in 13.3 % of 22,047 cases, other late quiets in 0.34 %. A third of those killers are moves off the rim at countdown 1 to 6, which raise alpha in 26 %; the rest in 6 %. Node sum 1.133 and 1.047 in two samples, more than claimed. Exact, mate and symmetry tests pass.
- **Status:** CONFIRMED. 5 to 13 % more nodes to a depth (MEASURED), Elo unknown
- **Risk:** Larger tree. Symmetry and tactics pass.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt LMRKiller=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build. Play this one before I-123.
- **Effort:** code done; up to 42 minutes of match
- **Depends on:** none

### I-116: LMRDeep's deeper depth is dropped in the PV re-search

- **Where:** src/search.c:1507-1514, search
- **What:** When the reduced search beats the best score by far, `LMRDeep` searches again at `nd + 1`. If the score then lies inside the window, the full-window search goes back to `nd`, one ply less than the search that asked for it.
- **Why:** The PV score of a promising move comes from a shallower search than its null-window test. The case is rare: 6.8 % of the PV re-searches in one count, 0.9 to 6.7 % in a second one. Engines that use this scheme usually keep the new depth for the PV search.
- **Change:** Option `LMRDeepPV`: keep `int pvd = nd;`, set `pvd = d` when `d > nd`, and pass `pvd` to the full-window re-search.
- **Evidence:** MEASURED counts as above. Nodes to depth 10: 6,241,875 against 6,005,295 (+3.9 %).
- **Checked again:** Read the lines and counted: 390 of 11,216 PV re-searches follow a deeper search at depth 10, 839 of 91,798 at depth 12, and 1,110 of 16,661 when the tables carry over (0.9 to 6.7 %). Node sum 1.033 and 1.032 with the option. All tests that were run pass.
- **Status:** CONFIRMED. Acts on 1 to 7 % of the PV re-searches, +3 % nodes (MEASURED), Elo unknown
- **Risk:** Bigger tree in PV lines. The same `ply < 2 * root_depth` limit as LMRDeep bounds it.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt LMRDeepPV=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build. A small effect, so rather a part of a bundle than a match of its own.
- **Effort:** code done; up to 42 minutes of match
- **Depends on:** none

### I-117: after the drop every ending without pawns shares one correction entry

- **Where:** src/search.c:439, corr_index
- **What:** The key is pawns and countdown. After the drop without pawns both are constant, so a queen ending, a rook ending and a knight ending write into the same entry.
- **Why:** The entry is side to move relative. What one material balance teaches is applied to every other one, and for the weaker side of the next ending the sign can be wrong.
- **Change:** Patch I-04-1.patch: when the countdown is 0 and there are no pawns, mix the piece counts (seen from the side to move) into the key. 9 lines, same colour symmetry as before.
- **Evidence:** MEASURED, shadow tables: these nodes are about 3 % of the main search nodes with a score. With the material key the distance on exact scores there fell from 120.0 to 111.3 cp (first run) and from 50.1 to 48.5 cp (at cap 128, second run); over all bounds by about 1 to 1.4 %. So the effect is small. Patched build: bench 58,231 (58,667 before, a search change), perftbench 14,272,527, tactics 211/212 as before, symmetry test 0 failures.
- **Checked again:** Read `corr_index`: with countdown 0 and no pawns the key is constant. The patch gives bench 58,231 and perftbench 14,272,527; symmetry, exact and mate tests pass; tactics with the net 209/212 as before; node sums 1.006 and 0.999. The planned bundle with CorrCap=128 falls away, because I-112 is refuted.
- **Status:** CONFIRMED. About 3 % of the nodes are affected, so very small; Elo unknown (`CorrPiece`, which also separates these endings, was NULL)
- **Risk:** Each new entry starts empty, so a short search learns less. tests/test_symmetry.py catches a key that depends on colour.
- **Test:** Too small for a match of its own. Put it in a bundle with other accepted changes, without CorrCap=128 (I-112 is refuted). The patch has no option, so the match needs two binaries: `python3 tools/match.py build/trapdoor-new build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md).
- **Effort:** code done; up to 42 min (ESTIMATE, as above).
- **Depends on:** none

### I-118: option MopUp, a small eval term that drives the lone king to the right corner

- **Where:** src/search.c, new mop_up() used by eval_clock; prototype I-07-1.patch
- **What:** after the drop, no pawns, at most 4 pieces, strong side with a rook, queen or two minors: add 40 per step of the weak king toward the edge (KBNK: toward a corner of the bishop's colour) and 15 per step the kings are closer.
- **Why:** the cheap alternative to I-119 for the worst case, about 40 lines and no memory:

| Ending, 50,000 nodes unless said | Off | MopUp |
|---|---|---|
| KBNK mated of 60 | 39 | 53 |
| KBNK mated of 40, 500,000 nodes | 29 | 31 |
| KBBK mated of 60 (plies) | 57 (28.3) | 56 (22.1) |
| KRKB mated of 60 | 53 | 53 |
| KQKR mated of 60 (plies) | 60 (19.3) | 60 (18.2) |

  So it helps KBNK at short searches. It does little at long ones and nothing for KRKB.
- **Change:** apply I-07-1.patch. Option `MopUp` is off by default.
- **Evidence:** MEASURED: `build/egtb play KBNK 60 50000 2` then the same with `MopUp true`. With the option off bench is 58667 and perftbench 14272527. For comparison `ClockEval true` made it worse: KBNK 19 of 60, KBBK 46 of 60.
- **Checked again:** Built the tool and played KBNK with 60 games and 50,000 nodes: 39 mates without and 53 with `MopUp`, as claimed; bench and perftbench are unchanged with the option off. But such endings are rare: in 20,000 stored match games KBNK came up in 162, and 2 of those ended by the 50-move rule.
- **Status:** CONFIRMED. KBNK 39 to 53 mates of 60 at 50,000 nodes (MEASURED); almost no Elo, because about 1 game in 10,000 is lost this way
- **Risk:** the weights are a first guess, not tuned. symtest should cover the option; bench does not move.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt MopUp=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass: no loss. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). A match cannot show the gain, `build/egtb play` does.
- **Effort:** 30 min code with a test; match up to 42 min
- **Depends on:** none; not needed if I-119 is built

### I-119: exact tables for 3 and 4 pieces, because the engine fails to mate in won pawnless endings (old ID I-15)

- **Where:** new src/egtb.c; probe in src/search.c, search and qsearch after the result test; prototype I-07-2.patch (tools/egtb_proto.c)
- **What:** New reason for I-15: measured, the engine often cannot mate in KBNK and KRKB. In real games these endings are rare: 162 and 58 of 20,000 stored match games reached them, and 2 of each ended by the 50-move rule. So the use is correct play and exact labels, not Elo.
- **Why:** random won positions, White to move, clock 0, Black defends by the table (longest mate):

| Ending | Nodes per move | Mated | Plies to mate, engine / perfect (mated games) |
|---|---|---|---|
| KBNK | 50,000 | 39 of 60 | 51.2 / 28.1 |
| KBNK | 500,000 | 29 of 40 | 45.3 / 26.4 |
| KRKB | 50,000 | 53 of 60 | 40.3 / 29.0 |
| KRKB | 500,000 | 35 of 40 | 42.2 / 30.9 |
| KBBK | 50,000 | 57 of 60 | 28.3 / 15.2 |

  Example: `8/3R4/8/5b2/5k2/1K6/8/8 w - - 0 20` is mate in 77 plies, the engine ran into the 50-move rule. Ten times the nodes does not repair it.
  Sizes, counted: 3 pieces 315,824 legal positions, 4 pieces (29 endings without KPKP) 49.2 million, 12.6 million after symmetry: 12.6 MB at one byte, 3.2 MB at 2 bits. The frozen pawn of I-15 is gone; with promotion in place gen_legal handles it, no special index. White to move wins: KRKB 97.6 %, KRKN 53.5 %, KBNK 98.6 %.
- **Change:** (1) Move build, solve and lookup of the prototype to src/egtb.c (values: plies to mate) and add symmetry. (2) Option `EndTables`, off; a command that writes the files once, or a lazy build per table (0.5 to 13 s each, too slow inside a timed game). (3) Probe when countdown is 0, ep < 0 and at most 4 pieces: return 0, or a win score below MATE_BOUND minus ply and distance. (4) At the root pick the move with the shortest mate (or longest defence). (5) KPKP needs the e.p. square: leave it out at first.
- **Evidence:** MEASURED, prototype, one thread, Apple Silicon. Build: `cc -std=gnu11 -O3 -mcpu=native -flto -DNDEBUG -Isrc -DNET_FILE='"nets/b2n_f7bba62ca0b1.nnue"' tools/egtb_proto.c $(ls src/*.c | grep -v /main.c) src/net.S -o build/egtb -lpthread -lm`, with a folder `tb/`. `build/egtb solve ...` builds all 3 and 4 piece tables in about 70 s of build time without symmetry (226 MB at 2 bytes per index). `build/egtb play KBNK 60 50000 2` gives `mate 39, fifty 21`; `play KRKB 60 50000 2` gives `mate 53, fifty 7`; `play KBNK 40 500000 3` gives `mate 29, fifty 11`. The probe in the search is not built.
- **Checked again:** Built the prototype: KBNK 39 mates and 21 draws by the 50-move rule in 60 games, KRKB 53 and 7, the same plies as claimed. The five 3-piece tables sum to 315,824 positions, and 6,000 positions of four tables agree with the oracle. In 20,000 stored match games KBNK came up in 162 and KRKB in 58, and 2 of each ended by the 50-move rule. The runs with 500,000 nodes were not repeated.
- **Status:** CONFIRMED. Small: about 4 of 20,000 match games are affected directly (MEASURED); useful for exact labels (I-120)
- **Risk:** a wrong table is a wrong move. Test: every value equals the best of its children (I-07-3.patch does this against the oracle). A win found with a high clock can still be a draw. A table win must not feed the correction history.
- **Test:** tools/egtb_verify.py (from I-07-3.patch) in make test on KPK and KQK; then `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed2_20k.epd --a-opt EndTables=true --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4`, pass: no loss
- **Effort:** code about 3 h (ESTIMATE); match up to 42 min (rate from docs/results.md); no training
- **Depends on:** none

### I-120: the net calls drawn bishop-and-pawn endings won

- **Where:** src/eval.c, eval (net output); training labels from src/datagen.c
- **What:** in KBPK draws (wrong bishop for a knight-file pawn, the king holds the corner) the engine still reports a big plus. I-119 with only the KBPK table (built in 3.5 s) would fix it; so would exact labels in training.
- **Why:** 200 random positions that the table calls drawn, 50,000 nodes each: mean +346 cp, 71 % at +200 cp or more. The same test gives 0 % for KNKP and KBKP, 2 % for KQKR, 7 % for KRKN. A side that believes in +3 will trade down into this draw.
  The training data holds the same error (data/v2, older engine and net): of 112,402 records with at most 4 pieces, 40,396 are table draws and 24,199 of those have a score of 200 cp or more; of the table wins 13 % come from games that ended drawn.
- **Change:** first choice: the probe of I-119. For the next data set: in tools/train.py (or a pass in C over the .tdd files), for records after the drop with at most 4 pieces and ep < 0, replace result and score by the table value. Skip v2 records with a pawn on rank 7 (old rule), as the prototype does.
- **Evidence:** MEASURED: `build/egtb eval KBPK 200 50000 6` gives `table DRAW n 200: mean score (capped 3000) 346 cp, 71% at +200 cp or more`. `build/egtb data data/v2/shard_???00.tdd` gives the record counts. Exact labels were not trained.
- **Checked again:** Ran both commands: KBPK draws get a mean score of 346 cp and 71 % are at +200 or more; the 154 shards give 112,402 records with at most 4 pieces, 40,396 table draws, 24,199 of them at 200 cp or more, and 13 % of the table wins come from drawn games. In 20,000 stored match games KBPK came up in 714.
- **Status:** CONFIRMED. A real error of the eval in a not so rare ending; Elo unknown
- **Risk:** other labels change the score scale a little; one net, one change
- **Test:** train one net on relabelled data against the same recipe without it, then `python3 tools/match.py` with the two nets as `--a-opt EvalFile=` and `--b-opt EvalFile=`, node clock, SPRT [0,4]
- **Effort:** 1.5 h code (ESTIMATE); training about 56 min, match up to 50 min (rates from docs/results.md)
- **Depends on:** I-119 (the tables)

### I-121: see a repetition one move before it happens (upcoming repetition)

- **Where:** src/search.c:755-770 is_repetition, 1171-1200 search
- **What:** A draw by repetition is seen only after the move is made. Stockfish also asks at a node whether a reversible move exists that goes back to an earlier position, with precomputed cuckoo tables of move keys (method of Marcel van Kervinck, https://github.com/official-stockfish/Stockfish/pull/1575).
- **Why:** A side that is worse (alpha < 0) can raise alpha to 0 at once and cut the subtree, one ply earlier. After the drop the board is small, kings and pieces shuffle, and repetition ends many games (docs/results.md: 400 to 416 of 2,000 games in the two movetime matches of M5b and M6b). Ethereal's search, as far as read, does not do it.
- **Change:** Table of the XOR of `rkey` for every reversible non-pawn move (both colours, both squares, plus the side key), built at start. At the top of `search`, for `ply && alpha < 0 && p->halfmove >= 3`: walk `keys[]` back by odd steps, look `rkey ^ keys[i]` up, check that the squares between are empty, and apply the rules of `is_repetition` (same countdown, else threefold, RepRoot). On a hit set `alpha = 0` and return if `alpha >= beta`. Option `CycleDet`, off by default. No patch: only a counter was built.
- **Evidence:** Counters in two work copies, no prototype. Among nodes after the drop, not in check, alpha below 0, halfmove clock at least 3, a legal quiet piece move led to a position already on the path or in the game at 11,753 of 178,500 nodes (6.6 %), and at 11,646 of 176,558 in the second count. The whole subtrees below these nodes hold 36,091 of 4,752,935 nodes (0.8 %), so few nodes can be saved. In 7,907 of the 11,646 the search returned a score below 0, although the side to move can repeat. MEASURED on 60 positions at depth 11.
- **Checked again:** Built an own counter: 11,646 of 176,558 such nodes (6.6 %) have a move back to an earlier position, 6.2 % on 100 other positions. All nodes below them are 0.8 and 0.5 % of the tree, so the saving is small. But 68 and 57 % of these nodes return a score below 0 although a draw is at hand, so the gain would be in the scores. The detection itself is not built.
- **Status:** CONFIRMED. At most 0.8 % fewer nodes (MEASURED upper bound), better draw scores after the drop, Elo unknown
- **Risk:** Before the drop one earlier occurrence is no draw, so the countdown test must be exact; a wrong key gives false draws. tests/test_mate.py (repetition cases) and tests/test_symmetry.py.
- **Test:** A debug assert that every hit is confirmed by making the move; then `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --a-opt CycleDet=true`, pass ACCEPT H1.
- **Effort:** 2 h code; up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md)
- **Depends on:** none

### I-122: `go movetime` stops after about three quarters of the time

- **Where:** src/search.c:1819, deepen
- **What:** the rule "start no new depth after TimeNext (60 %) of the plan" also applies to `go movetime`. With movetime there is no clock to save, so the rest of the time is lost.
- **Why:** the move could use the rest: the next depth runs until the hard limit, and PartialIter takes a better move found in it. This affects tools/play.py (all levels use movetime), the README example and every GUI set to a fixed time per move. Games with a clock do not change.
- **Change:** I-08-1.patch adds `MovetimeFull` (off), so one binary can play the match. It changes the test to `S->use_time && (S->clock || !opt_movetime_full) && dt >= ...`. After a pass, make `S->clock &&` the fixed rule, and update docs/design.md ("Time:").
- **Evidence:** MEASURED, 60 positions from stored match games, `NodesTime=1000`, `go movetime 200`, share of 200,000 nodes used: now mean 0.74, median 0.70, 9 of 60 above 0.95; with the option mean 1.00, all 60 above 0.95. The best move differed in 2 of 60.
- **Checked again:** Ran the patch on 60 positions from stored games with `NodesTime=1000` and `go movetime 200`: mean share of the time used 0.78 now, 0.97 with the option; 12 against 58 of 60 above 0.95; one best move differs. docs/design.md describes the 60 % rule for movetime, but not that it wastes time.
- **Status:** CONFIRMED. About 25 % more thinking time with `go movetime`, no effect with a clock; Elo unknown
- **Risk:** the answer now comes at the full movetime, with no margin, so a GUI that counts its own delay strictly could see a late move. bench and test_clock.py do not change; test_go.py checks that movetime 200 ends in time.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed2_20k.epd --go "go movetime 100" --a-opt NodesTime=1000 --a-opt MovetimeFull=true --b-opt NodesTime=1000 --pairs 3000 --workers 0`
- **Effort:** code 10 min; measuring about 30 min (ESTIMATE: 100,000 nodes per move, about twice the node-clock games of 12.5 min per 3,000 pairs)
- **Depends on:** none

### I-123: reduce a move off the rim less before the drop

- **Where:** src/search.c:1469-1472, search
- **What:** A quiet move from a rim square to an inner square gets an ordering bonus, but the reduction treats it like any other quiet move.
- **Why:** At countdown 1 to 6 such late moves raise alpha more often: 5.8 % against 0.41 % for late non-killer quiets as a whole. Most of the gap comes from killer moves, which I-115 covers: without them it is 1.9 to 2.4 % against 0.3 to 0.4 %. This is not the screened `LMRCD`, which reduced every move less near the drop and leaned negative.
- **Change:** Option `LMRRescue`: in the quiet reduction, `R--` if countdown is 1 to 6, the from square is on RIM and the to square is in INNER.
- **Evidence:** MEASURED counts. The classes are not matched by depth, so the ratio is a hint only. Nodes: +1.8 % in one sample, +6 and +7 % in two others.
- **Checked again:** Counted again with killers apart: a late move off the rim at countdown 1 to 6 that is no killer raises alpha in 1.9 to 2.4 % of the cases, against 0.34 to 0.42 % for other quiets. The claimed 5.8 % appears only with the killers included, which reach 26 to 31 %. Node sum 1.063 and 1.068, more than claimed. Tactics with the net 210/212 against 209.
- **Status:** CONFIRMED. +6 to 7 % nodes (MEASURED), Elo unknown; the related LMRCD leaned negative in the screen
- **Risk:** More nodes before the drop. test_tactics.py covers king escapes.
- **Test:** First the screen of docs/results.md (positions at countdown 2 to 9, two standard errors), as for the other drop ideas. Then: `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt LMRRescue=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build.
- **Effort:** code done; up to 42 minutes of match
- **Depends on:** I-115 (largely the same moves; test that one first)

### I-124: at countdown 1 and 2, order a piece that walks onto the rim last

- **Where:** src/search.c:820, score_moves (and score_quiets at 862, qsearch move loop at 1082)
- **What:** A non-king move from b2-g7 onto the rim at countdown 1 (any move) or countdown 2 (quiet move) throws the piece away, but it is ordered like any other move. A capture onto the rim is even ordered first by MVV (and SEE calls it a gain), although the victim falls anyway.
- **Why:** By the rules, at countdown 1 the position `8/4k3/8/8/3q4/8/4KPP1/R7 b - - 0 12` gives the same position and TT key after d4a4, d4h8 and d4a1 (which "wins" a rook): the queen is just gone. These moves are searched in place of real ones and count for LMR (and LMP at countdown 2). This is not SeeDrop (screened, +0.28 and +0.96, closed), which only zeroes the value of a rim victim in SEE and does not touch the order or the mover.
- **Change:** Patch I-03-1.patch adds the option `DoomedLast` (default 0, bench unchanged). Value 3 is the one to test: mover not a king, from inside b2-g7, to the rim, countdown 1, or countdown 2 and the target empty; quiets get -3,000,000, captures minus 30,000,000. Value 4 also skips such captures in quiescence at countdown 1. Values 1 and 2 also demote rim-to-rim moves, which lose nothing (they are passes); do not use them.
- **Evidence:** MEASURED, 60 positions at countdown 2 to 8 (engine self-play, 3,000 nodes per move, from the seed2 openings), depth 10, unchanged order, counters in the move loop: at countdown 1, 112,929 of 777,029 moves searched were such moves, holding 98,028 of 2,409,834 nodes (4.1 %); at countdown 2, 31,598 of 252,308, 64,719 of 2,687,707 nodes (2.4 %). Total nodes over the 60 positions:

  | Setting | depth 9 | depth 10 | depth 11 |
  |---|---|---|---|
  | off | 1,653,672 | 3,171,417 | 5,462,741 |
  | DoomedLast=3 | 1,612,266 | 2,843,300 | 4,938,128 |
  | AspWindow=26 (noise control) | 1,694,977 | 2,843,490 | 4,765,471 |
  | AspWindow=24 (noise control) | 1,605,709 | 2,783,645 | 4,852,731 |

  The drop in nodes is as large as the noise, so it shows no gain. Also: tactics 211/212 at 20,000 nodes with 0, 1, 3 and 4 (the same late position); `symtest 300 1` with value 3: 0 failures; bench 58667 with the default.
- **Checked again:** The oracle gives the same key after d4a4, d4h8 and d4a1 in the named position. Own counter: 108,894 of 820,250 moves searched at countdown 1 are such moves, and 29,948 of 243,102 at countdown 2. Node sum with DoomedLast=3 is 0.985 and 1.045 in two samples, so there is no gain in nodes, as the finding itself says.
- **Status:** CONFIRMED. 13 % of the moves searched at countdown 1 are throw-aways, but no fewer nodes (MEASURED); Elo unknown, probably near zero
- **Risk:** a throw-away that is good (to reach stalemate, or a block on the rim at countdown 2) is searched late and reduced; it is never cut by the order alone, except by LMP at countdown 2 and by value 4 in quiescence. test_tactics.py and test_symmetry.py.
- **Test:** First the screen of docs/results.md for drop ideas. A node clock match only if it passes: `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt DoomedLast=3 --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build.
- **Effort:** code done (patch; drop values 1 and 2 before merging, 10 min); measuring up to 42 min; no training.
- **Depends on:** none

### I-125: history bonus for the quiet move before a fail low

- **Where:** src/search.c:1561-1586, search
- **What:** Histories learn only at a beta cut (and TTHist). When a node fails low, the opponent's quiet move that led there was good, and Stockfish gives it a bonus in main, continuation and pawn history (https://github.com/official-stockfish/Stockfish/blob/master/src/search.cpp).
- **Why:** In a zero-window node the parent cuts at the same moment and already rewards the move, so this mostly adds weight; in a PV node, where the move raises alpha without a cut, it is new. Stockfish grades the bonus by how surprising the fail low was, the prototype does not.
- **Change:** `I-10-1.patch` adds the option `PriorBonus`, off by default. All five prototypes in it keep `bench` at 58667 and `perftbench` at 14272527 with the options off (MEASURED). Keep the quiet move and the parent position per ply (`prevq`, `ppos`; 0 after a null move and in ProbCut). After the move loop, at an upper bound with `ply && prevq[ply]`: `history_update` and `cont_update` for the parent with `stat_bonus(depth)`.
- **Evidence:** Own script: the 60 positions of tests/fixtures/speed_fens.txt, `ucinewgame`, `go depth 11`, default net, option against none (base 4,752,935 nodes). MEASURED: node sum x0.940, geometric mean per position x1.061, other best move in 11 of 60. `symtest 100 1` with the option: 0 failures. `tests/test_tactics.py` with `EvalFile=<builtin>` at 20,000 nodes: 209 of 212 (default: 209).
- **Checked again:** Built the patch: symmetry, exact and mate tests pass, tactics unchanged. Node sum 0.940 on the 60 speed positions but 1.032 on 100 others, geometric mean 1.061 and 1.013, so the tree does not get smaller. The finding says itself that in zero-window nodes the parent already rewards the move.
- **Status:** CONFIRMED. No fewer nodes (MEASURED), Elo unknown; the related TTHist was NULL twice
- **Risk:** Double bonus for one move; the histories fill faster. The sum of nodes falls but the geometric mean rises, so the effect on the tree is mixed.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --a-opt PriorBonus=true`, pass ACCEPT H1.
- **Effort:** 20 min code; up to 42 min on the node clock (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md)
- **Depends on:** none; if two pass, bundle them in one real-clock match

### I-126: reduce quiet checks that lose material

- **Where:** src/search.c:1469, search
- **What:** No checking move is ever reduced, also not a check onto a square where the piece is simply lost (SEE < 0).
- **Why:** Such late checks raise alpha rarely and cost more nodes than quiets: 0.58 % against 0.41 % in one count, 1.3 % against 0.34 % in a second one, where they cost 11 nodes per move against 4. Checks with SEE >= 0 raise alpha in 6 to 10 % and stay unreduced. So losing checks are better than an average late quiet move, which speaks for a small reduction at most. `CheckExt` and `CheckCD` were about extensions, not this.
- **Change:** Option `LMRBadCheck`: the LMR condition takes `!gives_check || (quiet && !see_ge(p, m, 0))`.
- **Evidence:** MEASURED counts. Nodes: +1.8 % in one sample, -5.5 % and -0.2 % in two others. No clear change.
- **Checked again:** Counted again: late losing checks raise alpha in 1.32 % of 44,557 cases, about four times as often as other late quiets (0.34 %), not about the same. Checks with SEE at or above 0: 9.5 %. Node sum 0.945 and 0.998 with the option. test_mate, which the finding left open, passes with it, and tactics with the net give 210/212.
- **Status:** CONFIRMED. 0 to 5 % fewer nodes (MEASURED), Elo unknown; weak premise
- **Risk:** A king hunt with a sacrifice is seen later. test_mate, test_exact and symtest pass with the option on, tactics with the net 210/212 (209 without).
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt LMRBadCheck=true --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`, pass ACCEPT H1. Up to 42 min (ESTIMATE, 12.5 min per 3,000 pairs, docs/hunt.md). Patched build. Low priority.
- **Effort:** code done; up to 42 minutes of match
- **Depends on:** none

## N: Nets

### N-101: rank nets by the results of held-out games, with a free K for each net and group

- **Where:** tools/train.py:593-617, `report` and `cmd_compare`
- **What:** `compare` measures against the training target with one K. A net with another target, another scale or newer data cannot be ranked that way, so every net needs a match, and 1,000 pairs only see differences above about 6 Elo.
- **Why:** if each net first gets its best K in each of the 14 groups, only what it knows about the result is left. That number agrees with every clear match so far. Difference in squared error x 1000 (negative is better), 95 % margins over blocks of neighbouring games:

  | Net against net | Round 2 games | Round 3 games | Match, Elo |
  |---|---|---|---|
  | v12k200, v1k200 | -7.31 +/- 0.22 | -7.22 +/- 0.22 | +79.17 +/- 8.35 |
  | b1ft, v12k200 | -2.69 +/- 0.14 | -2.65 +/- 0.15 | +38.72 +/- 7.31 |
  | b1sc, v12k200 | -1.37 +/- 0.18 | -1.33 +/- 0.19 | +16.52 +/- 7.11 |
  | b2n, b1ft | -0.75 +/- 0.09 | -0.92 +/- 0.09 | +12.86 +/- 6.48 |
  | b2ft, b1ft | -0.64 +/- 0.06 | -0.74 +/- 0.06 | +11.82 +/- 6.64 |
  | b3ft, b2n | -0.31 +/- 0.05 | -0.36 +/- 0.05 | +2.78 +/- 6.43 |
  | b3n, b2n | -0.25 +/- 0.08 | -0.25 +/- 0.08 | -4.17 +/- 6.22 |
  | v12fac, v12k200 | +0.10 +/- 0.10 | +0.02 +/- 0.10 | +1.96 +/- 3.05 |
  | v12cal, v12k200 | +0.23 +/- 0.09 | +0.18 +/- 0.09 | -1.53 +/- 2.60 |

  The matches used different settings, so there is no exact exchange rate.
- **Change:** N-08-2.patch: `train.py compare PACK --results NET...`. The first net is the reference. The training report stays as it is.
- **Design:** no change to the net, its size (4,414,544 bytes), its cost or src/. Data: the held-out part of any pack that all nets have not trained on.
- **Kill test:** it is the kill test for other ideas. It is itself wrong if a net that is clearly better here (by more than 1.0) loses a match of 1,000 pairs.
- **Evidence:** MEASURED on 1,353,012 and 1,377,475 positions, 14 s for 12 nets. The held-out count of round 3 (1,429,935) equals the log of the box. The patched command gives the same picture on a smaller pack, and tests/test_traindata.py passes with the patch.
- **Checked again:** Ran `compare --results` with 11 nets on parts of rounds 2 and 3 (221,021 and 408,075 held-out positions). All signs of the table came out again, for example b1ft -2.59 +/- 0.27, b1sc -1.38 +/- 0.33 and v12cal +0.20 +/- 0.17 against v12k200, and a net against itself gives 0.000. The split goes by the start position, so games held out in a part are held out in the full pack too.
- **Status:** CONFIRMED. No gain of its own; ranks nets of the same shape in seconds, Elo unknown
- **Risk:** it is a proxy. It does not see speed, the scale between phases, or how a net works with the pruning. Nets of another shape need a match in any case. Do not ship on it alone
- **Test:** in tests/test_traindata.py: a net against itself gives 0.000, and a net with one stack scaled by 0.5 (N-120) stays within its margin
- **Effort:** code done; 20 min for the test
- **Depends on:** none

### N-102: the net is already two nets, so halves of finished nets can be joined and measured

- **Where:** src/nnue.h:54-84, `nn_king_bucket`, `nn_stack`; src/nnue.c:215-220, `load`; new tools/graft.py
- **What:** a position before the drop uses king buckets 0-3, countdown rows 1-24 and last layers 0-3. One after it uses buckets 4-10, row 0 and layers 4-7. Only the bias is common, and row 0 can absorb it. So the first half of net A and the second half of net B make one valid file.
- **Why:** nobody knows which half brought the Elo of the last rounds. b1ft gained +38.72 +/- 7.31 over v12k200 and b2n +12.86 +/- 6.48 over b1ft, each as a whole. The answer decides where data, epochs and a larger H should go. The four nets of rounds 2 and 3 can also be recombined without training.
- **Change:** Two patches add a tools/graft.py, with different command lines. The commands of this entry use the one of N-01-2.patch, which N-107 imports; those of N-105 use the one of N-02-1.patch. Keep one of them in the end. `--late-only` is the same as `--phase after` of N-109: use the one of N-109.
- **Design:** the same layers, 4,414,544 bytes and cost per evaluation as now. No change in src/nnue.h, src/nnue.c, tools/nnuedata.c or tools/train.py. No data needed.
- **Kill test:** the match is the test. Build both mixed nets (under 1 min):
  `python3 tools/graft.py nets/b2n_f7bba62ca0b1.nnue nets/v12k200_df2c80e038b1.nnue nets/mix_b2n_v12.nnue`
  `python3 tools/graft.py nets/v12k200_df2c80e038b1.nnue nets/b2n_f7bba62ca0b1.nnue nets/mix_v12_b2n.nnue`
  and play each against v12k200 (command under Test). If each half brings less than its error margin, or both bring about the same, the split gives no direction and N-109 loses its main reason.
- **Evidence:** MEASURED on 636,287 positions. b2n before + v12k200 after: 0 wrong scores before the drop, 0 after it. The other way round: 0 and 0. The two source nets differ on 99.6 % and 99.5 % of the same positions, so the check can fail. Joining b2n with itself gives the identical file.
- **Checked again:** Built both mixed nets and scored 141,227 held-out positions with the engine code: 0 wrong before the drop and 0 after it, while the two source nets differ on more than 99 %. b2n joined with itself is the identical file, and the two graft tools write the same file. The lines for `--late-only` were read, not run.
- **Status:** CONFIRMED. No direct gain; shows for about 20 to 25 min of matches (ESTIMATE) which half to work on, Elo unknown
- **Risk:** none for the engine. Two halves from different runs may use another centipawn scale, which matters where a search sees both sides of the drop
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 2000 --go "go nodes 50000" --workers 0 --a-opt EvalFile=nets/mix_b2n_v12.nnue --b-opt EvalFile=nets/v12k200_df2c80e038b1.nnue`, then the same with mix_v12_b2n. For `make test`: joining a net with itself gives the same bytes
- **Effort:** code done. About 10 min per match on the Apple M5 Pro (ESTIMATE, 5 min per 1,000 pairs in docs/plan_m6.md)
- **Depends on:** none

### N-103: train on the later scores of the game, and give the result almost no weight

- **Where:** tools/nnuedata.c:152-242 `nd_pack`, 356-357 `nd_batch`; tools/train.py:654-655 (`--reach`, `--far`)
- **What:** the target is the position's own 10,000-node score plus 25 % (search saw the drop) or 50 % (it did not) of the game result. These shares were never measured. The scores of the next plies are in the data and are not used.
- **Why:** the result is one noisy number shared by all positions of a game. Held-out positions were searched with 200,000 nodes to measure how far each target is from that (squared, in expected result x 1000, best K per phase):

  | Target | 24-13 | 12-5 | 4-1 | over 10 pieces | up to 10 | all, round 3 | all, v2 |
  |---|---|---|---|---|---|---|---|
  | today | 21.60 | 17.47 | 8.10 | 5.57 | 5.95 | 11.74 | 18.59 |
  | own score only | 6.30 | 12.15 | 8.42 | 6.09 | 6.17 | 7.83 | 11.78 |
  | 90 % score, 10 % result | 6.48 | 10.53 | 7.25 | 5.35 | 5.91 | 7.10 | 11.42 |
  | later scores mixed in (0.7), 5 % result | 5.19 | 8.60 | 5.79 | 4.89 | 5.32 | 5.96 | 10.38 |

  The last row beats the third by 1.15 +/- 0.57 (round 3) and 1.04 +/- 0.55 (v2), 95 %. In a least-squares fit on round 3 the mean of the next 8 scores gets a weight of 0.44 to 0.60, as much as the own score, and the result 0.01 to 0.04 (-0.10 with up to 10 pieces).
- **Change:** N-08-1.patch: `pack --td 0.7`. Going backwards through a game, the win rate of a position becomes 0.3 of its own search and 0.7 of the next position's value from the other side. Random moves break the chain, scores beyond 3,000 cp stay. Then train with `--reach 0.95 --far 0.95`.
- **Design:** the same layers, weights, file size and cost per evaluation. src/ and the pack format do not change. Data: the existing shards.
- **Kill test:** the control exists: b3n (round 3, from b2n, 6 epochs). Same recipe, new target:
  1. `tar -xf data/box_2312/data/b3.tar.zst -C data` (4.4 GB) and `tar -xzf data/box_2312/final_2312.tgz --strip-components 1 trapdoor-chess/runs/b2n/last.pt`
  2. `make nnuedata && python3 tools/train.py pack data/b3 data/b3td.pack --td 0.7`, about 1 min (ESTIMATE, 400 of 7,702 shards took 1.9 s)
  3. `python3 tools/train.py run data/b3td.pack --name b3td --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6 --reach 0.95 --far 0.95`, about 8 min on the M5 Pro (ESTIMATE, 0.91M positions per second, docs/plan_m6.md)
  4. `python3 tools/train.py compare data/b3td.pack --results data/box_2312/b3n_bd500d2f4a54.nnue nets/b3td_HASH.nnue` (N-101), seconds

  Dead if b3td is not at least 0.25 better than b3n; that is what all of round 3 gained. A second net from a pack without `--td` and the same shares tells which half of the change works.
- **Evidence:** MEASURED: the table (1,536 and 988 positions). `--td 0` gives the old pack byte for byte. With 0.7 only the score differs, and 199,734 samples agree with a second version in Python. tests/test_traindata.py passes. Not trained.
- **Checked again:** `--td 0` gives the old pack byte for byte, with 0.7 only the score differs. An own check with 1,300 other positions of round 3 and 200,000 nodes gave a weighted distance of 5.87 for the target of today, 3.03 for 90/10 and 2.58 for the new one; 90/10 minus new is 0.59 +/- 0.31 with equal weights per phase. Not trained.
- **Status:** CONFIRMED. Expected gain: the cleanest target of all, a small positive step is likely; Elo unknown. Tested on 27.12.2026: dead, `b3td` is 0.517 +/- 0.060 worse than `b3n` with `--results` (docs/plan_net.md)
- **Risk:** The judge is b2n, so it shares blind spots with the scores, and the result does not. Noise also averages out over many games, so the table overstates the gain. That is why the kill test uses results only. Two things change at once, the share of the result and the later scores. In the check most of the gain comes from the smaller share of the result, so train the second net without `--td` in any case.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --pairs 10000 --a-opt EvalFile=nets/b3td_HASH.nnue`, pass ACCEPT H1. For `make test`: `--td 0` equals the old pack, and one game with known scores
- **Effort:** code done; about 10 min per net, match up to 42 min (ESTIMATE, rate of docs/hunt.md)
- **Depends on:** N-101 for the kill test

### N-104: train on positions that the search asks the net about, not only on positions of games

- **Where:** src/datagen.c:88-152 `play`; tools/nnuedata.c:179-229 `nd_pack`; src/search.c:1004 `eval_clock`
- **What:** every training position stood on the board of a game between two good players. The net is asked about positions inside the search, after bad moves of both sides. It is about twice as wrong there.
- **Why:** quiet positions after the drop, the net's static score against a new 10,000-node search:

  | Positions | Count | Net b2n | Hand-written eval |
  |---|---|---|---|
  | from round 3 games (b2n never trained on them) | 4,346 | 8.26 +/- 0.47 | 32.37 +/- 0.77 |
  | net calls in searches of 100,000 nodes | 2,948 | 18.10 +/- 1.15 | 42.95 +/- 1.48 |
  | factor | | 2.20 (95 %: 1.86 to 2.56) | 1.33 (1.22 to 1.44) |

  The hand-written eval shows how much harder these positions are in themselves: a factor of 1.33. The net loses 1.65 times more than that (95 %: 1.44 to 1.89). This part looks like missing training data. It is no proof: 5 % of the positions hold 64 % of the error, and many of those are tactics no static score can see.
- **Change:** N-09-1.patch. `make relabel` builds tools/relabel.c. `build/relabel tree` searches some positions of existing games, keeps a random sample of all positions the net was asked about, and labels each with its own search. They are normal records with `REC_RANDOM`, so they train on the score only. `nd_pack` needs a two-line fix: it takes all games that hold only such records for copies of the first one. MEASURED on 1,118 roots: 1,117 dropped as copies without the fix, 0 with it.
- **Design:** (11 x 768 -> 256) x 2 -> 16 -> 32 -> 1, as now. 2,239,624 weights, 4,414,544 bytes, the same multiply-adds and cache lines per evaluation. src/nnue.h, src/nnue.c and tools/train.py do not change. src/search.c gets a hook that only exists with `-DTREE_HOOK`, so the engine stays the same (bench 58667, perftbench 14272527). Data: 60M labelled tree positions beside the self-play games. About 55 % stay after packing. That takes 5.5 h on the M5 Pro, ESTIMATE: 179 labels per second and process were measured, scaled to 17 workers with the datagen rate.
- **Kill test:** 5.9M labels, one net, no match. The control exists: b3n (round 3, from b2n, 6 epochs).
  1. `make relabel nnuedata && tar -xf data/box_2312/data/b3.tar.zst -C data && tar -xzf data/box_2312/final_2312.tgz --strip-components 1 trapdoor-chess/runs/b2n/last.pt && mkdir data/t3`
  2. `ls data/b3 | sed -n 's/^shard_\(.*\)\.tdd$/\1/p' | xargs -P $(($(sysctl -n hw.ncpu)-1)) -I{} build/relabel tree data/b3/shard_{}.tdd data/t3/shard_{}.tdd {} 600 100000 32 10000`, about 33 min (ESTIMATE, as above)
  3. `python3 tools/train.py pack data/t3 data/t3.pack && python3 tools/train.py pack data/b3 data/t3 data/b3t.pack`, 1 to 2 min (ESTIMATE)
  4. `python3 tools/train.py run data/b3t.pack --name b3t --factor --init runs/b2n/last.pt --lr 2e-4 --epochs 6`, about 8 min (ESTIMATE, 0.91M positions per second)
  5. `python3 tools/train.py compare data/t3.pack data/box_2312/b3n_bd500d2f4a54.nnue nets/b3t_HASH.nnue`, seconds. The held-out roots are the same in both packs.

  Dead if b3t is not at least 1.0 lower than b3n in the column "all" (b3n is near 19.2). For scale: the step from v12k200 to b2n, about 50 Elo, gave 2.81 +/- 0.48 there, and all of round 3 gave 0.07 +/- 0.17 (b3n) and 0.29 +/- 0.11 (b3ft).
- **Evidence:** MEASURED: the table, and again with the finished tool on 19,413 other tree positions of 1,118 roots: b2n 18.27 after the drop. The differences under Kill test are from that set, with 95 % margins. tests/test_traindata.py passes with the patch. The patch applies to a fresh copy, and a second run of `relabel games` wrote the same bytes. Not trained.
- **Checked again:** Built `relabel` and labelled 5,056 tree records and 6,733 game records of round 3. After the drop b2n has an error of 18.63 +/- 2.71 on 2,199 tree positions and 7.40 +/- 0.88 on game positions, the hand-written eval 44.87 and 34.34. Without the fix in `nd_pack` 157 of 158 roots were dropped as copies, with it 0. Not trained.
- **Status:** CONFIRMED. Expected gain: the largest gap in the data that was found; Elo unknown. Tested on 27.12.2026: `b3t` is 1.094 lower than `b3n` in "all" and 0.041 +/- 0.016 worse with `--results`. Matches against `b2n` on a node clock: `b3t` +5.19 +/- 2.30, and with 57M labels `r100rold` +11.68 +/- 2.33. On a real clock `r100rold` +7.71 +/- 3.77: it is the built-in net (docs/plan_net.md)
- **Risk:** The net could give up accuracy on game positions. Pack round 3 alone and `compare` there too, best with `--results` of N-101. The roots are played by the engine itself, so its blind spots stay. The labels come from an empty hash table and are noisier than those of games. The top 5 % of the positions hold about 65 % of the error, so give the loss with its margin.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --pairs 10000 --a-opt EvalFile=nets/b3t_HASH.nnue`, pass ACCEPT H1. For `make test`: pack two games of only `REC_RANDOM` records and expect no copy
- **Effort:** code done; kill test about 45 min; full data 5.5 h; match up to 42 min (ESTIMATE, rate of docs/hunt.md)
- **Depends on:** none. Goes well with N-103

### N-105: half the width after the drop (H 256 before, 128 after)

- **Where:** src/nnue.c `load`, `sums`, `eval_h`, `nnue_eval`; src/nnue.h `NNHeader`
- **What:** give the late half its own width. It does 85.5 % of the evaluations, and has 36 squares and few pieces to describe.
- **Why:** nearly all work of an evaluation grows with the width. Nothing has to be converted at the drop, because the king bucket changes there and the sums start from the store anyway.
- **Change:** N-02-2.patch. The unused header field `reserved` becomes `late_h` (0 = the same width, so all present files still load). Rows, sums, stacks and fast paths follow the phase. In train.py: train a normal net with `--hidden 128 --phase after` (N-109), then join the halves with `tools/graft.py EARLY LATE NAME --two`. tools/nnuedata.c does not change.
- **Design:**

  ```
  before the drop: (4 x 768 -> 256) x 2 -> 16 -> 32 -> 1, 4 stacks   (as now)
  after the drop:  (7 x 768 -> 128) x 2 -> 16 -> 32 -> 1, 4 stacks
  ```
  | One evaluation after the drop | Now | H 128 |
  |---|---|---|
  | 16-bit additions, 3.48 rows per side (counted) | 1,782 | 891 |
  | squares | 512 | 256 |
  | multiply-adds of the small layers | 8,736 | 4,640 |
  | 64-byte lines of weights | about 204 | about 112 |
  | file, bytes | 4,414,544 | 3,021,904 |

  So 52 % of the operations and 55 % of the lines (ESTIMATE, counted from the code). Data: the packs that exist.
- **Kill test:** in this order, stop at the first failure.
  1. What is the speed worth at most? 21 min, no training. N-02-3.patch adds the measuring option `LateSpeed`: on the node clock, searches after the drop get that many percent of the nodes. `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 5000 --clock 2+0.02 --nodes-time 1000 --workers 0 --a-opt LateSpeed=120`. Below +3 Elo the idea is dead: 20 % is near the top of the estimate, and the net has lost nothing yet.
  2. What does the width cost? `python3 tools/train.py pack data/v2 data/v2n.pack` (about 2 min), then `python3 tools/train.py run data/v2n.pack --name w128 --hidden 128 --k 200 --factor --limit 50000000 --epochs 6` and the same as `w256` with `--hidden 256` (each about 6 min, ESTIMATE from 0.91M positions/s). Graft both on `b2n` with N-02-1.patch and play them against each other as in N-102, 3,000 pairs, 12.5 min, equal nodes. Dead if H 128 loses more than step 1 gained.
- **Evidence:** MEASURED: with `b2n` the patched engine has bench 58667 and perftbench 14272527, and tests/test_nnue.py (release, debug) and tests/test_traindata.py pass. A late half cut to 128 was written filled up for the old engine and with two widths for the new one: bench 63025 on both, the same scores, nodes and lines in 60 searches of 10,000 nodes, `symtest 200 1` without a failure. Speed after the drop: ESTIMATE +10 to +23 %. Basis: the net takes 30 % (docs/plan_m6.md) to 47 % (a profile made during this audit) of the time, about four fifths of that depends on the width, and half of it goes.
- **Checked again:** Same bench 63025 for the padded net in the old engine and the two-width net in the new one, 0 symtest failures, tests/test_nnue.py passes, and an AVX2 build passes symtest under Rosetta. Same nodes on 60 game positions: 13.3 % fewer instructions per node, 14.9 % fewer after the drop. With the net of today the patch costs 2.0 % more. The speed was not measured, the machine was busy.
- **Status:** CONFIRMED. Expected gain: some speed after the drop against a weaker late half; Elo unknown
- **Risk:** the narrow half plays worse. In the counted searches 70 % of the evaluations after the drop were above 400 cp, so part of the speed is spent on decided games. The evaluation code exists twice, which matters more on x86
- **Test:** tests/test_nnue.py: write a net with `late_h` 128 and one with 96 and compare with the second implementation there; last the real-clock match, 5+0.05, against `b2n`
- **Measure later:** N-02-1.patch and N-02-2.patch in a fresh copy. `B=nets/b2n_f7bba62ca0b1.nnue`, then `python3 tools/graft.py $B $B pad --cut 128` and `python3 tools/graft.py $B $B two --cut 128 --two`; the unpatched copy: `make release NET=nets/pad_HASH.nnue`, the patched one: `make release NET=nets/two_HASH.nnue`; then `python3 tools/speed.py OLD NEW --fens tests/fixtures/speed_fens.txt --nodes 50000 --rounds 12 --opt Hash=64`. The node counts must be identical.
- **Effort:** engine code written; 1 h for tests; kill test about 50 min; full training 1 h
- **Depends on:** N-102

### N-106: a narrow expert for few pieces: the last stacks read only 128 of the 256 sums

- **Where:** src/nnue.c:115 `take_stack`, 260 `start_state`, 435 `sums`, 669 `eval_h`; src/nnue.h `NNSlot`, `NNState`; tools/train.py `build_model`
- **What:** the stacks for at most 10 pieces answer 38 % of the evaluations, with at most 15 pieces it is 73 %. They pay for the same width as a full board. Let them read only the first K sums of each half. Then the other sums need no update either.
- **Why:** pieces only leave the board. Below a position with 10 pieces nobody asks for the upper sums again, so they can stay old. One file, one set of sums and no gate that can be wrong.
- **Change:** N-07-1.patch (engine, and tools/narrow_net.py, which makes a test net) and N-07-2.patch (`train.py --narrow K --narrow-from S`). The header field `reserved` holds K + 65536 * S. A slot has a flag `wide`; a wide position never starts from a narrow slot. Files of today still load. An old engine gives the same scores with a narrow file, because the unused weights are 0.
- **Design:**

  ```
  more than 10 pieces, or before the drop: (11 x 768 -> 256)            x 2 -> 16 -> 32 -> 1, stacks 0-5
  at most 10 pieces:                       (the first 128 of these 256) x 2 -> 16 -> 32 -> 1, stacks 6-7
  ```
  File size as now, 4,414,544 bytes; 8,192 weights of the two stacks are 0. A narrow evaluation has 4,096 multiply-adds in the first small layer in place of 8,192 and reads 64 in place of 128 cache lines there, and half of every changed row (ESTIMATE, counted). Walking through games, one evaluation takes 2,619 instructions with H 256 and 1,636 with H 128 (MEASURED). tools/nnuedata.c does not change. Data: the packs of the box rounds.
- **Kill test:** same pack, same start, with and without the option:
  `python3 tools/train.py run data/b3.pack --name ctl --init runs/b2n/last.pt --factor --lr 2e-4 --epochs 4`
  `python3 tools/train.py run data/b3.pack --name nar6 --init runs/b2n/last.pt --factor --lr 2e-4 --epochs 4 --narrow 128 --narrow-from 6`
  About 5 min each (ESTIMATE: 69.9M positions at 0.91M per second). Kill it if the loss "after the drop" of nar6 is more than 1 % above ctl. The 1 % is a guess.
- **Evidence:** MEASURED, `tools/speed.py`, 60 game positions, 50,000 nodes, same nodes on both sides, 6cde631 against the prototype. Each row uses a test net of that shape:

  | Narrow stacks | Instructions per node | Change |
  |---|---|---|
  | none (`b2n`) | 3,910 to 3,953 | +1.1 % |
  | at most 6 pieces | 3,852 to 3,835 | -0.4 % |
  | at most 10 pieces | 4,080 to 3,922 | -3.9 % |
  | at most 15 pieces | 4,115 to 3,760 | -8.6 % |

  Bench 58667, perftbench 14272527, tests/test_nnue.py and tests/test_traindata.py pass, symtest finds 0 failures on release, sanitize and plain for all three shapes. A narrow header on an unchanged net is refused.
  The quality is the open point. With only the first small layer fitted again and the first layer as it is, the loss x 1000 on held-out games rises from 14.4 to 22.5 (7 to 10 pieces) and from 5.5 to 8.2 (at most 6). Real training must win that back. The changes in train.py were only compiled, there is no PyTorch here.
- **Checked again:** Same scores and nodes in the old and the new engine for test nets with 6 and 10 pieces, 0 symtest failures, tests pass, also an AVX2 build. Instructions per node: +1.3 % with b2n, -4.1 % with a narrow net for at most 10 pieces, -9.4 % for at most 15. Speed and the trained quality were not measured.
- **Status:** CONFIRMED. Expected gain: a few percent of work saved, quality open; Elo unknown
- **Risk:** weaker endgames. A net without narrow stacks pays 1.1 % more instructions. symtest catches a wrong slot
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 5000 --clock 5+0.05 --a-opt EvalFile=nets/NAR6.nnue --b-opt EvalFile=nets/CTL.nnue`. In tests/test_nnue.py: a random net with narrow stacks
- **Measure later:** N-07-1.patch, `python3 tools/narrow_net.py nets/b2n_f7bba62ca0b1.nnue nets/t6.nnue --first 6`, then `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --opt EvalFile=nets/t6.nnue --fens tests/fixtures/speed_fens.txt --nodes 50000`, and once more without EvalFile for the price with b2n
- **Effort:** engine done, 1 h for the test. Training 10 min for both nets. Match about 3.5 h with 9 workers (ESTIMATE, 0.8 games per second)
- **Depends on:** none. N-109 (`--init` from a .nnue file) helps if runs/b2n/last.pt is gone; both patches change `cmd_run`, so merge by hand

### N-107: a larger first layer before the drop only (H 512 / 256)

- **Where:** src/nnue.c:42-58 (one `net_h` for all), 170-234 `load`, 669-689 `eval_h`, `nnue_eval`; src/nnue.h
- **What:** H is one number for the whole file. With two nets each side of the drop gets its own H.
- **Why:** the half before the drop needs its neurons more, and there they cost less over a game. The least important neurons of b2n were replaced by their mean, without new training. Change of the win rate, squared x 1000, 20,000 positions each (MEASURED):

  | Neurons kept | 224 | 192 | 160 | 128 |
  |---|---|---|---|---|
  | before the drop | 2.52 | 6.26 | 12.64 | 26.44 |
  | after it | 0.98 | 2.65 | 5.03 | 7.76 |

  v12k200 shows the same picture (5.15 against 1.63 at 192). This says that the first half is fuller, not that 512 is better.
- **Change:** N-01-1.patch (engine and tools/two_nets.py). `Net nets[2]`, each with H, first layer, countdown rows and four stacks. The code is compiled for H 256 and 512 on each side, any other H takes the general path. Files of today still load. A format 2 file (`TDNNUE2`) holds both nets one after the other, and the header field `reserved` holds the second H.
- **Design:**

  ```
  before: (4 x 768 -> 512) x 2 -> 16 -> 32 -> 1, 4 stacks, 25 countdown rows
  after:  (18 x 432 -> 256) x 2 -> 16 -> 32 -> 1, 4 stacks          (N-112)
  ```
  About 3.7M weights, 7,263,312 bytes. Before the drop per evaluation (ESTIMATE, counted): 16,384 multiply-adds in the first small layer in place of 8,192, the other 544 stay; about 96 lines of 64 bytes for the changed rows in place of 48, and 256 lines of weights in place of 128. After the drop the same arithmetic as now. tools/nnuedata.c and tools/train.py need only N-109, because the half before the drop is trained with `--hidden 512`. Data: the 35M positions of v2 before the drop, or 49M with v1.
- **Kill test:** same positions, same target, two runs of the first half:
  First `python3 tools/train.py pack data/v2 data/v2b.pack`, then:
  `python3 tools/train.py run data/v2b.pack --name p256 --phase before --factor --hidden 256 --epochs 12`
  `python3 tools/train.py run data/v2b.pack --name p512 --phase before --factor --hidden 512 --epochs 12`
  About 8 and 16 min (ESTIMATE: 0.91M positions per second, half of that with H 512). Kill it if the validation loss of p512 is not at least 1 % below p256 (a guess, see N-109).
- **Evidence:** MEASURED, instructions per node with b2n padded to H 512 by neurons that do nothing, so every row searches the same nodes. Loading is taken off, base is 6cde631:

  | Net | 60 game positions, 50,000 nodes | Full boards before the drop, 200,000 nodes |
  |---|---|---|
  | prototype, 256 / 256 | +1.6 % | +4.8 % |
  | prototype, 512 / 256 | +6.4 % | +33.1 % |
  | prototype, 256 / 512 | +30.8 % | +14.0 % |

  Bench 58667 with all of them, perftbench 14272527, tests/test_nnue.py passes on release and sanitize, symtest with 512 / 256 finds 0 failures (also on sanitize). Speed: ESTIMATE, a loss of 5 to 10 % over a game and 25 to 30 % on full boards, from the instructions and the larger memory traffic.
- **Checked again:** b2n as 256/256 and as 512/256 gives bench 58667 and 0 symtest failures. The neuron test came out alike: win rate change with 192 kept 7.81 before the drop and 3.52 after it, with 128 kept 24.97 and 11.33. Instructions per node with 512/256: +6.5 % on 60 game positions, +22.9 % on those before the drop. Not trained, speed not measured.
- **Status:** CONFIRMED. Expected gain: a fuller first half, paid with speed before the drop; Elo unknown
- **Risk:** the slow part falls in the first moves, where the clock is planned. The first plies are also where the static error is smallest. tests/test_nnue.py has no random net of format 2 yet
- **Test:** a real clock, because the cost is speed: `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 5000 --clock 5+0.05 --a-opt EvalFile=nets/two.nnue --b-opt EvalFile=nets/b2n_f7bba62ca0b1.nnue`
- **Measure later:** N-01-1.patch, `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000`. This gives the price of the two-net code alone (same bench)
- **Effort:** engine done, 1 h for a format 2 test. Training 25 min. Match about 2 h with 9 workers (ESTIMATE, about 13 s per game)
- **Depends on:** N-102 (graft.py is imported), N-109, N-112 (the inputs after the drop in the design)

### N-108: H 512 at the old price of the small layers: multiply two halves in place of squaring

- **Where:** src/nnue.c:476 `activate`, 531 `layer1`, 669 `eval_h`; src/nnue.h; tools/train.py `build_model`, `half`
- **What:** today each of the 256 sums is clamped and squared. With H 512 the first 256 sums are multiplied by the other 256. The next layer still gets 256 numbers per colour, so only the first layer grows. Stockfish uses this form.
- **Why:** one half can switch the other off, which a square cannot do. A plain H 512 also doubles the first small layer (8,192 to 16,384 multiply-adds); this one does not. N-107 is a plain H 512, before the drop only.
- **Change:** N-06-2.patch has the engine side as a prototype behind `NN_PAIR` (x86 falls back to plain loops and needs AVX code). To finish it:
  1. src/nnue.h: use the header field `reserved` for the form (0 square, 1 pair) and refuse other values in `load`.
  2. train.py, new flag `--pair`; in `half`: `v = v.clamp(0, 1); x = v[:, :h // 2] * v[:, h // 2:]`, then the same rounding line. `w1` gets `h` columns, not `2 * h`. `write_net` writes 1 into `reserved`.
  3. train.py, `--init` with a net of half the H: `ft`, `bias`, `count` and `shared` become two copies side by side. Then add normal noise of 0.005 to the second copy of `ft`. Without noise both halves get the same gradient and stay equal for good.
- **Design:**

  ```
  (11 x 768 -> 512) x 2, first 256 x second 256 -> 16 -> 32 -> 1, 8 stacks
  ```
  4,408,968 weights (now 2,239,624), 8,753,232 bytes (now 4,414,544). Per evaluation (counted): small layers 8,736 multiply-adds as now, 512 products in place of 512 squares. A quiet move touches 64 lines of 64 bytes of weight rows in place of 32, and the sums 64 in place of 32. ESTIMATE: 10 to 15 % fewer nodes per second. Basis: first layer and activation took about 21 % of the time in the first audit, less since then, and both roughly double. tools/nnuedata.c does not change. Data: rounds 1 to 3 together, 208M positions. One round is too little: `b1sc`, from zero on 68.6M, ended at 0.01113 on its training data and 0.01281 on validation.
- **Kill test:** the control `b3n` exists: from `b2n`, round 3, validation loss 0.014576 at the start and 0.014456 after 6 epochs. That step gave no Elo (-4.17 +/- 6.22).
  1. `tar --zstd -xf data/box_2312/data/b3.tar.zst -C data`
  2. `python3 tools/train.py pack data/b3 data/b3.pack` (must show 69,880,454 training positions)
  3. `tar -xzf data/box_2312/final_2312.tgz --strip-components 1 trapdoor-chess/runs/b2n/last.pt`
  4. `python3 tools/train.py run data/b3.pack --name b3pair --hidden 512 --pair --init runs/b2n/last.pt --factor --lr 2e-4 --epochs 6`, about 13 min on the M5 Pro (ESTIMATE, from 0.91M positions/s with H 256)

  Kill it if the best validation loss is not below 0.01434, a second step of the same size.
- **Evidence:** MEASURED: `python3 tools/grownet.py nets/b2n_f7bba62ca0b1.nnue OUT --h 512 --pair` (from N-06-2.patch) makes the larger net with the same scores, bench 58667. With random numbers in the second half `symtest` has 0 failures. Same nodes on the 60 game positions of tests/fixtures/speed_fens.txt with 50,000 nodes: 12.3 % more instructions per node. Noise of 0.002 / 0.005 / 0.01 / 0.02 moves the loss from 14.437 to 14.444 / 14.494 / 14.720 / 15.383. Patch without switches: bench 58667, perftbench 14272527, test_nnue passes. The training side is not written.
- **Checked again:** `grownet --pair` keeps the scores: bench 58667 and the same nodes on 60 positions; with random numbers 0 symtest failures. The price is 12.3 % more instructions per node, 15.3 % before the drop and 11.6 % after it. The trainer flag `--pair` does not exist yet, and nothing was trained.
- **Status:** CONFIRMED. Expected gain: doubtful until a larger pack shows it, because 12 % more work must be won back; Elo unknown
- **Risk:** 8.8 MB no longer fits the second-level cache of many CPUs, worse with many engines at once. tests/test_nnue.py must learn the form.
- **Test:** a real clock, because the price is speed: `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 5+0.05 --pairs 5000 --a-opt EvalFile=nets/pair_HASH.nnue --b-opt EvalFile=nets/b2n_f7bba62ca0b1.nnue`. One binary must run both forms at full speed, so compile `eval_h` for both.
- **Measure later:** N-06-2.patch. OLD is the release build. NEW is the `cc` line of `make release` with `-DNN_PAIR=1 -DFAST_H=512` and `NET_FILE` set to the grown net. `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000`. Same nodes on both sides, so this gives the price before any training.
- **Effort:** engine 2 h with AVX, trainer 1 h, kill test 20 min, full training about 40 min (ESTIMATE), match about 4 h with 9 workers (ESTIMATE, about 13 s per game)
- **Depends on:** the speed run first. If it costs more than 20 %, stop there

### N-109: train each half alone (`--phase`), and start from a net file

- **Where:** tools/train.py:410-551, `cmd_run`
- **What:** both halves are trained in one run with one learning rate, one number of epochs and one "best epoch", although they share no weight but the bias. Only 23 % of the positions are before the drop.
- **Why:** A run for the first half alone needs a quarter of the time, so its epochs, rate and data can be tuned for it. The first half is the weaker one near the drop: the error against a 100,000-node search grows from 3.1 at countdown 17-20 to about 21 at 8-4, and lies between 8 and 14 after the drop. The last rounds helped the second half more: judged by the results of held-out games, b2n is better than v12k200 by 1.3 to 3.0 in every phase before the drop and by 3.0 to 4.6 after it (squared error x 1000, best K per phase, 408,075 positions).
- **Change:** N-01-3.patch, only tools/train.py: `--phase before|after|all` picks the samples, and `--init` also takes a .nnue file, also with a larger `--hidden` (the new neurons change no score at the start). Afterwards join the trained half with the other half of the net in use (N-102). Take only the trained half: AdamW's weight decay also shrinks the weights that get no gradient.
- **Design:** same layers, weights, size and cost per evaluation as now. src/nnue.h, src/nnue.c and tools/nnuedata.c stay. Data: all packs that exist. data/v2 has about 35M positions before the drop and 116M after it.
- **Kill test:** First pack the newest round, `python3 tools/train.py pack data/b3 data/b3.pack`, then `python3 tools/train.py run data/b3.pack --name pre1 --phase before --factor --init nets/b2n_f7bba62ca0b1.nnue --lr 2e-4 --epochs 12`, about 4 min (ESTIMATE, 0.91M positions per second). The control is the half before the drop of b3n, which had the same start and data but 6 epochs for both halves together; with 6 epochs the test would only repeat b3n. Join each of the two with b2n's half after the drop (N-102) and compare them with `--results` (N-101) on round 3. Dead if pre1 is not better than the b3n half by more than the margin.
- **Evidence:** MEASURED: b2n read by the new `--init` code and written again is the identical file. Widened to H 512 it gives the same score on 57,845 of 57,845 positions. `--phase` picks 149,338 and 486,949 of 636,287 samples, all on the right side. tests/test_traindata.py passes. There is no PyTorch here, so the training loop itself was read, not run.
- **Checked again:** b2n read by the new code and written again is the identical file, and read with H 512 it gives the same score on all positions tried. train.py compiles, the training loop was read, not run. At countdown 9-12, judged by results, b2n is better than v12k200 by 1.31 +/- 0.70 on 29,212 positions.
- **Status:** CONFIRMED. A tool for N-107 and N-112; small gain of its own, Elo unknown
- **Risk:** the two halves can drift to different centipawn scales, and a search before the drop compares both. Only a match shows it. `--resume` of older runs still works, a missing phase counts as `all`
- **Test:** the match of N-102 with the joined net against b2n, 5,000 pairs. In tests/test_traindata.py: read and write a net, compare the bytes
- **Effort:** code done, 15 min for one real run of the trainer. Training 4 to 15 min per half before the drop
- **Depends on:** N-102

### N-110: a tool that kills net ideas in 90 seconds without PyTorch

- **Where:** new file tools/netprobe.py
- **What:** the probe behind the table of N-115. A new idea is a function that returns extra numbers per position; the tool says how much loss they take away on held-back shards.
- **Why:** a training run and a match cost an hour or more per idea. Five of six net ideas fell in one run of 88 s.
- **Change:** N-05-1.patch adds the file. New ideas go into `part1` (all countdowns) or `part2` (few countdowns, with random units). No engine change.
- **Design:** no new net. No change in src/nnue.h, src/nnue.c, tools/nnuedata.c or tools/train.py. Data: about 1,500 shards from a round that the net was not trained on.
- **Kill test:** for the tool itself: the row `other` must be positive, because a second net always adds something. With 200 shards it is not at countdown 1 (-0.167 +/- 0.137), so that is too few. With 1,577 it is (+0.327 +/- 0.081).
- **Evidence:** MEASURED: a longer version of the numpy net, with the same arithmetic, differs from the engine by 0.54 cp on average over 80,000 positions. The full run took 88 s and 64 s of CPU time on an Apple M5 Pro.
- **Checked again:** Ran the tool with 1,100 shards of round 3: it ends after about one minute, and the control row `other` is positive in all four countdowns (+0.271 +/- 0.080 at countdown 1). It gave the same picture as the tables of N-115.
- **Status:** CONFIRMED. A cheap filter for ideas before the drop; no Elo of its own
- **Risk:** it can only kill. It misses ideas that need the whole net to learn again, and less loss is not more Elo. Only positions before the drop are used
- **Test:** in `make test` a run on a few shards that only checks that it ends, and that the numpy net agrees with `eval` within 2 cp on average
- **Effort:** code done, 30 min for the test (ESTIMATE)
- **Depends on:** none

### N-111: test a new input in a minute before a net is trained, and drop four of the six ideas now

- **Where:** new tools/inputprobe.c; it uses tools/nnuedata.c:128 `sort_record` and src/nnue.c:684 `nnue_eval`
- **What:** a linear fit shows which facts the net does not know yet. It predicts the error, win rate of the 10,000-node search score minus win rate of the static score (K 200), from a block of candidate inputs. Only what a block adds to a control (material, piece-square, one number per stack) on held-out games counts.
- **Why:** a new feature set costs days of code and a training round. The probe says that the net already knows most of the facts on the list:

  | Block, share of the held-out error it removes | Hand eval, before / after the drop | `b2n`, before / after | `b2n` after a depth 1 search, before / after |
  |---|---|---|---|
  | attacks by piece types | 8.5 / 4.8 % | 0.1 / 0.3 % | 0.2 / 0.3 % |
  | the same and the attacked square | 10.0 / 5.6 % | -0.1 / 0.2 % | -0.2 / 0.2 % |
  | pawn pairs on the same or the next file | 1.9 / 2.5 % | -0.3 / 0.0 % | -0.4 / 0.0 % |
  | rescue cost, what falls, spare moves | 5.4 % / none | 0.4 % / none | 1.2 % / none |
  | king: safe squares, attacked squares, attackers | 1.0 / 1.3 % | 0.0 / 0.1 % | 0.3 / 0.1 % |
  | safe mobility, before the drop to b2-g7 only | 4.3 / 3.7 % | 0.0 / 0.3 % | -0.1 / 0.3 % |
  | hanging pieces | 6.0 / 4.3 % | 0.3 / 0.7 % | 0.1 / 0.3 % |
  | all but squares and pawn pairs | 16.5 / 10.2 % | 0.7 / 1.2 % | 1.1 / 0.7 % |

  The hand eval is the positive control: it has none of the mobility, threat and king terms, and the probe finds them. A search of one ply already repairs half of the hanging pieces. The rescue count is the only block that is worth more after it.
- **Change:** apply N-04-1.patch and add a Makefile target like `texel`. Rule: no pawn pairs, and no king, mobility or threat set of its own for this net. Run the probe again after a change of H or of the data.
- **Design:** no net change. The blocks are lists of row numbers in `feats()`, so a new idea is a few lines.
- **Kill test:** this is the kill test for all input ideas. With 450,000 positions or more, a block that removes less than 0.5 % of the error in both columns of `b2n` gets no net. 100,000 positions are too few: there every block looks useless.
- **Evidence:** MEASURED. `build/inputprobe 0 700000 0 0.0001 nets/b2n_f7bba62ca0b1.nnue data/b3/*.tdd`: error 8.849 (x 1000), "hanging pieces over control 0.065 +/- 0.006", "pawn pairs -0.002 +/- 0.004". `inputprobe 1 450000 0 ...`: error 15.282, "drop/rescue 0.062 +/- 0.010". Depth 1 with 250,000: error 13.238, "drop/rescue 0.161 +/- 0.019". The hand eval had 100,000 positions before and 200,000 after the drop. The errors treat positions of one game as independent, so they are too small. The strength of the fit (0.0001) was chosen on the same held-out games.
  For scale, on 300,000 positions each: `b1ft` 15.523 before and 9.869 after the drop, `b2n` 15.221 and 8.866. That step, 2 % and 10 % less error, came with +12.86 +/- 6.48 Elo in the match.
- **Checked again:** Ran the probe with 300,000 positions before and 500,000 after the drop. Drop and rescue 0.069 +/- 0.013 (0.5 %), hanging pieces 0.063 +/- 0.007 after the drop (0.7 %), pawn pairs below zero in both, attacks with squares -0.2 and 0.3 %. The depth 1 column was not run again.
- **Status:** CONFIRMED. Saves training rounds on inputs the net already knows; no Elo of its own
- **Risk:** the fit is linear, so it can miss an input that only helps together with others. The judge is the engine's own search.
- **Test:** `inputprobe 1 100000 0 0.0001 hand data/b3/*.tdd` must show a large gain for the threat types (8.5 % here)
- **Effort:** code done as a prototype, 30 min to clean up; about 1 min per run
- **Depends on:** none

### N-112: a real 6x6 net after the drop: 36 squares and a table for every king square

- **Where:** src/nnue.h:54-76, `nn_king_bucket`, `nn_feature`; tools/nnuedata.c:332-359, `nd_batch`; tools/train.py:49, 262-296
- **What:** after the drop the net still has rows for 64 squares. 2,352 of its 5,376 rows stand for rim squares and can never be used. They fill 1.2 MB, 27 % of the file, with leftover numbers. The room can go to king squares: 18 tables, one per square of the mirrored king, in place of 7.
- **Why:** on a 6x6 board the king is near everything, so its exact square should matter more. Today b2 and c2 share a table, and so do all of ranks 6 and 7. Every king square has data. Share of views (MEASURED, own side at the top):

  | Rank | file b/g | c/f | d/e |
  |---|---|---|---|
  | 2 | 3.90 % | 12.54 % | 23.61 % |
  | 3 | 4.74 % | 10.66 % | 15.16 % |
  | 4 | 2.93 % | 5.44 % | 6.86 % |
  | 5 | 1.99 % | 3.07 % | 3.08 % |
  | 6 | 1.10 % | 1.57 % | 1.70 % |
  | 7 | 0.34 % | 0.68 % | 0.63 % |
- **Change:** the engine half is in N-01-1.patch. The trainer half is open:
  1. nnuedata.c: a function for the first layer index. Before the drop `nn_feature` as now; after it `3072 + ((nn_king_post(k) * 12 + own) * 36 + nn_inner(sq ^ o))`. The empty number becomes 10,848.
  2. train.py: `INPUTS = 10848`. `shared_row` maps the rows after the drop to 432 shared rows, so `--factor` helps the rare king squares.
  3. `write_net` writes format 2. The export check stays.
- **Design:** `(18 x 12 x 36 -> 256) x 2 -> 16 -> 32 -> 1`, 4 stacks, no countdown rows. 7,776 rows, 2.0M weights in the first layer. The whole file has 5,644,368 bytes with H 256 on both sides. Cost per evaluation: the same 8,736 multiply-adds, but every king move needs a refresh of its own view (about 7 rows in place of 3). Data: the 116M positions of v2 after the drop. A variant without new king tables (7 x 432 rows) has the same scores as today and 3,211,344 bytes, -27 %.
- **Kill test:** train the half after the drop twice, `--phase after --factor --epochs 8`, once with the 7 tables and once with the 18, on the same pack. About 17 min each (ESTIMATE: 116M positions at 0.91M per second). Kill it if the validation loss with 18 is not at least 1 % lower (a guess, see N-109).
- **Evidence:** MEASURED: b2n turned into this shape gives bench 58667 and 0 symtest failures. The price in instructions is +1.6 % on game positions and +4.8 % on full boards, together with the rest of the two-net code. In the sample of 486,949 positions 1,502 of the 7,776 rows never occur, partly because no pawn can stand there, and half of the rows occur at most 124 times. The full v2 has about 240 times as many positions.
- **Checked again:** b2n as 18 tables of 432 rows gives bench 58667, the same nodes on 60 positions and 0 symtest failures. The rim rows after the drop have a root mean square of 3.3 against 44.4 for the inner ones, so the space is really unused. The price is 1.4 % more instructions per node. The trainer part is not written, nothing was trained.
- **Status:** CONFIRMED. Expected gain: small, exact king squares after the drop; Elo unknown
- **Risk:** rare king squares learn less without `--factor`. A wrong index in only one of the two copies would train nonsense: tests/test_nnue.py and tests/test_traindata.py need the new numbering in Python
- **Test:** after the kill test join with the half of b2n before the drop, then the match command of N-107
- **Effort:** trainer and tests 2 h (ESTIMATE). Training 35 min for both runs. Match about 2 h (ESTIMATE, as in N-107)
- **Depends on:** N-102, N-109, N-01-1.patch. Excludes N-128, which needs the rim rows that this one removes. The 432-row form has an engine that works, the 384-row form saves 443,392 bytes more but is not built: take the first one. Dead if the half after the drop of b2n gains nothing in N-102

### N-113: last layers of their own for each of the last four plies

- **Where:** src/nnue.h:78-84 `nn_stack`; src/nnue.c:213 `load`; tools/nnuedata.c:278-283 `group_of`; tools/train.py:49 `STACKS`
- **What:** one copy of the last layers serves countdown 4, 3, 2 and 1. Black always has the last move: at 1 White can save nothing any more, at 2 both sides have one move. Give each ply its own copy.
- **Why:** near the drop the best last layers change quickly, after it they hardly do. Loss x 1000 with the copy in use and with the neighbour's (MEASURED, up to 40,000 positions per row, 20,000 after the drop):

  | Positions | Copy in use | Neighbouring copy | Worse by |
  |---|---|---|---|
  | countdown 9 (copy of 8-5) | 29.85 | 32.63 | 9 % |
  | countdown 6 (copy of 4-1) | 25.46 | 29.26 | 15 % |
  | countdown 5 (copy of 4-1) | 28.82 | 41.54 | 44 % |
  | countdown 4 (copy of 8-5) | 31.89 | 35.69 | 12 % |
  | after the drop, 16 pieces (copy of 11-15) | 13.38 | 13.47 | 1 % |
  | after the drop, 11 pieces (copy of 7-10) | 9.98 | 10.05 | 1 % |

  Countdown 5 (Black to move) suffers much more than 6 (White to move), so the side with the last move matters. The highest loss of the net is at countdown 1 and 2, inside the shared copy. This shows that the copies specialize near the drop, not that the shared one is too small.
- **Change:** N-03-1.patch (`patch -p1`). Stacks 0-2 as now, 3 to 6 for countdown 4, 3, 2, 1, then the four by pieces. Feature set 2. A file of set 1 still loads, with its fourth copy used four times. `train.py run --init` does the same with an old last.pt. The 14 groups of `--calibrate` stay.
- **Design:** `(11 x 768 -> 256) x 2 -> 16 -> 32 -> 1, last layers 11 times`. 2,265,979 weights (now 2,239,624), 4,442,972 bytes (now 4,414,544). Multiply-adds per evaluation: the same (8,192 + 512 + 32). Touched per evaluation: the same (about 148 cache lines of one copy). A search across the drop uses more copies in turn, 9.3 kB each, which fills a small first-level cache. ESTIMATE: 0 to 1 % slower. Data: each new copy has 8,785 weights and sees 1.2 to 1.4 % of the positions, 0.8 to 1 million per round. Rounds 2 and 3 should be enough.
- **Kill test:** N-03-4.patch in an unpatched copy, then `make nnuedata`. It adds tools/phase_probe.py (no PyTorch): from `b2n` it moves only the last layers.
  1. `tar --zstd -xf data/box_2312/data/b3.tar.zst -C data`, then `python3 tools/train.py pack data/b3 data/b3.pack` (about 2 min, ESTIMATE)
  2. `python3 tools/phase_probe.py data/b3.pack nets/b2n_f7bba62ca0b1.nnue --mode shared` (the control), then the same with `--mode heads` (about 2 min each, ESTIMATE from the rate below)

  Compare the column "4-1" after the last epoch. If `heads` is not at least 0.3 below `shared`, drop the idea: that is a third of what `b2n` gained on `b1ft` there.
- **Evidence:** MEASURED in the prototype: `bench` 58667, `perftbench` 14272527 with the present net. With a file of set 2 whose three new copies differ: `symtest 400 1` 0 failures, bench 58644 in the vector and in the plain C build. test_nnue, test_netfile, test_traindata and test_symmetry pass (two adapted). phase_probe: gradients agree with differences to 5e-8, 52,000 to 127,000 positions/s on a busy M5 Pro. Its training loop and the PyTorch part were not run.
- **Checked again:** The swap of the copies came out alike: countdown 5 goes from 27.95 to 41.01 with the neighbour's copy, 6 from 25.29 to 28.68, 9 from 29.24 to 32.33. Tests, symtest and the gradient check pass. Against it: a linear probe finds no gain from own small-layer weights per countdown (-0.005 +/- 0.007 at countdown 4 to 1).
- **Status:** CONFIRMED. Expected gain: probably none, the kill test limit of 0.3 is far above what the probe finds; Elo unknown
- **Risk:** older engines refuse the new file. test_nnue still writes set 1 files only; test_netfile covers set 2.
- **Test:** unpack b2 like b3, `python3 tools/train.py pack data/b2 data/b3 data/b23.pack`, and get the weights with `tar -xzf data/box_2312/final_2312.tgz --strip-components 1 trapdoor-chess/runs/b2n/last.pt`. Then `python3 tools/train.py run data/b23.pack --name b3st --init runs/b2n/last.pt --factor --lr 2e-4 --epochs 4`. The control `b3ft` exists, with the same data and recipe. Both nets in the patched engine: `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4 --a-opt EvalFile=nets/b3st_HASH.nnue --b-opt EvalFile=data/box_2312/b3ft_97f302bccfd3.nnue`
- **Measure later:** N-03-1.patch, `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000` (the machine was busy)
- **Effort:** code done; kill test about 6 min; training 10 to 15 min on the M5 Pro (ESTIMATE, 0.91M positions/s without `--factor`); match up to 42 min
- **Depends on:** none

### N-114: a gain on everything that stands on the rim, one per countdown

- **Where:** src/nnue.c:435 `sums`, :476 `activate`; tools/train.py:303 `half`
- **What:** the first layer adds the rows of the pieces and one row for the countdown. So a rook on a1 adds the same numbers at countdown 16 and at countdown 1, and only the clamp and the last layers can tell the difference. Let each of the 256 neurons scale the rim part of its sum by a number that depends on the countdown: `inner + rim * (1 + gain[countdown])`.
- **Why:** this is the rule of the variant written into the net: only the rim changes its worth as the clock runs. It gives a smooth path from "far" to "last ply" in place of hard phases, all 24 countdowns share the piece rows, and it costs 6,400 weights. The countdown already matters much: at countdown 4 the loss goes from 31.9 to 45.4 with the row of countdown 2, and at 3 from 35.3 to 61.9 with the row of 1 (MEASURED). Against it: a linear probe finds only a small gain (see Checked again).
- **Change:** N-03-3.patch. The engine keeps a second sum, the rim pieces only, next to the full one in every slot and cache entry before the drop. `activate` adds `mulhrs(rim, gain)` (NEON `vqrdmulhq_s16`, AVX2 and AVX-512 `mulhrs`, all rounded the same way). 25 rows of 256 numbers follow the countdown rows in the file (feature set 2). A gain of 0 is the present net, so old files load and `--init` starts from the same function. The loader refuses gains that could overflow 16 bits. The trainer finds the rim pieces from the feature number, so nnuedata.c does not change.
- **Design:** `inner + rim * (1 + g[countdown]) -> 256, x 2 -> 16 -> 32 -> 1, 8 stacks`. 2,246,024 weights, 4,427,344 bytes. Only before the drop (22 % of the evaluations): 512 more multiply-adds and 24 more cache lines to read, and a second update of the kept sums. After the drop: one branch. ESTIMATE: 10 to 20 % more work for an evaluation before the drop, 1 to 3 % fewer nodes per second over a game. Data: what is there, because each row from countdown 18 down trains on 0.3 to 1.3 million positions per round. The rows above take over the ones two plies later, as today.
- **Kill test:** the setup of N-113, then `python3 tools/phase_probe.py data/b3.pack nets/b2n_f7bba62ca0b1.nnue --mode gain` against `--mode shared` (about 3 and 2 min, ESTIMATE). It trains the gains for countdown 8 to 1 with the last layers. If the column "all" (countdown 8-1) is not at least 0.3 below `shared`, drop it. The hurdle is that high because this design costs speed.
- **Evidence:** MEASURED in the prototype: `bench` 58667, `perftbench` 14272527 with the present net. With random gains of up to +-0.27: `symtest 400 1` 0 failures, and bench 62427 in the vector and in the plain C build. test_nnue, test_netfile (adapted: it now compares with a float model that has the gain), test_traindata and test_symmetry pass. The AVX2 and AVX-512 lines were not compiled, and the PyTorch part was not run.
- **Checked again:** The engine part works: same nodes with the net of today, tests and an AVX2 build pass, gradients agree with differences to 1e-9. It costs 3.8 % more instructions per node, 13.2 % before the drop, even with gains of 0. A linear probe gives a gain per countdown 0.050 +/- 0.016 at countdown 4 to 1, most of it at countdown 1 (0.142).
- **Status:** CONFIRMED. Expected gain: small, the probe is well below the limit of 0.3; Elo unknown
- **Risk:** a kept rim sum that is out of date. symtest compares with plain C from scratch and catches it, but only with a net whose gains are not 0, so test_nnue should also write such a file. Run `make test-avx2` before use.
- **Test:** training and match as in N-113 with `--name b3gain`, then a match on the real clock (`--clock 5+0.05`), because a node clock does not see the lost speed
- **Measure later:** N-03-3.patch, `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000`, and the same without `--fens` and `--nodes` for boards before the drop
- **Effort:** code done but for one test; kill test 5 min more; training 10 to 20 min (ESTIMATE, two sums per colour); matches up to 42 min and, at 0.8 games/s, about 3.5 h for 5,000 pairs
- **Depends on:** none. Do not train it in the same run as N-113

### N-115: at countdown 1 the net should also see the board without its rim

- **Where:** src/nnue.c:669-683, `eval_h`; src/nnue.c:623-649, `small_layers`
- **What:** at countdown 1 the floor falls after this move. The net has a good half for the board after the drop, but does not ask it. Give the last layers a second input: the first-layer output of that half on the board with its rim pieces taken off.
- **Why:** MEASURED on held-back positions, 1,000 random ReLU units per countdown on top of `b2n`:

  | Loss x 1000 that goes away | countdown 1 | 2 | 3 | 4 |
  |---|---|---|---|---|
  | loss of `b2n` | 38.110 | 38.088 | 34.902 | 31.854 |
  | its own 16 small-layer inputs, rim pieces | +0.075 +/- 0.028 | +0.069 +/- 0.025 | +0.044 +/- 0.016 | +0.040 +/- 0.015 |
  | that and a second net (`v12k200`) | +0.327 +/- 0.081 | +0.319 +/- 0.068 | +0.239 +/- 0.070 | +0.183 +/- 0.035 |
  | that and the dropped board, no second net | +1.443 +/- 0.153 | +0.428 +/- 0.073 | +0.175 +/- 0.047 | +0.136 +/- 0.027 |
  | dropped board minus second net | +1.116 +/- 0.172 | +0.109 +/- 0.080 | -0.064 +/- 0.071 | -0.047 +/- 0.031 |

  Any second net helps a little, so only countdown 1 counts. There the last training round (b1ft to b2n) brought 0.87.
- **Change:** N-05-2.patch has the engine part: `dropped_view` builds the board, moves a rim king one step inwards, puts White first and takes the sums from `st->cache`, which the positions after the drop use too. Its weights `w1_drop` are all 0 there. Open: the loader reads them, and countdown 1 gets last layers of its own.
- **Design:**

  ```
  countdown 1:  (board, 4 buckets -> 256) x 2 ----+
                                                  +-> 16 -> 32 -> 1   (new, 16,977 weights and biases)
                (board without rim -> 256) x 2 ---+
  all others:   as now, bit for bit
  ```
  File: 4,414,544 + 17,668 = 4,432,212 bytes. Per evaluation at countdown 1 (counted, ESTIMATE): 16,384 multiply-adds in the first small layer in place of 8,192, 256 cache lines of weights in place of 128, and 8 lines per first-layer row that changes.
  - nnue.h: feature set 2 = feature set 1 and the extra block at the end. Files with set 1 still load.
  - nnue.c: `load`, and `nnue_eval_ref` with the same view.
  - nnuedata.c: `nd_batch` also gives the two index lists of the dropped board.
  - train.py: a mode that freezes everything and trains only the new block, on samples with countdown 1.
  - Data: what exists. 1.2 % of the packed positions have countdown 1, about 1.6M in rounds 2 and 3.
- **Kill test:** the cheapest one is done and the idea survived it: `python3 tools/netprobe.py nets/b2n_f7bba62ca0b1.nnue nets/v12k200_df2c80e038b1.nnue data/b3/*.tdd` with 1,577 shards, 88 s. Next: train the new block alone. 1.6M positions, 30 epochs, about 1 min of computing at 0.91M positions per second (ESTIMATE, docs/plan_m6.md). Kill it if the held-back loss at countdown 1 does not fall by 1.1, from 38.1 to 37.0.
- **Evidence:** the table is MEASURED. Price with weights of 0, so the search is the same: bench 58667, same moves and node counts on 60 game positions, tests/test_nnue.py passes. Instructions -0.01 % on the 60 positions at 50,000 nodes, +2.24 % in one search from countdown 7 (MEASURED).
- **Checked again:** Ran the probe with other shards: at countdown 1 the dropped board takes 1.215 +/- 0.163 off the loss, a second net only 0.271, difference +0.944 +/- 0.159; at countdown 3 and 4 the difference is negative. The engine part keeps bench 58667 and adds no instructions over 60 positions. Not trained.
- **Status:** CONFIRMED. Expected gain: real but only at countdown 1, which is 1.2 % of the positions; Elo unknown
- **Risk:** `DropLeaf` 1, a full ply in place of quiescence at countdown 1, showed no gain in its screen (-0.99 +/- 1.06, docs/results.md). It also looked past the drop from there. A wrong view is caught by symtest against `nnue_eval_ref`.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 10000 --go "go nodes 50000" --workers 0 --a-opt EvalFile=nets/NEW.nnue --b-opt EvalFile=nets/b2n_f7bba62ca0b1.nnue`. In tests/test_nnue.py: a random net with the extra block
- **Effort:** code 3 to 4 h (ESTIMATE), training a few minutes, match about 50 min (ESTIMATE, 5 min per 1,000 pairs, docs/plan_m6.md)
- **Depends on:** none

### N-116: the net also says how far it may be wrong, and the margins follow

- **Where:** src/search.c:250-260 margins, 1272-1274 RFP, 1366-1367 futility; src/nnue.c:642 `small_layers`
- **What:** RFP and futility use one margin per depth in every phase. The error of the net is about four times as large just before the drop as in the opening. Step A: a fixed table per stack. Step B: a second output of the net for the expected error.
- **Why:** a fixed margin is too wide in the opening and too narrow at countdown 4 to 2. I-08 of docs/hunt.md moved all margins together, this moves them apart.
- **Change:** step A is N-10-2.patch, option `MarginNet` (percent, 0 = off, 100 = the margins follow the table in full). Step B: a vector `w4[32]`, `b4` per stack, read from the same 32 numbers as `w3`; the kept score table must store the result too (as in N-10-1.patch), and `phase_margin` uses it, limited to 50 to 200 %.
- **Design:** step B:
  ```
  ... -> 16 -> 32 --+--> score
                    +--> expected |search - score|      8 x 33 new weights
  ```
  264 weights, 544 bytes, so a file of about 4,415,088 bytes. 32 more multiply-adds per evaluation (8,736 now) and one or two cache lines (ESTIMATE, counted). nnue.h: feature set stays, `reserved` in the header marks the extra output. nnuedata.c: nothing, a sample has the search score. train.py: freeze the net, fit only `w4`, `b4` to |score of the record - net|. The data that exist are enough.
- **Kill test:** The match of step A decides step A only. The evidence says that the stack alone knows nothing and the 16 features know 28 %, so a loss of step A does not speak against step B. Step B has its own cheap test: fit `w4` and `b4` on the records of round 3 with everything else frozen, a few minutes, and count on held-out records how often RFP and futility at the margin of today would be wrong with and without it. No difference kills step B.
- **Evidence:** MEASURED in 200 searches of 50,000 nodes, depth 3 and more: mean distance between search and corrected static eval, clipped at 300 cp:

  | countdown 24-17 | 16-9 | 8-5 | 4-1 | after, over 15 pieces | 11-15 | 7-10 | under 7 |
  |---|---|---|---|---|---|---|---|
  | 36 | 56 | 90 | 150 | 90 | 99 | 105 | 75 |

  Weights learnt on half of the searches and checked on the other half know 28.3 % of the variance of that distance from the 16 features, 10.1 % from stack and size of the score. The stack alone knew nothing there (-6.5 %): the spread between searches is larger than between phases. That speaks for step B and against step A. Screen: `MarginNet=100` +0.66 +/- 0.82, 50 -0.26 +/- 0.85. Option off: bench 58667, perftbench 14272527. On: 0 symtest failures, also on sanitize.
- **Checked again:** `MarginNet=100` works: bench 50735, 0 symtest failures, bench 58667 when off. The error by phase came out alike, mean distance between search and net clipped at 300 cp: 53 at countdown 24-17, 75, 118, 176 at 4-1, and 76 to 126 after the drop. The finding's own numbers speak against step A: the phase alone predicts nothing.
- **Status:** CONFIRMED. Step A: probably no gain. Step B: open; Elo unknown
- **Risk:** the sample holds only nodes that taught the correction history, so the true errors are smaller. Wider margins near the drop cost nodes. `PruneGuardCD=2`, which stops this pruning at countdown 2, was REJECTED twice, a hint that caution there does not pay
- **Test:** the node-clock command of N-117 with `--a-opt MarginNet=100`, then 50. tests/test_options.py with the new option
- **Effort:** step A done, match up to 42 min per value. Step B 3 h of code, a few minutes of training (ESTIMATE)
- **Depends on:** the table belongs to b2n. A new net needs a new one. Not together with a change of MarginPct

### N-117: `NetCorr`, a correction learnt during the search on the net's own features

- **Where:** src/search.c:478-486 `corrected`, 1562-1584; src/nnue.c:642-701
- **What:** the correction history knows a position by its pawns only. The 16 outputs of the first small layer describe it much better, and they are computed anyway. 17 weights per stack, moved a little after every search of a node, turn them into a second correction.
- **Why:** it carries what the search learns over to positions with other pawns. `CorrPiece` and `CorrCont` (NULL in M10) added more buckets. This one generalizes and needs no bucket, which is the new reason.
- **Change:** N-10-1.patch, option `NetCorr` (the cap in cp, 0 = off). The table of kept scores also keeps the 16 features, because a hit skips the net. An entry grows from 8 to 32 bytes.
- **Design:**

  ```
  first small layer, 16 outputs (0..127) --+--> 32 -> 1 -> score        (as now)
                                           +--> 16 weights + 1, per stack and thread -> +-cap
  after a node: w += (error - w*f) * f * rate(depth) / (|f|^2 + 127^2)
  ```
  8 x 17 weights of 32 bits per thread, 544 bytes, not in the net file. 17 multiply-adds per static eval and 2 cache lines. The table of kept scores goes from 2 to 8 MB. No change in tools/nnuedata.c, tools/train.py or the file format, no data, no training.
- **Kill test:** done in part. The replay below could have killed it and did not. The screen gives no gain, but could not see a small one. What is left is the match: kill it at a NULL.
- **Evidence:** MEASURED. All 217,031 updates from depth 3 in 200 searches of 50,000 nodes, replayed. How much of the squared distance between search and static eval is left (clipped at 300 cp), each predictor using only earlier updates:

  | Predictor | all updates | positions met for the first time |
  |---|---|---|
  | CorrHist, cap 64, as now | 0.742 | 0.820 |
  | CorrHist, cap 200 | 0.637 | 0.749 |
  | the 16 features alone, cap 64 | 0.716 | 0.740 |
  | CorrHist + one number per stack, 64 each (control) | 0.690 | 0.743 |
  | CorrHist + features, 64 each (measured with the 32 of the next layer) | 0.563 | 0.632 |
  | features of another position (control) | 0.906 | 0.885 |

  A first replay on 60 other searches gave the same order. The screen, cap 64: +0.51 +/- 0.89 and -0.12 +/- 0.93, together +0.20 +/- 0.64. Cap 32: +0.30 +/- 0.79. Cap 128: -1.23 +/- 0.92. Without quiescence: +0.47 +/- 0.79. So a much better prediction gave no visible gain. Option off: bench 58667, perftbench 14272527, tests/test_nnue.py and test_bench.py pass. Option on: `symtest 500 1` 0 failures, 60 games on sanitize too. Instructions per node on tests/fixtures/speed_fens.txt: +2.2 % off, +4.2 % on. That is not speed.
- **Checked again:** `NetCorr=64` works: bench 54948, 0 symtest failures, tests/test_nnue.py passes, bench 58667 when off and 2.1 % more instructions per node. The replay of the predictors was read, not run again. The finding's own screen shows no gain (+0.20 +/- 0.64), and two other extra corrections were NULL.
- **Status:** CONFIRMED. Expected gain: near zero by its own screen; Elo unknown
- **Risk:** the updates are a biased sample, only nodes whose bound contradicts the static eval teach. The margins were tuned with today's correction. The search depends more on what it did before
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --pairs 10000 --sprt 0 4 --a-opt NetCorr=64`. If it passes, a real clock (`--clock 5+0.05`), because the node clock hides its cost
- **Measure later:** N-10-1.patch, `python3 tools/speed.py OLD NEW --rounds 12 --opt Hash=64 --fens tests/fixtures/speed_fens.txt --nodes 50000` (option off, same bench)
- **Effort:** code done, 20 min for tests/test_options.py and test_threads.py. Match up to 42 min (docs/hunt.md)
- **Depends on:** touches the lines of I-112 (the cap). Test one after the other

### N-118: label the old 212M positions again with the new net, for nets that start from zero

- **Where:** data/v1 and data/v2; docs/box.md, "More data alone may not help"; new tools/relabel.c
- **What:** the scores in v1 come from the hand-written eval and those in v2 from the first net. The v1 scores are now clearly worse than the static score of b2n without any search, those of v2 are no better than it. A new search makes the positions as good as new games.
- **Why:** 300 positions per set, distance to the deep search:

  | Set | Net b2n alone | Stored score | New search, 10,000 nodes, warm hash |
  |---|---|---|---|
  | v1 | 11.07 +/- 1.73 | 22.26 +/- 2.06 | 3.93 +/- 1.03 |
  | v2 | 9.58 +/- 1.58 | 11.41 +/- 1.33 | 2.73 +/- 0.48 |
  | round 1 | 10.78 +/- 1.61 | 7.51 +/- 0.77 | 2.71 +/- 0.45 |
  | round 2 | 12.30 +/- 2.09 | 4.17 +/- 0.60 | 2.62 +/- 0.39 |

  This also puts a question mark on an old conclusion. v1 and v2 together were no better than v2 alone, and the docs read that as "more data may not help". But the v1 scores were the worst labels of all, so that match did not test clean data.
  The use is in new shapes. Another feature set or width cannot start from the weights of b2n. The one net from zero on a single round, b1sc, got +16.52 +/- 7.11 against v12k200, and b1ft, which started from old weights, +38.72 +/- 7.31. A new shape needs many good positions, or it loses for the wrong reason.
- **Change:** N-09-1.patch, `build/relabel games IN OUT NODES`. It searches the positions the packer uses, in game order, with one hash table per game, and writes the new score, depth and move with the old result. The warm table matters: the same 10,000 nodes from an empty table give 4.09 on v2 in place of 2.73.
- **Design:** any shape. For the current one nothing changes in size (4,414,544 bytes), cost, src/ or tools/train.py. Commands: `mkdir data/r2` and `ls data/v2 | grep '^shard.*tdd$' | xargs -P $(($(sysctl -n hw.ncpu)-1)) -I{} build/relabel games data/v2/{} data/r2/{} 10000`, then `train.py pack data/r2 data/b1 data/b2 data/b3 data/all.pack`. ESTIMATE for v2: 172M searches (its pack counts), 11.8 h at the 4,060 per second of docs/design.md, or 3.6 h at the 13,400 per second of the rented box. 89 % of the searches become samples (2,005 of 2,265, MEASURED on 40 games); in new games about 72 % do (round 3 counts).
- **Kill test:** no relabeling needed. Is one net from zero already good enough with the three rounds of the box, 208M positions?
  1. unpack the three archives of data/box_2312/data (about 13 GB, ESTIMATE), then `python3 tools/train.py pack data/b1 data/b2 data/b3 data/b123.pack && python3 tools/train.py pack data/b3 data/b3.pack`, 1 to 4 min (ESTIMATE)
  2. `python3 tools/train.py run data/b123.pack --name b123sc --factor --epochs 8`, about 31 min (ESTIMATE, 0.91M positions per second)
  3. `python3 tools/train.py compare data/b3.pack --results data/box_2312/b3ft_97f302bccfd3.nnue nets/b123sc_HASH.nnue` (needs N-08-2.patch)

  Dead if b123sc is within 0.3 of b3ft: then new shapes can start from zero on the data that is there. In N-101 the gap between b1sc and b1ft is 1.3.
- **Evidence:** MEASURED: the table and the counts.
- **Checked again:** `relabel games` works. 200 positions per set, distance to a 400,000-node search: v1 net alone 14.84 +/- 6.27, stored score 19.67 +/- 4.18, new search 3.50; v2 7.64, 10.23 and 2.97; round 2 12.59, 5.40 and 4.61. So the old scores are no better than the net alone, and a new search is much better. That v1 is clearly worse than the net was not visible in this small sample.
- **Status:** CONFIRMED. Only for nets that start from zero; hours of computing, Elo unknown
- **Risk:** the judge has the same net as the new labels, so the last column looks better than it is, and the stored scores look worse. The results in v1 and v2 belong to weaker players, so give them little weight (`--reach 0.95 --far 0.95`). The new files cannot be replayed as games
- **Test:** after training, the match command of N-104 with the new net. For `make test`: `relabel games` on a small file gives the same position, result and game number for every record, and the same file twice
- **Effort:** code done; kill test about 35 min; relabeling of v2 11.8 h on the M5 Pro
- **Depends on:** N-101 for the kill test. Useful for every finding that changes the shape of the net (N-107, N-112, N-105, N-113)

### N-119: teach the net to rank quiet moves after the drop

- **Where:** tools/nnuedata.c:42-50 `Sample`, 152-229 `nd_pack`, 332-359 `nd_batch`; tools/train.py:468-470 `loss_of`
- **What:** every training record holds the move that the search chose, and the trainer throws it away. Add a second loss: after the drop, the position after the played move must score better for the mover than the one after another quiet move. Shogi programs have trained this way.
- **Why:** before the drop the static eval after each quiet move ranks moves well. After it, it does no better than a table that only knows piece, square and phase. More rounds did not change this: `b2n` is stronger than `v12k200` (+38.72 and +12.86 Elo in two steps) and ranks no better after the drop.
- **Change:** engine: nothing.
  1. nnuedata.c: `Sample` grows to 40 bytes with `uint16_t move, other`. For records with countdown 0, `nd_pack` unpacks the position (`rec_unpack`) and picks `other` among the `gen_quiet` moves, with the position key as the random number, and skips moves that lose material or give check. For all other records both are 0. Raise `PACK_FORMAT`.
  2. `nd_batch` also fills the inputs of the two children: one piece moved, the other side to move, king bucket computed again. No positions with a promotion in place.
  3. train.py: `--rank L` (default 0). `loss = mse + L * softplus((v_played - v_other) * 400 / 50).mean()`, where v is the net output for a child, so the opponent's view. L = 0.002 and the 50 cp are guesses.
- **Design:**

  ```
  same net: (11 x 768 -> 256) x 2 -> 16 -> 32 -> 1, 8 stacks
  training only: position -> v;  child(played) -> v1, child(other) -> v2;  v1 < v2
  ```
  Same weights, 4,414,544 bytes, same cost per evaluation, feature set 1. No change in src/nnue.h and src/nnue.c. Data: all data sets that exist, packed again.
- **Kill test:** with N-10-3.patch and `--init` from a net file (N-109): `python3 tools/train.py run data/b3.pack --name rank0 --init nets/b2n_f7bba62ca0b1.nnue --lr 2e-4 --epochs 2 --limit 20000000`, then the same with `--name rank1 --rank 0.002`. About 1 and 2 to 3 min (ESTIMATE). Then `build/moveprobe data/b3 0 50 50 80 NET` for both nets. A table of counted moves added to the score of b2n, without any training, already ranks the played move first in 25.6 % and 27.1 % of the positions (more than 10 pieces, at most 10). So the new net must beat that by more than the margin of the sample, or the table is the cheaper way. Kill it too if `compare --results` (N-101) is worse than for rank0.
- **Evidence:** MEASURED with that command on 38,168 positions of round 3 (106 shards of it, numbered anew). How often the played quiet move comes first, in percent:

  | Ranked by | countdown 24-13 | 12-6 | 5-1 | after, more than 10 pieces | after, at most 10 |
  |---|---|---|---|---|---|
  | chance | 3.6 | 3.5 | 2.6 | 8.1 | 11.8 |
  | table of piece, square, attacked | 26.4 | 21.6 | 39.4 | 21.5 | 23.9 |
  | v1k200 after the move | 34.1 | 33.2 | 45.2 | 17.0 | 20.1 |
  | v12k200 after the move | 42.9 | 39.8 | 51.0 | 19.8 | 22.4 |
  | b2n after the move | 44.3 | 40.4 | 49.6 | 20.2 | 22.2 |

  The room above: on data/v2 a new search of 10,000 nodes with b2n finds the recorded quiet move in 48.0 and 46.8 % of 527 and 476 positions after the drop. Before it the rate is 45.4 % for countdown 20-13 and 45.2 % for 12-6, so there the net is almost at the limit.
- **Checked again:** Ran `moveprobe`: after the drop b2n ranks the played quiet move first in 20.4 and 21.6 % of the positions, a plain table in 21.7 and 22.8 %, v12k200 in 19.6 and 22.5 %. The training part is not built. The net plus the table already reaches 25.6 and 27.1 %, so a limit below that proves little.
- **Status:** PLAUSIBLE. Expected gain: unclear, better ranking did not mean a stronger net so far; Elo unknown
- **Risk:** the rate may stay low because many moves after the drop are equally good. Then the loss teaches noise and spoils the score. The rate is no measure of strength, as v12k200 and b2n show. A net that ranks moves can also shift its centipawn scale, on which the margins depend
- **Test:** in tests/test_traindata.py the children computed a second time in Python. Then `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --pairs 10000 --sprt 0 4 --a-opt EvalFile=nets/RANK.nnue --b-opt EvalFile=nets/RANK0.nnue`, both trained in full
- **Effort:** code 3 h, two full trainings of 6 epochs about 8 and 20 min on 70M positions, match up to 42 min (all ESTIMATE)
- **Depends on:** N-109 for `--init` from a .nnue file

### N-120: why the net of I-01 lost, and the same test without training

- **Where:** tools/nnuedata.c:356-357, `nd_batch`; src/nnue.c:665 (last lines of `small_layers`); new tools/rescale.py
- **What:** `--calibrate` changed the size of the centipawns and taught the net nothing. The size can be set in a finished net by multiplying the last layer of each stack.
- **Why:** three measurements explain the lost match of v12cal (-1.53 +/- 2.60):
  1. With a free K per group v12cal is slightly worse than v12k200 (+0.23 +/- 0.09, N-101). With one K for everything it looks much better (52.07 against 54.83 on round 3 games). So all of its lower loss was scale.
  2. The search got the better scale between phases and did not win with it.
  3. The fault that I-01 found is shrinking by itself before the drop, because the result share pulls the scores up in every round. K that fits the results of each data set:

  | Positions | v2 | Round 1 | Round 2 | Round 3 |
  |---|---|---|---|---|
  | countdown 16-9 | 106 | 106 | 120 | 131 |
  | countdown 4-1 | 97 | 97 | 120 | 144 |
  | 16-20 pieces | 103 | 109 | 135 | 158 |
  | 9-10 pieces | 173 | 195 | 234 | 249 |
  | 4 pieces | 639 | 745 | 679 | 841 |

  The other side of this: a centipawn becomes smaller with every net, and the pruning margins stay (I-105 of this audit asked about that and is refuted).
- **Change:** N-08-3.patch adds tools/rescale.py (`NET OUT F0 ... F7`). Do not train with `--calibrate` again. After each new net, compare its K per group with the net before, and scale it back if a match should compare knowledge only.
- **Design:** the same layers, weights, size and cost. No change in src/, tools/nnuedata.c or tools/train.py. No data needed.
- **Kill test:** `python3 tools/rescale.py nets/b2n_f7bba62ca0b1.nnue nets/b2n_flat.nnue 1 1 1 1 1 0.8 0.6 0.45` (seconds), then the match under Test. After ACCEPT H0 or a NULL one scale for all phases is closed for the margins of today. I-01 in docs/hunt.md also asks for a match with a fitted `MarginPct`; that one stays open, but it can use this file too, so no training is needed for it.
- **Evidence:** MEASURED. The scaled b2n gives F times the old score (mean difference 0.2 cp, largest 1.4, over 67,282 positions). Its error with one K falls from 50.32 to 48.70; 48.35 is the value with a free K per group. The engine loads it.
- **Checked again:** The rescaled b2n gives the wanted scores (mean difference 0.21 cp, largest 1.4). With one K the error falls from 45.82 to 43.30, while v12cal with a free K per group is no better than v12k200 (+0.20 +/- 0.17) and with one K much better (46.97 against 51.56). K per group rises from round to round as claimed.
- **Status:** CONFIRMED. A free test of an old open question; Elo unknown, probably near zero
- **Risk:** in small endings the margins become wider in relation to the scores, so more is pruned there. `UCI_ShowWDL` and `--stop-decided` count in centipawns and would need new numbers
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --pairs 10000 --a-opt EvalFile=nets/b2n_flat.nnue --b-opt EvalFile=nets/b2n_f7bba62ca0b1.nnue`
- **Effort:** code done; match up to 42 min (ESTIMATE, rate of docs/hunt.md)
- **Depends on:** none. Not together with a change of MarginPct

### N-121: `--init` hands down dead outputs: five nets of one line have the same three

- **Where:** tools/train.py `cmd_run`, the `--init` block; `build_model`, `forward`
- **What:** output 15 of the first small layer is on in 0.0 % of the positions of stack 0, in 0.15 % of stack 4 and in 0.26 % of stack 5. An output that is off gets no gradient. `b1ft`, `b2n`, `b3ft` and `b3n` all go back to `v12k200` through `--init`, so it stays dead.
- **Why:** stacks 0, 4 and 5 score 42 % of these positions with 15 useful outputs in place of 16. Held at its mean, output 15 changes the loss (x 1000) of those stacks by 0.00, 0.00 and 0.03; most other outputs cost 0.2 to 2.7. It cannot repair itself while the nets are trained with `--init`.
- **Change:** N-06-1.patch, `train.py run --init ... --revive`. It counts on up to 500,000 training positions how often each output is on. One that is on in under 1 % gets a fresh random row, bias 0.2 and zeros in the 32 places of the second layer that read it. The score stays, and the zeros can learn at once.
- **Design:** the same net: 2,239,624 weights, 4,414,544 bytes, the same cost per evaluation. No change in src/nnue.h, src/nnue.c or tools/nnuedata.c. Data: the next round as planned.
- **Kill test:** steps 1 to 3 of N-108, then
  `python3 tools/train.py run data/b3.pack --name b3rev --init runs/b2n/last.pt --factor --lr 2e-4 --epochs 6 --revive`
  and the control twice, without `--revive`, as `--name b3c1 --seed 1` and `--name b3c2 --seed 2`. About 8 min each on the M5 Pro (ESTIMATE, 0.91M positions/s without `--factor`). Kill it if b3rev is not below both controls in the last validation loss.
- **Evidence:** MEASURED, outputs that are on in at most 1.5 % of the positions of their stack, written (stack, output):

  | Net | Dead |
  |---|---|
  | `v12k200`, `b1ft`, `b2n`, `b3ft`, `b3n` | (0,15) (4,15) (5,15) in all five |
  | `b1sc`, from zero on round 1 | (4,15) |
  | `v2k200`, from zero | (0,15) (2,15) (5,9) |
  | `v12fac`, from zero | (0,15) (4,7) (5,1) |

  The patch function on the weights of `b2n` finds exactly these three. Written to a file, 504 of 558,550 scores change (0.09 %, the largest by 991 cp), because outputs 15 of stacks 4 and 5 are on now and then. With a limit of 0.1 % it finds only (0,15), and no score changes. A second call finds nothing. The PyTorch part was read, not run.
- **Checked again:** Counted the outputs of 11 nets on 60,000 held-out positions: (0,15), (4,15) and (5,15) are on in 0.0, 0.11 to 0.34 and 0.23 to 0.28 % for b1ft, b2n, b3ft and b3n, and all go back to v12k200. The option `--revive` is there and the file compiles; the training was not run.
- **Status:** CONFIRMED. Expected gain: very small, one of 16 outputs in three stacks; Elo unknown
- **Risk:** the few positions where the output was on score differently until the training repairs them. An old run still resumes, because the recipe has the new key only with the flag.
- **Test:** `make test`: a random net with one bias `b1` at -100 must give exactly that pair, and the same scores after the call. Then the match of the round with this net against the one it starts from.
- **Effort:** code done, test 20 min, no extra training time in a normal round
- **Depends on:** none. It can go into the next round together with another change, if a control without it runs too

### N-122: train with a loss exponent above 2

- **Where:** tools/train.py:468-470 loss_of
- **What:** The trainer uses the squared error of the win rate. The Stockfish trainer's documentation says the exponent can be above 2 and names 2.6 as one that worked: it trades average accuracy for accuracy where predictions are close (https://github.com/official-stockfish/nnue-pytorch/blob/master/docs/nnue.md).
- **Why:** It costs one training run and one match, with no new data and no engine change. No earlier run here varied it (docs/results.md, plan_m6.md).
- **Change:** `I-10-2.patch`: `train.py run --power 2.5` uses `abs(diff) ** power`; default 2.0, stored in the recipe so `--resume` still accepts old runs.
- **Kill test:** Before the match: train on the pack of round 3 with the recipe of b3n and `--power 2.5`, about 8 min (ESTIMATE), and compare with b3n by `--results` (N-101), because the losses of two exponents cannot be compared. Dead if it is worse than b3n by more than the margin.
- **Evidence:** Read, not run: PyTorch is not installed. `python3 -m py_compile tools/train.py` passes (MEASURED).
- **Checked again:** The patch applies, the file compiles and `--power` shows in the help. Read: the exponent is used in the loss only and kept in the recipe. No run is possible here without PyTorch, and nothing in the docs shows that it was tried.
- **Status:** PLAUSIBLE. Cheap to try; Elo unknown
- **Risk:** The validation loss of different exponents cannot be compared; `compare --power 2` gives the common scale. No engine test is affected.
- **Test:** Train the control and the new net from the same pack and settings as `b2n`, changing only `--power 2.5`, for example `python3 tools/train.py run PACK --name p25 --init nets/CONTROL/best.pt --factor --lr 2e-4 --epochs 6 --power 2.5` (PACK and the start run as for b2n), then `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 5000 --clock 5+0.05 --workers $(($(sysctl -n hw.ncpu)/2)) --sprt 0 4 --a-opt EvalFile=nets/p25_HASH.nnue --b-opt EvalFile=nets/p20_HASH.nnue` (p20 is the control, trained with `--name p20` and no `--power`), pass ACCEPT H1.
- **Effort:** done as a patch; training about 1 h (ESTIMATE from 56 to 78 min for the M6 nets on the Mac); match up to about 2 h on an idle Mac (ESTIMATE)
- **Depends on:** none; one change per net

### N-123: a policy head: not for move ordering, at most for reductions

- **Where:** src/search.c:862-887 `score_quiets`, 1468-1494 reductions
- **What:** a policy head would give every quiet move a prior from the first-layer sums. For ordering, the best possible head was measured and is worth little. As a guide for late move reductions a counted table is the cheap first step.
- **Why:** the first quiet move that is not the hash move already makes 70 % of the quiet cutoffs. So order has little left to give. Reductions act on every late move.
- **Change:** N-10-4.patch: src/move_table.h (9,600 numbers counted from 3.0M moves, 19 KB) and the option `TableLMR` (0 = off, 1500 = a move played 4.5 times less often than the average is reduced a ply more, 4.5 times more often a ply less). N-10-3.patch has the tool that counts and checks (tools/moveprobe.c). The head itself only if the table wins.
- **Design:** the head, if ever:
  ```
  first-layer output, 512 -> 32 --dot--> one row of 32 per (piece, to) + one per (piece, from)
  ```
  Per phase 16,384 + 768 x 32 weights of 8 bits, for both phases 82 KB. Per node that asks: about 16,400 multiply-adds and 256 cache lines, then 64 multiply-adds and 1 line per move (ESTIMATE, counted). That is nearly two evaluations, so only from depth 3 on. nnue.h and nnue.c: a second block in the file and `nnue_policy`. nnuedata.c: the played move in the sample (as N-119). train.py: first layer frozen, cross-entropy over the legal quiet moves. Data exist.
- **Kill test:** done for ordering. A first search to depth 11 noted the best quiet move of its nodes, a second one from an empty hash table put it first. For reductions: the match of the table.
- **Evidence:** MEASURED, 100 positions to depth 11, tree size against the unmodified engine (geometric mean):

  | Order of the quiet moves | nodes | first move cuts |
  |---|---|---|
  | as now | 1 | 70.3 % |
  | the noted best move first, known in 19 % of the nodes | 0.926 +/- 0.035 | 75.8 % |
  | the same, used in half of them | 0.971 +/- 0.030 | 73.7 % |
  | the table added to the history (weight 1000 / 3000) | 1.047 +/- 0.038 / 1.036 +/- 0.038 | 70.7 / 70.0 % |

  So even a head that is always right saves about 7 % of the nodes where it could be tested, and a real one is right in a quarter to a half of the cases. The table ranks the played move first in 23.9 % of positions of round 3 (chance 8.0 %). Screen of `TableLMR=1500`: +0.95 +/- 0.78 and +0.09 +/- 0.76, together +0.52 +/- 0.54. Option off: bench 58667, perftbench 14272527. On: 0 symtest failures, also on sanitize.
- **Checked again:** `TableLMR=1500` works: bench 67530, 0 symtest failures, bench 58667 when off. The table ranks the played quiet move first in 22.8 % of 19,577 positions, chance 8.1 %, which fits the claim. The limit for a perfect order (about 7 % fewer nodes) was read, not run again.
- **Status:** CONFIRMED. A good reason not to build a policy head; the table itself +0.52 +/- 0.54 in the screen, Elo unknown
- **Risk:** the noted moves cover only nodes that both searches meet, so the limit is not exact. Noting and using the moves within one search gave 1.001 +/- 0.033. `LMRHist` uses the history for the same purpose already, and `LMRStat`, which adds two more tables, was NULL twice
- **Test:** the node-clock command of N-117 with `--a-opt TableLMR=1500`
- **Effort:** code done, match up to 42 min. The head would take a day (ESTIMATE)
- **Depends on:** none

### N-124: a few "state rows", added like the countdown: rescue count before the drop, hanging pieces and mobility after it

- **Where:** src/nnue.c:669 `eval_h`, src/nnue.h:79 `nn_stack`, tools/nnuedata.c:332 `nd_batch`, tools/train.py:257 `build_model`
- **What:** the facts of N-111 that `b2n` lacks fit into 2 or 3 numbers per side. Each number picks one row, and the rows are added when the net is asked, as the countdown row is now.
- **Why:** "how many moves do I need, and what falls" is a count over the rim with blocked lines and a sorting by value. It is also the one block whose value grows after a one-ply search.
- **Change:** N-04-2.patch has the engine part: feature set 2, `nn_state_rows`, the loader, both evaluations and tools/add_states.py. Still to do for training:
  1. nnuedata.c, `nd_batch`: build a `Pos` as `nd_eval` does, but with `pos_worth` pieces after the drop. Call `nn_state_rows`, add `nn_state_base`, and write 6 row numbers per half; unused places get 960.
  2. train.py: a parameter `state` of 961 x H that starts at zero, the last row fixed at zero. Its rows are added to `row` in `half()`, rounded with `steps(.., QA)` and clipped with `FT_CLIP`. `write_net` writes it after `count` with feature set 2. `--init` accepts a run without `state`. A new key in the recipe.
  3. test_nnue.py: its own copy of the row numbers, and one net with random rows.
- **Design:** per side before the drop: (king inside, or its spare moves 0 / 1 / 2+) x spare moves of the whole rescue (-4 to 4) x 4 countdown groups = 144 rows, and (best piece that falls) x (how many) x 4 = 96. After it: (best hanging piece) x (1, 2, 3+) x 4 = 72, safe mobility / 2 x 4 = 96, free king squares x (enemy has a rook or queen) x 4 = 72. That is 240 per side, times own / enemy, times two phases: 960 rows. New weights: 960 x 256 = 245,760, or 491,520 bytes. File: 4,906,064 bytes. Cost per evaluation (ESTIMATE, counted from the code): 3,584 more 16-bit additions, against 8,192 multiply-adds in the first small layer, and 64 to 96 cache lines of 64 bytes. On top slider lookups: after the drop for every slider, before it for those on the rim.
- **Kill test:** two steps.
  1. Speed, 3 min on an idle machine: the command under "Measure later". The rows are zero there, so the search is the same. More than 5 % slower after the drop kills the rows for that phase.
  2. Train only the 960 rows on round 3 with the rest of `b2n` frozen (`requires_grad = False` on all other parameters), 2 epochs. Then the same with the rows of another random position of the same stack. About 10 min for both, ESTIMATE from 0.91M positions per second and 69.9M positions. Less than 1 % lower validation loss than the shuffled run, in both phases, kills it.
- **Evidence:** MEASURED: exactly these rows remove 0.2 % of the error before the drop and 0.8 % after it on the static score (0.036 +/- 0.007 of 15.233 and 0.067 +/- 0.008 of 8.857), and 0.6 and 0.4 % after a depth 1 search. In a fresh copy with the patch: bench 58667, perftbench 14272527. With `b2n` plus zero rows built in: bench 58667. With random rows `symtest 300 1`: 0 failures over 33,894 positions, and over 4,748 in the sanitize build. test_nnue.py and test_traindata.py pass.
- **Checked again:** The engine part works: with rows of zero the same bench and nodes, with random rows `symtest 300 1` has 0 failures. But it costs 27.1 % more instructions per node on 60 game positions, 31.2 % before the drop and 25.3 % after it. The probe promises 0.2 to 0.8 % less error.
- **Status:** CONFIRMED. Expected to fail its own speed limit of 5 %; Elo unknown
- **Risk:** Slower than it is worth, and this is likely. MEASURED: with rows of zero and the same nodes the engine needs 27.1 % more instructions per node on the 60 positions of tests/fixtures/speed_fens.txt (31.2 % before the drop, 25.3 % after it). That is not a speed, but the limit is 5 %. Computing the facts for each evaluation costs more than adding the rows. `symtest` finds wrong rows only if they are not zero.
- **Test:** `python3 tools/match.py` with `b2n` trained on with rows against `b2n` trained on without them, same data and epochs, real clock 5+0.05, 5,000 pairs. A node clock would hide the cost.
- **Measure later:** N-04-2.patch. In the patched copy `python3 tools/add_states.py nets/b2n_f7bba62ca0b1.nnue zero.nnue`, `make release BUILD=build_zero NET=zero.nnue`, then `python3 tools/speed.py OLD build_zero/trapdoor --rounds 12 --opt Hash=64`, and the same with `--fens tests/fixtures/speed_fens.txt --nodes 50000`
- **Effort:** engine done as a prototype; trainer and tests about 3 h; one training round; one match
- **Depends on:** N-111 for the numbers.

### N-125: an input set of its own for the last eight plies

- **Where:** src/nnue.h:54-63 `nn_king_bucket`; src/nnue.c:285 `view_of`; tools/train.py:270 `shared_row`
- **What:** the 4 king buckets before the drop exist twice, for countdown 24-9 and for 8-1. That makes three phases with their own piece rows: far, near, after.
- **Why:** the full version of N-114: every piece on every square gets a second value for the last plies, not only a scale. In a normal game 17.6 % of the evaluations fall into the near phase and 4 % into the far one, but 56 % of the training positions before the drop are far ones, so today's shared rows lean towards positions that are seldom evaluated.
- **Change:** N-03-2.patch. Buckets 11 to 14 are the near ones, `nn_king_bucket` takes the countdown. Feature set 2; a file of set 1 loads with its rows copied, and `--init` copies them too. With `--factor` both sets share one common row per piece and square, which rare rows need.
- **Design:** `(15 x 768 -> 256) x 2 -> 16 -> 32 -> 1, 8 stacks`. 3,026,056 weights, 5,987,408 bytes (+36 %). The arithmetic per evaluation stays the same. The extra cost is a new sum from the cache where a line crosses countdown 9 to 8: sums that do not come from a neighbour go from 0.443 to 0.462 per evaluation over a game, and from 0.229 to 0.364 in searches from countdown 13-18 (MEASURED). ESTIMATE: under 1 % slower in a game, a few percent in the first moves. Data: this is the weak point. 786,432 new weights see only 11 % of the positions, about 8 million per round, and `b3n` already fits its 70 million better than new ones (training loss 0.01325, validation 0.01446). It needs v2 and all box rounds together, or data with more positions before the drop.
- **Kill test:** the setup of N-113, then
  1. `python3 tools/phase_probe.py data/b3.pack nets/b2n_f7bba62ca0b1.nnue --mode rows --max-cd 8 --limit 2000000` (the near positions alone move the rows)
  2. `python3 tools/phase_probe.py data/b3.pack nets/b2n_f7bba62ca0b1.nnue --mode rows --max-cd 24 --limit 4500000` (one common set, with about the same 2 million near positions)

  About 2 and 4 min (ESTIMATE). Both validate on countdown 8-1. If the first is not at least 0.3 below the second in the column "all", drop it. If its loss rises from epoch to epoch, it is short of data: repeat with `--limit 7000000` before the verdict.
- **Evidence:** MEASURED in the prototype: `bench` 58667, `perftbench` 14272527 with the present net. With near rows changed by up to +-9: `symtest 400 1` 0 failures, bench 59362 in the vector and in the plain C build. test_nnue, test_netfile, test_traindata and test_symmetry pass (two adapted). The PyTorch part was not run.
- **Checked again:** The engine part works: same nodes and no extra instructions with the net of today, tests, symtest and an AVX2 build pass, gradients of the probe agree with differences. The training of the probe was not run. The finding itself names the lack of data near the drop as the weak point.
- **Status:** CONFIRMED. Expected gain: small, and only with much more data; Elo unknown
- **Risk:** overfitting (above). The built-in net can only be read in place if it is a set 2 file; an old one is copied, so many engines on one machine share less memory.
- **Test:** training as in N-113 with `--name b3near`, on the largest pack there is and against a control with the same pack; then the same match
- **Measure later:** N-03-2.patch, the speed command of N-113
- **Effort:** code done; kill test 6 min; training 10 to 15 min per pack of rounds 2 and 3, longer with v2 (ESTIMATE); match up to 42 min
- **Depends on:** run N-114 first. It tests the same thought with 1 % of the weights. If the gain finds nothing, this will probably find little

### N-127: the 16 outputs also squared, as 32 inputs of the second small layer

- **Where:** src/nnue.c:642 `small_layers`, 608 `layers23`, 115 `take_stack`; tools/train.py `forward`
- **What:** the second layer reads each of the 16 clamped outputs and its square. Stockfish does the same.
- **Why:** the small layers have only one kind of bend, the clamp. A square costs almost nothing, because the expensive layer (8,192 multiply-adds) stays. The evidence here is weak: added as a straight line to the score of the finished net, the best square per stack saves 0.038 of 14.44, less than rescaling the score (0.047).
- **Change:** N-06-2.patch, `NN_DUAL`, for NEON and plain C. x86 stops at an `#error`: `layers23` needs 16 pairs in place of 8. In train.py (new flag `--dual`) `w2` gets `2 * L1` columns, and after the clamp `h1 = torch.cat([h1, h1 ** 2 * (8128 / 8192)], 1)`, because the engine shifts by 13. The same in `forward_cpu`. `--init` fills the new columns with zeros. `write_net` marks the form in `reserved`, as in N-108.
- **Design:**

  ```
  (11 x 768 -> 256) x 2 -> 16 -> [clamped 16, squared 16] -> 32 -> 1, 8 stacks
  ```
  2,243,720 weights, 4,422,736 bytes. 9,264 multiply-adds per evaluation in place of 8,736, and 16 more lines of 64 bytes. ESTIMATE: 0.5 to 2 % slower. tools/nnuedata.c does not change. Data: one round is enough for 4,096 new weights.
- **Kill test:** steps 1 to 3 of N-108, then `python3 tools/train.py run data/b3.pack --name b3dual --dual --init runs/b2n/last.pt --factor --lr 2e-4 --epochs 6`, about 8 min on the M5 Pro (ESTIMATE). Control `b3n`, 0.014456. Kill it if the best validation loss is not below 0.01434.
- **Evidence:** MEASURED: `tools/grownet.py ... --dual` gives a net with zeros in the new places, bench 58667. With random numbers there `symtest 1500 1` has 0 failures, on a sanitizer build with 60 games too. Together with `NN_PAIR` also 0.
- **Checked again:** `grownet --dual` keeps the scores: bench 58667, same nodes, and with random numbers 0 symtest failures. The price is 5.2 % more instructions per node, more than the estimate of 0.5 to 2 %. The finding's own evidence for a gain is weak, and nothing was trained.
- **Status:** CONFIRMED. Expected gain: close to none; Elo unknown
- **Risk:** The sums of the second layer can be twice as large; the loader's check covers the new inputs already in the patch. The cost is higher than counted: 5.2 % more instructions per node on 60 game positions with the same nodes (MEASURED, prototype for NEON).
- **Test:** as in N-108, with the new net. tests/test_nnue.py and tests/test_netfile.py need the squares in their own copies of the net.
- **Measure later:** N-06-2.patch with `-DNN_DUAL=1` and the net of `grownet.py --dual`, the same speed command as in N-108
- **Effort:** engine 1 h with AVX, trainer 30 min, kill test 8 min, match about 4 h (ESTIMATE)
- **Depends on:** the header field of N-108. After N-108 and N-121

### N-128: countdown 1 uses the king buckets for after the drop, and their dead rim rows

- **Where:** src/nnue.c:285-289, `view_of`; tools/nnuedata.c, `nd_batch` (`s->countdown == 0`)
- **What:** the cheap sister of N-115. A position at countdown 1 takes buckets 4 to 10 in place of 0 to 3. Its inner pieces then use the weights of the small board. Its rim pieces use the 2,352 rows for rim squares in those buckets, which no position reaches today. They would learn "this piece is about to fall".
- **Why:** the same missing information as in N-115, without a second view. These rows are 27 % of the file and nearly empty: root mean square 3.3 against 40.7 for the inner rows (MEASURED).
- **Change:** N-05-3.patch (engine): `p->countdown <= 1` in `view_of`, and row 1 minus row 0 as the countdown row there, because the sums of these buckets start with row 0. In `nd_batch` the same `<= 1` for the bucket only, not for `pos_worth`. `KING_BUCKET` in tests/test_nnue.py and the index check of tests/test_traindata.py follow.
- **Design:** `(11 x 768 -> 256) x 2 -> 16 -> 32 -> 1` as now, with a ninth copy of the last layers for countdown 1: 9,476 bytes more, 4,424,020 in all. Same multiply-adds and cache lines per evaluation. The refresh moves from the drop to the move before it. nnue.h: `NN_FEATURE_SET 2`, `NN_STACKS 9`, `nn_stack`. train.py: `FEATURE_SET`, `STACKS`, and a start from `b2n` that copies last layer 3 into the new one. Data: the pack of the newest round.
- **Kill test:** two runs on the same pack from the same start, with and without the change: `python3 tools/train.py run data/b3.pack --name cd1 --init nets/b2n_f7bba62ca0b1.nnue --factor --lr 2e-4 --epochs 4`. About 5 min each (ESTIMATE: 69.9M positions at 0.91M per second). Add a column for countdown 1 to `report`. Kill it if the loss there is not at least 1.1 lower than in the control, or if the loss after the drop is higher than in the control.
- **Evidence:** MEASURED: with the patch `symtest 200 7` finds 0 failures in 17,695 positions, so the kept sums stay right. Against the idea, also MEASURED: a head fitted only on the dropped board and the count of rim pieces reaches 57.75 at countdown 1, and the net has 38.32 on the same positions. So the new rim rows must learn a lot from 1.2 % of the data.
- **Checked again:** With the patch symtest has 0 failures over 14,884 positions and the bench changes to 58809, as it must with a net that was not trained for it. The rim rows after the drop are nearly empty (3.3 against 44.4). Not trained.
- **Status:** CONFIRMED. Expected gain: smaller and riskier than N-115 for the same countdown; Elo unknown
- **Risk:** the rows for after the drop now also serve countdown 1 and can get worse for the 75 % of the positions that are after the drop. N-112 removes the rim rows after the drop, so the two exclude each other. The patch must not go in without a new net: `b2n` was not trained for it
- **Test:** the match of N-115
- **Effort:** code 1.5 h (ESTIMATE), training 10 min for both runs, match about 50 min (ESTIMATE)
- **Depends on:** N-01-3.patch, which lets `--init` take a .nnue file (the training state of `b2n` is not in `runs/` on the Mac). Choose between this one and N-115. N-115 first, because it has the evidence and leaves every other score as it is

### N-129: attack pairs on the small board, summed from scratch: cheap here, but only after its kill test

- **Where:** src/nnue.c:669 `eval_h`, after the drop only; tools/nnuedata.c:332 `nd_batch`; tools/train.py:257 `build_model`
- **What:** one input per attack on an enemy piece: attacker type and square, attacked square, attacked type, own or enemy attacker. On 8x8 such a set is large and needs its own kept sums. On 6x6 it is small, and so few attacks exist at once that no kept sum is needed.
- **Why:** measured after the drop: 2.2 such attacks per position, and a move changes 1.3 of them. All attacks, defended own pieces included, are 11.1, with 4.4 changes. Before the drop it is 4.9 of 45.6. So the usual objection, the cost, does not hold after the drop. The other one does: the probe finds only 0.2 % for attacks by type and square, against 5.6 % with the hand eval. Pairs of squares and the interplay with the other inputs were not in the probe, and only they can still justify it.
- **Change:** only if the kill test passes. A table `PAIR[type][from][to]` numbers the 1,590 (type, from, to) triples of the 6x6 board. Row = ((own or enemy) x 1,590 + PAIR) x 5 + victim type, squares turned with `nn_orient`. In `eval_h` add the rows to the sum that goes into `activate`, for both colours. nnuedata.c writes the row numbers (at most 32 per half, the rest empty), train.py gets a second table without king buckets.
- **Design:** 2 x 1,590 x 5 = 15,900 rows of 256 weights with 8 bits (at 255 per 1.0, so clipped at 0.49): 4,070,400 weights and bytes. File: 8,484,944 bytes. Per evaluation after the drop (ESTIMATE): 2 x 2.2 rows = 1,130 additions and 18 cache lines, plus one attack set per piece to find them. For comparison, the first small layer reads 128 lines. Before the drop nothing changes.
- **Kill test:** as step 2 of N-124 with this table in place of the state rows: everything else in `b2n` frozen, only positions after the drop, 2 epochs of round 3, once with the real rows and once with those of another position of the same stack. About 10 min for both (ESTIMATE, same basis). It needs 2 h of trainer code and no engine code. Less than 2 % lower validation loss after the drop than the shuffled run kills it: the step from `b1ft` to `b2n` was 10 % there and gave about 13 Elo.
- **Evidence:** counts and probe MEASURED (`inputprobe 0 700000 0 0.0001 ...`: "on enemy pieces 1.3 of 2.2" over 172,310 moves, "threat types + squares over control 0.015 +/- 0.006" of 8.849). 1,590 is counted on the empty 6x6 board: pawn 50, knight 160, bishop 220, rook 360, queen 580, king 220. The design was not built.
- **Checked again:** The counts are right: 2.2 attacks on enemy pieces per position after the drop, 1.3 change per move, 4.9 of 45.6 before it. The probe gives attacks with squares 0.022 +/- 0.007, 0.3 % of the error, which is under the limit of 0.5 % that N-111 sets for any new input. The design is not built.
- **Status:** PLAUSIBLE. Expected gain: small by the probe, for a file twice as large; Elo unknown
- **Risk:** the file doubles, and with it the work of the CPU cache when many engines run. Tables of attacks can fit noise: with 200,000 positions the probe already did (-0.3 %).
- **Test:** test_nnue.py with its own numbering of the pairs; then the match of N-124
- **Effort:** kill test 2 h of code and 10 min; the rest about a day, and one training round
- **Depends on:** the frozen training of N-124

## G: Gaps in tests, tools and docs

### G-101: no test packs or batches a pawn that can promote in place

- **Where:** tools/nnuedata.c:341-342, nd_batch; tests/test_traindata.py:196, main
- **What:** Remove the `pos_worth` mapping for countdown 0 and every suite that reads this library still passes. The trainer would see a pawn where the engine's eval shows the net a queen.
- **Why:** Planted: sample Ke2, Pc7, ke7 at countdown 0 gives piece types [0, 5, 11]; correct is [4, 5, 11]. The 80 games of test_traindata.py hold no such pawn: its expected features use the raw piece, and it passes on the clean code.
- **Change:** In tests/test_traindata.py add a hand-made 32-byte sample with that board (occ, piece nibbles, countdown 0). Call `train.Batches(lib, raw, args).make(np.arange(1))` and assert the piece types (`feature % 768 // 64`) are {4, 5, 11}. Add the same for a black pawn on rank 2, and compare `nd_eval` with the engine's `eval` of that position.
- **Evidence:** MEASURED. test_traindata.py passed on the plant. The check: "clean: True [4, 5, 11]", "planted: False [0, 5, 11]".
- **Checked again:** Removed the two lines of nd_batch: test_traindata.py still says all passed. With G-03-1.patch the right code passes and the planted one prints "a pawn that can promote in place is a queen for the trainer (4 of 4 halves wrong)". The count over every 7th file of data/v2 gave the same numbers: 6,003,549 records, 4,666 with such a pawn, 4,212 of them searched and not in check.
- **Status:** CONFIRMED. Medium: training data would be wrong without a message, but only about 0.07 % of the positions
- **Risk:** none, test only
- **Test:** the check above, `python3 tests/test_traindata.py build/trapdoor build/libnnuedata.so`
- **Effort:** 30 min code, seconds to run
- **Depends on:** none

### G-102: no data test ever sees a promotion in place

- **Where:** tests/test_datagen.py:383, main; src/data.c:20-32, rec_set_move and rec_move; tools/nnuedata.c:108, noisy; tools/texel.c:141
- **What:** The data of test_datagen, test_records, test_texel and test_traindata holds no record with a promotion in place. So the code that writes, reads and filters such records (new in 1295681) is never run by a test.
- **Why:** MEASURED: 0 such records in seeds 1, 6, the "openings decided" and "forced" runs, the test_records file, the texel file and a traindata-like file. Four bugs planted together (the colour of the pawn lost in rec_move, the pawn not stored by rec_set_move, the REC_IN_PLACE clause removed in nnuedata.c and in texel.c) pass all four suites. With the first two, datagen writes illegal games.
- **Change:** G-05-1.patch: in `main` of tests/test_datagen.py also play `datagen FILE 60 219 300`, replay it with `check_game`, and ask for a promotion in place of both colours (games 23 and 58).
- **Evidence:** MEASURED. Planted build: `test_datagen.py ... 29 checks of a run with a net, 0 failed`, test_records `878 searched records, 0 differ`, texel `0 checks failed`, `traindata: all passed`. With the patch, the correct build passes and the planted one gives `FAIL trapdoor: promotions in place of 0 colours, ['illegal move f7e7 at 8/1p1pkPp1/5n2/1N6/2B5/3PPNb1/1P2K1P1/8 w - - 1 15', 'illegal move b2c3 at ...']`.
- **Checked again:** Planted all four bugs in one build. test_datagen.py, test_records.py, test_texel.py and test_traindata.py passed. With G-05-1.patch the clean build passes and the planted one fails with two illegal moves (f7e7 and b2c3) and "promotions in place of 0 colours".
- **Status:** CONFIRMED. Medium: with two of the bugs the generator writes illegal games, and no suite sees it
- **Risk:** The seed depends on the search and the built-in net. A change of either can lose the two games; the test then fails loudly and needs a new seed. Both records are captures, so the patch does not guard the REC_IN_PLACE clause of nnuedata.c and texel.c (a capture is already dropped). That needs a hand-made record with a quiet move in a shard of test_traindata.py and test_texel.py.
- **Test:** `python3 tests/test_datagen.py build/trapdoor`
- **Effort:** code done for test_datagen; 30 min more for the two filters (ESTIMATE); a few seconds of test time per build (ESTIMATE); no training
- **Depends on:** none; the hand-made records for the two filters fit next to those of G-101

### G-103: No suite checks mate and stalemate that hang on a promotion in place

- **Where:** src/movegen.c:260-268, has_legal, and src/movegen.c:182, moves_from (the own-king test); tests/test_divide.py:45; tests/gen_divide_fixtures.py:67-75
- **What:** Rules 17 and 18 are checked on the oracle only. The divide suite compares perft, which does not see mate or stalemate, and its fixtures lack the FENs of rules 10, 16, 17 and 18. Three planted bugs in this code pass every suite that was run.
- **Why:** Planted: (a) has_legal tries only the queen, not the knight; (b) has_legal looks at the first such pawn only; (c) moves_from skips the own-king test when not in check, so a pinned pawn leaves the pin. With (a), `8/3PK3/1R1n1qk1/8/5n2/6q1/5N2/8 w - - 0 14` is reported 0-1 Checkmate; correct: the game goes on (d7 becomes a knight and moves to f6). With (b), the same wrong mate on `8/2q1PP2/4K3/4q3/8/8/6k1/8 w - - 0 14` (only f7f7nf7e5). With (c), `8/2K1Pq2/8/8/8/8/1k6/8 w - - 0 14` lists 33 moves; correct: 9. The real code gets all three right.
- **Change:** Apply G-01-1.patch: seven FENs in IN_PLACE (rules 10, 16, 17, 18 and the three above) and a status comparison with the oracle in test_divide.py. Then run `python3 tests/gen_divide_fixtures.py build/trapdoor` and commit tests/fixtures/divide.json. Add the three bugs to tests/plant_bugs.py and fix the position counts in docs/testing.md.
- **Evidence:** MEASURED. The three bugs in one build passed test_divide, test_perft, test_fen, test_bench, test_symmetry, test_exact, test_mate, test_tactics, test_nnue, test_datagen, test_records, test_wdl, test_go, test_clock, test_options, test_multipv and fuzz.py with its 10,000 games (release build; see G-116 for why the fuzz cannot reach these cases). With the patch and the 7 new entries: `divide: 278/280` (a), `279/280` (b), `279/280` (c) positions match, unchanged engine `280/280`. test_threads, test_match, test_runner and test_campaign were not run on the planted bugs.
- **Checked again:** Each of the three bugs gives the wrong result that the finding names (0-1 Checkmate, 0-1 Checkmate, 33 moves in place of 9). All three in one build passed test_divide, test_perft, test_fen, test_bench, test_symmetry, test_exact, test_mate, test_tactics, test_nnue, test_datagen, test_records, test_wdl, test_go, test_clock, test_options, test_multipv and 10,000 fuzz games. With the patch and a new fixture: 280 of 280 on the clean build, 278, 279 and 279 on the planted ones.
- **Status:** CONFIRMED. Medium: a wrong mate or an illegal move would pass every suite; the present code is right
- **Risk:** Test files only. The new positions also become fuzz start positions, which moves the start position of the later odd games.
- **Test:** `python3 tests/test_divide.py build/trapdoor` (2 s), then `make test`.
- **Measure later:** nothing
- **Effort:** 15 min code, 1 min 40 s to compute the fixture again (gen_divide_fixtures.py uses all cores but one), no training.
- **Depends on:** none

### G-104: no test plays a campaign with a clock, the instrument of every round since M8

- **Where:** tools/campaign.py:456-460, main; tests/test_campaign.py:61, main
- **What:** test_campaign.py uses only the `go` instrument, and its stand-in for match.py never looks at `--clock`, `--nodes-time`, `--sprt` or `--pairs`. A campaign that drops one of them passes.
- **Why:** without `--nodes-time` every m8 to m10 test would run on a real clock, another instrument. Without `--sprt` every test would play to the cap. The state file would still name the right instrument.
- **Change:** G-06-3.patch, the part for tests/test_campaign.py: run one test with a clock instrument and one with the `go` instrument, and check the command line that match.py gets.
- **Evidence:** MEASURED. Planted in campaign.py: `--nodes-time` removed, `--sprt` removed, and a wrong formula in `nelo`. `python3 tests/test_campaign.py build/trapdoor` printed `campaign: all passed`. With the new checks the correct code passes and the planted code gives `FAIL match.py gets the clock instrument`, `FAIL match.py gets the nodes instrument`.
- **Checked again:** Removed --nodes-time and --sprt from the command in tools/campaign.py: test_campaign.py says all passed. With G-06-3.patch the right code passes, and the planted one fails both new checks.
- **Status:** CONFIRMED. Medium: a campaign on another instrument would look normal; the present code is right
- **Risk:** none for the engine.
- **Test:** `python3 tests/test_campaign.py build/trapdoor`
- **Effort:** done in the patch; no match.
- **Depends on:** none

### G-105: clock inputs from a GUI are untested (negative time, one-sided clock)

- **Where:** src/uci.c:453 cmd_go; src/search.c:1889 search_run
- **What:** Two plants survive: removing the clamp of negative values, and removing the fallback to the other side's clock when only one is sent.
- **Why:** `go wtime -30 btime 600000` without the clamp: White takes Black's clock. At NodesTime 100 it used 1,631,335 nodes (16 s of clock) instead of 23. That loses on time.
- **Change:** tests/test_clock.py: `setoption name NodesTime value 100`, `position startpos`, then (a) `go wtime -30 btime 600000` must use at most 2,048 nodes, and (b) `go btime 600000` with White to move must use more than 500,000 nodes (today 1,631,335; without the fallback 98,059, the same as a `go` without limits).
- **Evidence:** MEASURED. Both plants passed test_fen, test_go, test_clock, test_records, test_bench, test_options and test_multipv. Negative clock: clean 23, planted 1,631,335. One-sided clock: clean 1,631,335, planted 98,059.
- **Checked again:** Both plants passed test_fen, test_go, test_clock, test_records, test_bench, test_options and test_multipv. Negative clock: 23 nodes clean, 1,631,335 planted. One-sided clock, not run in the first search: `go btime 600000` with White to move uses 1,631,335 nodes clean and 98,059 with the fallback removed, so the second check works too.
- **Status:** CONFIRMED. Low: a guard for rare GUI input, the present code is right
- **Risk:** none, test only
- **Test:** `python3 tests/test_clock.py build/trapdoor`
- **Effort:** 20 min
- **Depends on:** none

### G-106: `--balanced` may drop games for one side only

- **Where:** src/datagen.c:137, play
- **What:** `abs(r->score) > BALANCED_CP` can become `r->score > BALANCED_CP` and test_datagen.py still passes. It only checks that dropped games were lopsided, not that lopsided games are dropped for both signs.
- **Why:** 200 games, seed 1, 200 nodes, first searched score beyond 300 cp: clean keeps 15 of 76 (mover ahead) and 7 of 24 (mover behind). Planted keeps 15 of 76 and 24 of 24. The data would be skewed to one side.
- **Change:** tests/test_datagen.py, options(): split the lopsided games of the plain run by the sign of the first searched score and require that less than half of each group is kept. It needs about 200 games (the current GAMES is smaller).
- **Evidence:** MEASURED, output as above; test_datagen.py, test_records.py, test_texel.py and test_traindata.py passed on the plant.
- **Checked again:** With the plant test_datagen.py, test_records.py and the other suites passed. 200 games with seed 1 and 200 nodes: the clean build keeps 15 of 76 and 7 of 24, the planted one 15 of 76 and 24 of 24.
- **Status:** CONFIRMED. Medium: training data skewed to one side without a sign, if the option is used
- **Risk:** the counts depend on the search; keep the margin (expected kept share is 1/4)
- **Test:** `python3 tests/test_datagen.py build/trapdoor build/trapdoor-debug`
- **Effort:** 20 min, about 10 s run time
- **Depends on:** none

### G-107: quiescence can ignore a threatened king (promotion in place) and every behaviour test passes

- **Where:** src/search.c:1044, qsearch (`hit = first && king_hit(p)`)
- **What:** With `hit = 0`, quiescence stands pat although the other side can take the king with a promotion in place. The planted bug in plant_bugs.py turns off king_hit as a whole; this narrower one is not covered.
- **Why:** Mates in 2 are lost at depth 1. Position `8/8/8/1kR5/4K3/2b5/2p2p2/8 b - - 0 20`: correct is `mate 2` (b5c5), the planted build says `cp 2312`. The bench positions and tactics.json have no promotion in place at the root (tactics.json: 0 of 212, small.fens: 0 of 600).
- **Change:** Add tests/test_inplace.py and tests/fixtures/threats.txt (20 boards, in the patch) and the Makefile line. Every board is a mate in 2 and no mate in 1, proved by a solver over the oracle's moves. `go depth 1` must report `mate 2`.
- **Evidence:** MEASURED. Plant `qs_no_hit`: `sym:pass exact:pass tac:pass tacnet:pass mate:pass`, only the small hashes differ. Over 6,000 boards from test_exact.in_place_positions, the correct build finds 23 oracle-proved mates in 2 at depth 1 that the planted build misses (33 more shown at depth 2). New test: `ok trapdoor: 20/20`, `FAIL nohit: 0/20`.
- **Checked again:** With hit = 0 the behaviour suites, 10,000 fuzz games and test_multipv passed. In test_bench only the two small-position hashes changed, not the bench. The new test gives 20 of 20 on the clean build and 0 of 20 on the planted one (cp 2312 in place of mate 2 on the first board).
- **Status:** CONFIRMED. Medium: only a hash that is pinned again after every search change guards this
- **Risk:** A change that lets depth 1 see less (not expected in quiescence) fails the test. Bench does not change.
- **Test:** `python3 tests/test_inplace.py build/trapdoor`
- **Effort:** 15 min code, seconds to run, no training
- **Depends on:** none

### G-108: a search that scores winning material as a draw passes the behaviour tests

- **Where:** src/search.c:739, dead_draw; src/search.c:749, dead_knights
- **What:** No suite asserts which material after the drop may score 0, apart from the K+Q and K+R mates of test_mate.py. Two wrong one-line versions of these functions pass every behaviour test that was run.
- **Why:** With `popcount(p->all) <= 4` in dead_draw, king and two bishops or bishop and knight against king score cp 0. With dead_knights true for any knight among four men, K+B+N against K also scores 0 at the leaf. Both throw away won games.
- **Change:** Add tests/test_material.py (in G-02-1.patch) and its line in the Makefile after test_mate.py. It runs `go depth 1` on ten boards with both evals: K, KB, KN, KNN against king must be cp 0; KP, KBB, KBN, KRN, KQN, KNP must be a mate or above cp 50.
- **Evidence:** MEASURED. Plants `dead4` and `knights_any`: symmetry, exact, tactics with both evals, mate, go, multipv, wdl, datagen and the fuzz pass; only the pinned bench numbers and hashes differ. New test: passes on 6cde631; `dead4` gives `FAIL KBB <empty>: cp 0` and in all `4 wrong`; `knights_any` gives `FAIL KBN`, `FAIL KRN` and in all `8 wrong`.
- **Checked again:** Both plants together passed symmetry, exact, mate, tactics (both evals), go, multipv, wdl, datagen and the fuzz. Only the pinned bench numbers moved. The new test passes on the clean build, prints 4 wrong for the first plant and 8 wrong for the second.
- **Status:** CONFIRMED. Medium: only signatures that every search change pins again guard this
- **Risk:** Threshold of 50 cp depends on the eval; a new net could need another board. Bench does not change.
- **Test:** `python3 tests/test_material.py build/trapdoor`
- **Effort:** 10 min code, seconds to run, no training
- **Depends on:** none

### G-109: the symmetry gate searches to depth 4, so it never runs singular extension or ProbCut

- **Where:** src/uci.c:590-631, cmd_symtest (depth 4 at line 623; used by tests/test_symmetry.py and tests/test_options.py)
- **What:** `symtest` compares the search of a position and its colour flip only at depth 4. SINGULAR_DEPTH is 6 and PROBCUT_DEPTH is 5, so `Singular` (on by default), `SingDouble`, `SingNeg`, `SingMargin` and `ProbCut` are never checked for colour symmetry, although test_options lists them as tried.
- **Why:** A planted colour bug (Black's singular beta 40 lower, Black's ProbCut beta 150 lower) passes `symtest 10000` on release, `symtest 2000` on debug, and test_options reports no asymmetry in all 82 settings. test_options fails there only because the bench number moved, which a real feature commit would re-pin.
- **Change:** apply G-04-1.patch (`symtest N S [D]`, default 4). In tests/test_symmetry.py add a second run on the release build, `symtest 1000 1 7`, and fail when more than 10 positions differ. It cannot require 0: the flipped position uses other hash slots, so a few scores differ by table collisions. For `ProbCut` and `SingNeg`, add the same run after `setoption name ... value true` in tests/test_options.py.
- **Evidence:** MEASURED. Planted build: `tests/test_symmetry.py` prints "all passed"; test_options prints `asymmetric []` for both evals. With the patch, `symtest 1000 1 7`, 518 searches: clean 0 failures (hand) and 1 (net); planted 140 (hand). At `symtest 1000 1 8`: clean 1 and 4, planted 248 (hand). The clean failures depend on the hash size: at Hash 1 and depth 7, 23 (net) and 15 (hand); at Hash 512, 1 and 0. That they are collisions is inferred from this. Patched build: bench 58667, perftbench 14272527.
- **Checked again:** Planted both colour bugs: test_symmetry.py passes, test_options.py shows asymmetric [] and fails by the bench number only, and test_exact, test_mate and test_tactics pass. With the patch `symtest 1000 1 7` gives 0 (hand eval) and 1 (net) failures on the clean build and 140 and 146 on the planted one. With ProbCut on the clean build gives 0. At Hash 1 it gives 15 with the hand eval.
- **Status:** CONFIRMED. Medium: singular extension is on by default and has no symmetry check
- **Risk:** a later search change can raise the number of collision differences; the limit of 10 leaves room. Nothing in the search changes.
- **Test:** `printf 'setoption name EvalFile value <empty>\nsymtest 1000 1 7\n' | build/trapdoor` ends with 0 failures.
- **Effort:** 20 min code; a few seconds per run, no training.
- **Depends on:** none

### G-110: `movetime` and the time scaling have no lower or upper pin

- **Where:** src/search.c:1894, search_run; src/search.c:1678-1693, time_scale; tests/test_clock.py:32, main
- **What:** `go movetime` can think twice as long, and the TimeNodes factor can be inverted, with all suites passing. test_go.py allows 1 s for movetime 200; test_clock.py turns the scaling options off.
- **Why:** At NodesTime 100, `go movetime 500`: clean 37,187 nodes, planted 98,059. With the factor inverted the third of three fixed positions used 75,058 nodes instead of 51,681.
- **Change:** tests/test_clock.py: (a) `go movetime 500` at NodesTime 100 must use at most 51,024 nodes. (b) Pin a "clock signature": three positions with `ucinewgame`, `go wtime 20000 btime 20000`, default options, compare the three node counts with a file like tests/bench_signature.txt (today: 98059 336866 51681).
- **Evidence:** MEASURED. Both plants passed test_records, test_bench, test_go, test_clock, test_mate, test_tactics, test_exact. The two checks under Change catch both.
- **Checked again:** Both plants passed test_go, test_clock, test_records, test_bench, test_mate, test_tactics, test_exact, test_options and test_multipv. `go movetime 500` at NodesTime 100: 37,187 nodes clean, 98,059 planted. The third position went from 51,681 to 75,058 nodes.
- **Status:** CONFIRMED. Low: the clock is still kept, only the use of the time would change
- **Risk:** the signature changes with every search change and must be updated like bench
- **Test:** `python3 tests/test_clock.py build/trapdoor`
- **Effort:** 30 min
- **Depends on:** none

### G-111: match.py's measuring setup is not pinned (workers on a real clock, openings in the state header)

- **Where:** tools/match.py:469, main; tools/match.py:351-361, state_header; tests/test_match.py:218-227, main
- **What:** Two plants pass test_match.py, test_runner.py and test_campaign.py: a real clock runs with cores-1 workers instead of cores/2, and the `--state` header leaves out the openings hash.
- **Why:** The first doubles the engines per core, so every clock result changes. The second lets a resumed match mix pairs of two opening files (the loader only compares the opening of each saved pair, so new pairs are never checked against the old file).
- **Change:** (1) G-06-3.patch, the part for tests/test_match.py: three more refused cases, `--sprt 0 5`, `--clock 0.6+0.01`, `--nodes-time 100`. Catch subprocess.TimeoutExpired there, or a missing refusal ends the suite with a traceback and not with FAIL. (2) tests/test_runner.py: call `match.state_header` twice with two opening files and assert that the headers differ; do the same for `go` and for the worker count of a real clock. (3) Move the worker formula into a function `default_workers(a)` and assert that it is `cpu_limit() // 2` with `--clock` or `movetime`, else `cpu_limit() - 1`, with cpu_limit patched to 8.
- **Evidence:** MEASURED. Both plants survived the three suites. With cpu_limit patched to 8 and `--clock 5+0`: clean prints "workers 4", planted "workers 7". Two opening files: clean headers differ, planted do not.
- **Checked again:** One planted copy of match.py (cores - 1 workers on a real clock, and the header without openings, go, clock, nodes_time, sprt and real_clock_workers) passed test_match.py, test_runner.py and test_campaign.py. With 8 cores the clean code takes 4 workers and the planted one 7. With G-06-3.patch the right code passes and the planted code makes test_match.py stop with a timeout error.
- **Status:** CONFIRMED. Medium: guards the instrument of every match; the present code is right
- **Risk:** none, test only
- **Test:** `python3 tests/test_runner.py build/trapdoor`
- **Effort:** 30 min
- **Depends on:** none

### G-112: python-chess refuses the engine for a normal board

- **Where:** src/uci.c:913, `uci_command` (option list); src/uci.c:689-691, `set_option`
- **What:** `UCI_Variant` is a combo with the single value `trapdoor`. python-chess sets `UCI_Variant chess` for every `chess.Board()` and raises when the combo does not list it.
- **Why:** input `engine.play(chess.Board(), Limit(depth=3))`. Actual: `EngineError invalid value for combo option 'UCI_Variant', got: chess (available: trapdoor)`. Correct: a move. So scripts and bridges built on python-chess (the usual lichess bot bridge is one) cannot use the engine at all, although README.md says that a program which only knows the normal rules can use it up to Black's 12th move.
- **Change:** G-09-1.patch: add `var chess` to the option line, and accept the value `chess` without the error line. The engine plays the trapdoor rules either way. Correct the sentence in docs/design.md:540 (`UCI_Variant` accepts only `trapdoor`). Add one sentence to README.md: a promotion in place is a 9 character move that python-chess cannot parse, so a bridge for the full variant needs its own UCI loop (a board subclass with `uci_variant = "trapdoor"` works until such a move: `expected uci string to be of length 4 or 5: 'c7c7qc7c2'`).
- **Evidence:** MEASURED. Before: the error above; a subclass played e2e4. With the patch: standard board e2e4, subclass e2e4, bench 58667, perftbench 14272527.
- **Checked again:** python-chess with a standard board: EngineError invalid value for combo option 'UCI_Variant', got: chess (available: trapdoor). With the patch it plays e2e4, and a board subclass with uci_variant trapdoor works before and after. That only trapdoor is accepted is written in docs/design.md:540, but its effect on python-chess is not.
- **Status:** CONFIRMED. Medium: every script that uses python-chess in the plain way fails at the first move
- **Risk:** a user may think that the engine now plays normal chess. tests/test_options.py already skips UCI_Variant.
- **Test:** in tests/test_go.py or a new small test: send `uci`, check that both values are listed; send `setoption name UCI_Variant value chess` and expect no `info string error`. No match needed.
- **Effort:** 5 min code, no measuring.
- **Depends on:** none

### G-113: no way to give the engine a game from chess.com

- **Where:** tools/ (no reader); tools/play.py:96-135 `san` already writes the notation
- **What:** Analysis is the main use of the engine, but it takes only FEN or UCI move lists. A player has a chess.com PGN, and no program that reads normal PGN can replay it after the drop.
- **Why:** the user has to type each move in UCI by hand. A promotion in place is two PGN tokens (`b2=Q`, then the move of the new piece) but one engine move, which makes this error prone.
- **Change:** G-09-2.patch adds tools/pgn.py (66 lines): for each token compare with `san()` of every legal move; if a token matches nothing, join it with the next one. It prints one `position startpos moves ...` line per game. Also remove comments in braces before the split (`re.sub(r"\{[^}]*\}", " ", text)`), because a PGN with clock times has one after every move. Possible next step: a `--go N` flag that searches each position and marks large score drops.
- **Evidence:** MEASURED with the same method on a file of chess.com games that is not in the repository: 57 of 57 games read to the end, 1,864 half-moves, 1 promotion in place.
- **Checked again:** The script read 57 of 57 games of the collected file: 1,864 half-moves, 1 promotion in place, no error. A made-up game with a clock comment in braces stops at move 1, so files with such comments need one more line of code.
- **Status:** CONFIRMED. Low: a missing tool, nothing is wrong
- **Risk:** A PGN with clock comments stops at the first move until the line above is added (seen). Variations in brackets are not handled. The script reports the game and the move where it stops.
- **Test:** a test with a short made-up game that has castling, a move after the drop and a promotion in place.
- **Effort:** 15 min with the patch, no measuring.
- **Depends on:** none

### G-114: a change to the engine never starts a Linux or GCC build

- **Where:** .github/workflows/linux.yml:9, `on.push.paths`
- **What:** The only workflow starts on changes to itself, `tools/box_*` and `tools/spsa.py`, not on `src/`, `Makefile` or `tests/`. No other check builds with GCC or for x86 Linux unless someone runs a box.
- **Why:** The Mac has no GCC and no glibc. Linux-only faults have happened twice already (hidden POSIX functions with `-std=c11`, commit fb7a29e; the engine not ending after `quit`, commit 875ee31). The next one shows up on a rented box that is being paid for.
- **Change:** Add a short workflow (G-07-1.patch, new .github/workflows/build.yml): gcc and clang on ubuntu-24.04, `make release debug texel nnuedata`, compare bench and perftbench with the signature files. It starts on `src/**`, `tools/*.c`, `Makefile`, `nets/**`.
- **Evidence:** read, not run: the `paths` line is `[".github/workflows/linux.yml", "tools/box_*", "tools/spsa.py"]`. The new workflow has not run; there is no Linux here. Whether linux.yml passes today was not checked.
- **Checked again:** Read: the paths line names only the workflow itself, tools/box_* and tools/spsa.py, and it is the same in v1.1. The two older Linux faults are in the log (fb7a29e, 875ee31). The new workflow was not run. The README sentence is already corrected in v1.1.
- **Status:** PLAUSIBLE. Medium: Linux faults show up only on a rented box
- **Risk:** CI minutes only. A GCC-only warning is not an error, the build does not use -Werror.
- **Test:** push the workflow, or start it once by hand with workflow_dispatch.
- **Effort:** 15 min code, one CI run of a few minutes (ESTIMATE, not measured).
- **Depends on:** none.

### G-115: the box runbook asks for a reference engine that no commit gives

- **Where:** docs/box.md:11-12, :23, :56 and :70; tools/box_plan.py:19-20 (header), :170-184 finish
- **What:** box.md wants engines/base with "the search and the net of 1.0 with the corrected rule", built from "the one with the rule fix and nothing else new". The rule fix is now two commits: 1295681 (too wide) and 3347631, and 3347631 comes after the net b2n (7191503) and LMRDeep on by default (01b2db0). The plan also still counts on the M10 search tests, which are all done.
- **Why:** someone who follows step 3 picks 1295681. That engine lets any piece move after a promotion in place, so the referee can reject its move, it loses the game for it, and the last match reads too high (docs/results.md: 0.12 % of self-play games have such a move). Picking 3347631 gives a base with the new net, not the one the text describes. The match for v1.1 was played the right way by hand: 3347631 on both sides, one of them with the old net and `LMRDeep=false`. A second trap: box_step.py adds every CONFIRMED option of M10 to the last match, so TTBucket=true plays with 64 MB, where it has since shown no gain (-0.56 +/- 4.10).
- **Change:** in box.md step 3 say which base is wanted now: v1.1 (87dda5d) for the next run. For the old baseline freeze 3347631 and give side B `--b-opt EvalFile=nets/v12k200_df2c80e038b1.nnue --b-opt LMRDeep=false` in box_plan.py finish. Correct the header of box_plan.py the same way. Remove the M10 test rows from box.md or name the next campaign. The code side is in B-101 (net of the reference), B-103 (TTBucket) and B-104 (the finished campaign).
- **Evidence:** git log order 6cde631, 3347631, 01b2db0, 7191503, ..., 1295681 (read). `python3 tools/campaign.py --campaign m10 --plan` prints only `base: {'LMRDeep': 'true', 'TTBucket': 'true'}`, no test (run). `python3 tools/box_step.py options campaigns/m10_search.json` prints `--a-opt LMRDeep=true --a-opt TTBucket=true` (run). The illegal-move effect is read, not run.
- **Checked again:** The commit order is as described: 1295681, then b2n and LMRDeep, then 3347631. `box_step.py options campaigns/m10_search.json` prints LMRDeep and TTBucket, and `--plan` for m10 shows no open test. box_plan.py for 96 threads still lists 7.3 h for the campaign. docs/box.md is unchanged in v1.1. The illegal-move effect was read, not run.
- **Status:** CONFIRMED. Medium: only a new box run is affected, but its one final number would be wrong
- **Risk:** none for the engine. tools/box_dryrun.py covers the queue.
- **Test:** `.venv/bin/python tools/box_dryrun.py ../dry` after the change.
- **Effort:** 20 min code and text, no measuring.
- **Depends on:** B-101, B-103 and B-104 change the code that this text describes; do them together

### G-116: The random tests almost never reach a promotion in place

- **Where:** tests/fuzz.py:84-86, play_games (roots); oracle/test_trapdoor.py:213-244
- **What:** Fuzz games start from the opening or from the divide fixtures, of which only 4 have a move in place at the root. In all 10,000 games the hard cases of the new rule never occur.
- **Why:** Oracle replay of the exact fuzz games (same seed and move choice): 604,050 plies, 342 of them (157 games) with a pawn that may promote in place. 54 plies in check with such a pawn, 14 of those with a promotion that answers it. Zero plies where only a promotion in place is legal (in check or not), zero mates or stalemates with such a pawn, zero with a pinned one, zero with three or more. 9 games end by King captured. So docs/testing.md overstates what the fuzz guards for this rule. The oracle suite's 120 random games use the same kind of move choice (ESTIMATE: a handful of such plies).
- **Change:** In tests/fuzz.py, give every fourth game a random root: after the drop, 1 to 6 pawns of the side to move on its rank 7 or 2, 0 to 2 for the other side, both kings and 0 to 18 other pieces on b2-g7, fullmove 13 to 60, halfmove one of 0, 7, 98, 99. Seed it from the game number. Skip roots where the side not to move is in check or that have more pieces than promotions can make.
- **Evidence:** MEASURED for the counts (seen twice, by two scripts). The three bugs of G-103 in one build pass all 10,000 games. A generator of this kind gave, in 5,069 positions, 97 mates, 28 check positions and 18 quiet positions where only a promotion in place is legal. No difference between engine and oracle. It was run once as a separate script, not inside fuzz.py.
- **Checked again:** Played the fuzz games again with the oracle alone, same seed and move choice: 604,050 plies, 342 in 157 games with such a pawn, 54 in check, 14 answered by a promotion in place, none where only such a move is legal, no mate or stalemate, none with three pawns. The bugs of G-103 passed the 10,000 games. The proposed generator was not run.
- **Status:** CONFIRMED. Medium: the largest rules test does not reach the hard cases of the newest rule
- **Risk:** Fewer games from the other roots. The TT and repetition key maps get more distinct keys, which is wanted.
- **Test:** `python3 tests/fuzz.py build/trapdoor build/trapdoor-debug build/trapdoor-sanitize`
- **Effort:** 30 min code, no training.
- **Depends on:** none

### G-117: the trainer's CPU gradient function is never called by a test

- **Where:** tools/nnuedata.c:317 nd_sum_back (used by tools/train.py:108)
- **What:** `r % parts != part` can become `r % parts > part`, and test_traindata.py passes. Rows then get the gradient several times.
- **Why:** Planted: 4 parts differ from `numpy.add.at` by up to 48.8 on random input; clean 0. Training on a CPU would still run, with wrong updates. torch is not needed to test it.
- **Change:** tests/test_traindata.py: random `idx` (n x 32 in 0..none), random float32 `grad`; call `lib.nd_sum_back` for part 0..3 of 4 and compare with `np.add.at`; compare `lib.nd_sum` with a plain numpy sum too.
- **Evidence:** MEASURED, "planted: False ... max difference 48.8", clean "0".
- **Checked again:** With `>` in place of `!=` test_traindata.py passes. A check with random rows against numpy.add.at gives a difference of 0 on the right library and 117.4 on the planted one (with another random input than above). nd_sum was compared too and is right.
- **Status:** CONFIRMED. Low: only training on a CPU uses it, and the present code is right
- **Risk:** none, test only
- **Test:** `python3 tests/test_traindata.py build/trapdoor build/libnnuedata.so`
- **Effort:** 20 min
- **Depends on:** none

### G-118: the AVX-512 and AVX-VNNI net code is not built by make test on the Mac

- **Where:** Makefile:142-147, test-avx2; src/nnue.c:489-498 (activate), 552-569 (layer1, AVX-512), 570-600 (layer1, AVX2 with AVX-VNNI)
- **What:** test-avx2 builds with `-mavx2` only. A change in the AVX-512 or AVX-VNNI branches is neither compiled nor run on the Mac. On a box, `-march=native` builds only the branch of that CPU.
- **Why:** example: in the AVX-512 activate() change `_mm512_srli_epi16(..., 9)` to 8. Every AVX-512 engine then gives wrong scores, and test-avx2 passes. AVX-512 without VNNI and AVX-VNNI are separate branches that a test on one VNNI server never builds; no run of them is on record.
- **Change:** (1) in the Makefile, on Darwin arm64, add compile checks to test-avx2: `$(CC) -arch x86_64 $(WARN) -O2 -c src/nnue.c -o /dev/null` once with `-mavx2 -mavxvnni`, once with `-mavx512f -mavx512bw -mavx512vl`, once with `-mavx512vnni` added. This finds code that does not compile, not wrong results. (2) a target for an x86 box with AVX-512 VNNI that also builds with `-march=native -mno-avx512vnni` and runs tests/test_nnue.py on it. `-march=native -mno-avx512f` reaches the AVX-VNNI branch only on a CPU that has AVX-VNNI (Sapphire Rapids and later); on the Ice Lake Xeon used so far it gives plain AVX2.
- **Evidence:** MEASURED: with the shift planted, `make release test-avx2` ends "nnue: all passed", and the object file of src/nnue.c with the flags of test-avx2 is byte for byte the same. The three flag sets compile on this Mac today. Under Rosetta, sysctl reports hw.optional.avx512f: 0, so a compile check is all the Mac can do. That no run of the two extra branches exists is read from docs/results.md and the log of 54f39c6.
- **Checked again:** With the shift changed in the AVX-512 branch, src/nnue.c compiled with the flags of test-avx2 gives the same object file, so no suite on the Mac can see it. The three proposed sets of flags compile without a warning on this Mac.
- **Status:** CONFIRMED. Low: a wrong branch would be found by test_nnue.py on the first box that builds it
- **Risk:** an old compiler without `-mavxvnni` fails the check.
- **Test:** `make test-avx2`
- **Effort:** 20 min code; a few seconds per run.
- **Depends on:** none

### G-119: nothing in make test runs spsa.py or wdl.py

- **Where:** tools/spsa.py:56-73 (gains, draw), 76-82 (play), 171-173 (update); tools/wdl.py:26-40 (load), 56-81 (fit); Makefile, target test
- **What:** no suite imports or starts either tool. A flipped sign in the update, swapped sides in `play`, or a wrong record field in `load` would pass `make test`.
- **Why:** an SPSA run with a flipped sign walks away from good values for hours and looks like one that found nothing. The present code was read and no error was found.
- **Change:** a suite tests/test_tune.py. (1) Factor the update of spsa.py into `step(params, theta, moves, score, rate, gain)`. Call `draw` and `step` in one loop with a fixed judge that lets the side with the larger value win, and expect the value to rise; then turn the judge and expect it to fall; check that min and max clamp. (2) Refuse a resume with another net file (B-107). (3) Make data with `datagen`, call `wdl.load`, and compare score, result, countdown and game count with the records as tests/test_datagen.py reads them; then fit synthetic results drawn from a known model.
- **Evidence:** `grep -rn "spsa\|tools/wdl\|import wdl" tests/ Makefile` finds nothing (MEASURED). A loop of 400 pairs with `draw`, `gains` and a judge that likes the larger value: 80 goes to 115.6, with the sign of the update flipped to 44.4. The fit on synthetic data was run: `x=0.5 a 107.7/107.5 b 80.7/81.2 (fit/true)`.
- **Checked again:** No file under tests/ and no line of the Makefile names spsa.py or tools/wdl.py; test_wdl.py checks the engine only. The box dry run starts spsa.py but not as part of make test. A small loop with draw, gains and a fixed judge moves 80 to 115.6 with the right sign and to 44.4 with the sign flipped, so the proposed check can tell them apart.
- **Status:** CONFIRMED. Medium: a wrong sign costs hours of games and looks like a tuning without a gain; the present sign is right
- **Risk:** none for the engine.
- **Test:** the new suite, a few seconds (ESTIMATE from 4 SPSA pairs in under 1 s).
- **Effort:** 1 h code (ESTIMATE).
- **Depends on:** B-107 for part (2)

### G-120: test_wdl.py passes with the two tables of the model swapped

- **Where:** tests/test_wdl.py:38-70, main; src/search.c:1600, wdl
- **What:** the suite checks sums, order, mates and the colour flip. No value is compared with the model.
- **Why:** swapped tables, a wrong `x` or a wrong countdown only change the numbers. From the start position at depth 7, score 149, in v1.1: correct `wdl 459 468 73`, with the tables swapped `wdl 248 696 56` (6cde631, before the new fit: `561 356 83` and `184 809 7`).
- **Change:** G-06-3.patch, the part for tests/test_wdl.py: compute the expected three numbers in Python from `WDL_BEFORE` and `WDL_AFTER` as read from src/search.c, and compare every `cp` line. No pinned values, so a new fit needs no test change.
- **Evidence:** MEASURED. `p->countdown ? WDL_AFTER : WDL_BEFORE`, rebuilt: the old suite prints `ok build/trapdoor: 539 lines, 115 mates`. The new one passes the correct build and fails the planted one: `cp 206 is 302 694 4, the model says (680, 269, 51)`.
- **Checked again:** With the tables swapped the old suite passes (539 lines, 115 mates). The patched suite passes the right build and fails the swapped one. The same holds on v1.1 with its new tables, where the patch applies without a change: 459 468 73 at the start position, swapped 248 696 56.
- **Status:** CONFIRMED. Low: only the shown chances, not the moves
- **Risk:** if `wdl()` gets another formula, the test must follow in the same commit.
- **Test:** `python3 tests/test_wdl.py build/trapdoor`
- **Effort:** done in the patch.
- **Depends on:** none

### G-121: late move and futility pruning may drop a promotion in place unnoticed

- **Where:** src/search.c:989, only_checks; checked from src/search.c:963, search_check
- **What:** only_checks keeps a promotion in place (`|| IN_PLACE(ml[i])`). No behaviour test notices when that term is removed, so a quiet queen or knight promotion in place is then cut like any late quiet move.
- **Why:** exact turns this pruning off, symmetry sees a symmetric change, bench and tactics have no such position. The same holds for two related plants: see_ge taking the pawn instead of the new piece, and pruning all quiet promotions in place at non-PV nodes.
- **Change:** In search_check, run only_checks on a copy of the quiet list and require that every IN_PLACE move is still there (14 lines with a forward declaration, in the patch). symtest then checks it on every position.
- **Evidence:** MEASURED. Plants `cuts_inplace`, `see_inplace`, `see_prune_inplace_all`: `sym:pass exact:pass tac:pass tacnet:pass mate:pass`. With the new check, correct code: `symtest 10000 games ... 0 failures`, bench 58667. With `cuts_inplace`: `8824 failures`, `only_checks drops a promotion in place`. The check does not cover the two related plants. Over 6,000 boards, `cuts_inplace` changed 11 outputs at depth 5 and 23 at depth 6, but lost no proved mate in up to 3.
- **Checked again:** Without the term in only_checks, symmetry, exact, mate, tactics (both evals), go, multipv and the fuzz pass; only the two small-position hashes change. With the check in search_check the clean build gives 0 failures and the planted one 8,824, and the bench stays 58667. The two related plants were not run.
- **Status:** CONFIRMED. Low: no proved mate was lost in 6,000 boards, and a pinned hash does change
- **Risk:** A deliberate change that prunes these moves must change the check. Bench does not change.
- **Test:** `python3 tests/test_symmetry.py build/trapdoor`
- **Effort:** 10 min code, no extra run time worth naming
- **Depends on:** none

### G-122: `go` on a game that is already drawn is untested

- **Where:** src/uci.c:465 cmd_go
- **What:** Replace the game status test with `result == RES_NONE` and all suites pass: the engine then searches and plays a move after a threefold or with the clock at 100.
- **Why:** After `position startpos moves g1f3 g8f6 f3g1 f6g8 g1f3 g8f6 f3g1 f6g8`, `go depth 3`: clean `bestmove 0000`, planted `bestmove b1c3`.
- **Change:** tests/test_fen.py, next to the "0000 without moves" check: that position, and `8/8/3k4/8/8/2QK4/8/8 w - - 100 80`, both must answer `bestmove 0000`.
- **Evidence:** MEASURED. test_fen, test_go, test_records, test_bench, test_mate passed on the plant; check: clean two times 0000, planted b1c3 and d3c2.
- **Checked again:** With `p->result == RES_NONE` test_fen, test_go, test_records, test_bench, test_mate, test_options, test_multipv and the fuzz pass. The threefold line answers 0000 clean and b1c3 planted, the board with the clock at 100 answers 0000 and d3c2.
- **Status:** CONFIRMED. Low: a GUI normally ends such a game itself
- **Risk:** none, test only
- **Test:** `python3 tests/test_fen.py build/trapdoor`
- **Effort:** 10 min
- **Depends on:** none

### G-123: PartialIter=false is run by no test that can see it

- **Where:** tests/test_options.py:36, main; src/search.c:1792, deepen
- **What:** test_options only sends depth-limited `bench` and `symtest`, which never stop early and never print. So `PartialIter`, `MultiPV`, `UCI_ShowWDL` and the time options have no effect there. Other suites cover all of these but `PartialIter=false`.
- **Why:** docs/testing.md says test_options tries every search option at its other values. For `PartialIter=false` the changed code is never reached by any suite. No wrong result was found: it ran in random mixes with `go nodes` and clock limits without a failure.
- **Change:** in tests/test_options.py, after `bench`, also send `position startpos` and `go nodes 20000` for each setting, and require one `bestmove` per `go` (not `0000`).
- **Evidence:** MEASURED: test_options lists `PartialIter=false` under "same bench as the defaults" for both evals. `grep -rn PartialIter tests` finds nothing (read).
- **Checked again:** test_options.py lists PartialIter=false under the same bench as the defaults for both evals, and no file under tests/ names the option. `go nodes 20000` on the debug build with the option off gives a normal bestmove, so the proposed line works. No fault was found behind it.
- **Status:** CONFIRMED. Low: an option that is on by default, and its other value showed no fault
- **Risk:** none for the engine.
- **Test:** `python3 tests/test_options.py build/trapdoor-debug`.
- **Effort:** 15 min code, under 1 min per run.
- **Depends on:** none

### G-124: no hashfull and seldepth, and long searches are silent between depths

- **Where:** src/search.c:1613-1643 `print_line`; 710-726 `check_stop`
- **What:** An info line comes only when a depth ends, and it has no `hashfull` and no `seldepth`. GUIs show both, and hashfull is how a user sees that Hash is too small.
- **Why:** from the start position with `go movetime 6000`, depth 18 came at 1.07 s, depth 19 at 5.65 s, with nothing in between (4.6 s). In infinite analysis the gaps grow with the depth, and the GUI shows old nodes and nps.
- **Change:** (1) hashfull: count entries with a bound in the first 1,000 slots, print it in `print_line`. Note that `gen` is 0 unless TTBucket is on (search.c:671), so this counts since the last `ucinewgame`; storing `tt_gen` always would give the share of this search, if nothing else reads `gen`. (2) in the main thread print `info nodes N nps N time T hashfull H` once a second when `print` is set; `check_stop` already reads the clock only with a time limit, so read it every 65,536 nodes. (3) seldepth: keep the largest ply in `Search`, updated in `qsearch`.
- **Evidence:** MEASURED gap (6 s search, default options, 1 thread). The rest is read.
- **Checked again:** `go movetime 6000` from the start position: depth 18 at 1.02 s, then nothing until depth 19 at 5.47 s. The source has no hashfull and no seldepth. The design of the change was read, not built.
- **Status:** CONFIRMED. Low: display only, no effect on the moves
- **Risk:** a clock read in the hot path costs speed; compare with tools/speed.py. Bench must stay 58667.
- **Test:** tests/test_go.py: a 3 s search has no gap above 1.5 s between info lines and `0 <= hashfull <= 1000`.
- **Effort:** 30 min, 3 min speed check.
- **Depends on:** none

### G-125: `go searchmoves` and `go mate` are accepted and silently do something else

- **Where:** src/uci.c:432-490 `cmd_go`
- **What:** `searchmoves` ends the parsing, so the moves are ignored and so is every limit after it. `mate N` is read and thrown away, so the normal time plan runs.
- **Why:** from the start position: `go depth 4 searchmoves a2a3` answers `bestmove e2e4` (correct: a2a3). `go searchmoves a2a3 depth 4` runs 0.83 s to a far higher depth and answers d2d4. `go mate 2` stops after 0.93 s like a normal move. A GUI's "analyse only this move" or "find mate" gives a wrong answer without a word.
- **Change:** searchmoves: collect the following tokens that parse as legal moves into `Limits`, keep parsing at the first that does not, and filter the root moves where `is_skipped` is asked (the MultiPV line count then uses the number of allowed moves). mate: `lim.depth = 2 * N + 2` (no time plan, as for `go depth`), stop early when `score >= MATE - 2 * N`. If not built, print `info string` that says the word is not supported.
- **Evidence:** MEASURED, the three outputs above. The behaviour is described in the header of uci.c for searchmoves; the effect for the user is not in hunt.md.
- **Checked again:** Ran all three from the start position: `go depth 4 searchmoves a2a3` answers e2e4, `go searchmoves a2a3 depth 4` runs 1.0 s to depth 18 and answers d2d4, `go mate 2` stops after 1.0 s like a normal move. None prints a message. The header of src/uci.c says that searchmoves is not supported, so only the silence is new.
- **Status:** CONFIRMED. Low: analysis only; at least a message is worth its 5 minutes
- **Risk:** the root filter touches the search; bench and tests/test_multipv.py catch a change without searchmoves. That depth 2N + 2 finds every mate in N with pruning is not checked.
- **Test:** tests/test_go.py: `go depth 4 searchmoves a2a3` gives a2a3; a mate in 2 from tests/test_mate.py with `go mate 2` gives `score mate 2`.
- **Effort:** 1 h, no measuring.
- **Depends on:** none

### G-126: docs/design.md does not know LMRDeep, which is on by default

- **Where:** docs/design.md:157-199 (the option tables); src/search.c:98-103
- **What:** the tables list the M4, M8 and M9 options. LMRDeep (on) and LMRCut, LMRTTCapt, CorrPiece, CorrCont (off) appear nowhere in the file. The text stops at "CorrKing, TTBucket and RepRoot played in M10".
- **Why:** design.md is the description of the search; README.md sends readers to it. A reader would not know that a reduced move can be searched one ply deeper.
- **Change:** add a short M10 table with the five options, what each does (the comments at src/search.c:98-103) and its verdict (docs/results.md). Add one line for the nine numbers that tools/spsa.py tuned without a gain.
- **Evidence:** `grep -n 'LMRDeep\|LMRCut\|CorrPiece\|CorrCont\|LMRTTCapt' docs/design.md` prints nothing (run).
- **Checked again:** grep for LMRDeep, LMRCut, LMRTTCapt, CorrPiece and CorrCont in docs/design.md prints nothing, also in v1.1. The numbers for the tuning (LMRBase, SEEQuiet, AspWindow and others) are missing there too.
- **Status:** CONFIRMED. Low: text only
- **Risk:** none.
- **Test:** none.
- **Effort:** 10 min.
- **Depends on:** none

### G-127: docs/testing.md gives the wrong worker default for timed matches

- **Where:** docs/testing.md:340-341; tools/match.py:406-408 real_time, :469
- **What:** it says speed changes use `go movetime 100` "with half the cores as workers (`--workers` defaults to all cores but one)". match.py now defaults to half the cores for `movetime` and for a real clock, and to cores - 1 only otherwise.
- **Why:** the reader thinks that half the cores must be set by hand, or that a default run was done with cores - 1. The workers are part of the instrument.
- **Change:** "`--workers` defaults to half the cores here, and on a real clock; else to all cores but one".
- **Evidence:** MEASURED with cpu_limit patched to 8: `--clock 5+0` gives workers 4, `--go "go movetime 100"` 4, `--go "go nodes 5"` 7. The help text at tools/match.py:429 says the same.
- **Checked again:** docs/testing.md still says that --workers defaults to all cores but one, also in v1.1. With 8 cores match.py takes 4 workers for `go movetime 100` and for a real clock, and 7 for `go nodes 5`.
- **Status:** CONFIRMED. Low: text only, the tool does the right thing
- **Risk:** none.
- **Test:** none.
- **Effort:** 2 min.
- **Depends on:** none

### G-128: Windows does not build, and only three missing library functions are in the way

- **Where:** src/search.c:363 and :396, tt_resize and search_threads; src/nnue.c:190 and :192, load; src/search.c:1616, :1641 and :1959; src/uci.c:477 and :776
- **What:** MinGW has no `aligned_alloc`, `flockfile` or `funlockfile`. With a 14-line src/compat.h (`_aligned_malloc`, `_aligned_free`, `_lock_file`, `_unlock_file`) the whole engine compiles and links. README says there is no Windows build, so this is a missing port, not a fault.
- **Why:** Windows users cannot run the engine. `tools/texel.c:488` also needs a replacement for `sysconf`.
- **Change:** G-07-2.patch (compat.h, and every `free` of an aligned block becomes `aligned_free`: tt, threads, ft_own, count_row). Build: `x86_64-w64-mingw32-gcc -std=gnu11 -O3 -DNDEBUG -flto -march=haswell -static -o trapdoor.exe src/*.c -DNET_FILE=... src/net.S -lpthread -lm`.
- **Evidence:** MEASURED: unpatched, MinGW GCC 16.1 stops in nnue.c, search.c, uci.c on those names. Patched, it links a trapdoor.exe (5 MB) with two harmless -Wsign-compare warnings (src/datagen.c:82, src/uci.c gen_check). Patched macOS build: bench 58667, perftbench 14272527. The .exe was NOT run (no Windows, no wine).
- **Checked again:** MinGW GCC stops on aligned_alloc, flockfile and funlockfile in nnue.c, search.c and uci.c. With the patch it links a program of 5 MB. The patched macOS build gives bench 58667 and perftbench 14272527. The Windows program was not run.
- **Status:** CONFIRMED. Low: a missing port that README names, not a fault
- **Risk:** MinGW GCC has a known problem with 32-byte stack alignment for AVX on Win64. No aligned ymm move to the stack was seen in the disassembly, but only a run settles it: `bench`, `perftbench` and tests/test_nnue.py on Windows, before any release.
- **Test:** a `windows-latest` job with MSYS2 that builds and compares both signatures.
- **Effort:** 30 min code with the job; no measuring time.
- **Depends on:** none (the job fits next to G-114)

### G-129: the play page can only play from the start, and nothing can be taken out

- **Where:** tools/play.py:138-145 `Session.new`, 162-172 `undo`, 178 `engine_move`, 231 `do_POST`; tools/play.html (side panel)
- **What:** The page has no field for a FEN or a move list, no button that copies the game, and no way to let the engine analyse without playing. `/api/state` already sends `fen` and the UCI `moves`, but the page shows only the moves in chess notation, which no tool reads back.
- **Why:** an interesting position from a game (for example just before the drop) cannot be tried on the only board that shows this variant, and a game played on the page is lost with the next "New game".
- **Change:** (1) a "Copy game" button that copies `position startpos moves ` + `S.moves` and `S.fen`; (2) `/api/new` takes `fen` and `moves`, kept in `Session` and used in `push`, `undo` and `Engine.think` in place of `td.START_FEN`; a text field for them; (3) later an "Analyse" button that searches the current position without moving.
- **Evidence:** read, not run.
- **Checked again:** Read play.py and play.html: a session always starts from the start position, `fen` is sent but never used by the page, and the moves show only as a list in chess notation. There is no copy button and no field for a position. Nothing was run.
- **Status:** PLAUSIBLE. Low: a missing feature of the play page
- **Risk:** `undo` rebuilds the game from `td.START_FEN` (play.py:167) and must use the same start. tests have no play page suite (read).
- **Test:** call the Session methods directly: new from a FEN, push, undo, compare the FEN.
- **Effort:** 1 h, no measuring.
- **Depends on:** G-113 if the field should accept PGN

## Order of work

1. **Speed, one evening of code, no match:** S-101, S-105, S-102, S-104, S-107, S-106, then S-109, S-110, S-111 and S-112. One commit each, bench and perftbench after every one, and one speed run on the Mac at the end. S-105 needs two more nets in tests/test_nnue.py first. S-103 is a text change. Leave out S-108, S-113, S-114 and S-115: nothing above the noise.
2. **Tests that guard young code, half a day, no match:** G-103, G-101 with G-102, G-107 with G-108 and G-121, G-109, G-116. Do them before any change to the search: today only the bench number would notice such an error.
3. **Match tools:** B-106 and B-107 with G-119, then G-104 with G-111. At the moment an unattended match can hang.
4. **The box plan, before the next rental:** decide on the reference engine (G-115), then B-101, B-103 and B-104 in one go.
5. **The match instrument, changed once:** I-101. After it no old result may be pooled with a new one.
6. **Search matches, each behind its own option:** I-109, I-107, I-104, I-110, I-102, I-106, I-108, B-102, I-103. Then I-113.
7. **The next net:** N-101 as the judge, then N-103 and N-104, then N-102 and after it N-105. The match of N-120 needs no training and fits in between.
8. **Small repairs at any time:** B-108, B-110, B-111, B-112, B-105, G-112, G-114, G-126, G-127, I-122.
9. **Low value:** I-111, I-116, I-117, I-124 to I-126, N-124, N-127, N-129.

S-116 is a small patch for the trainer and can go in at any time. Entries that are not named here can wait.

**Can go together:** steps 1 to 4 need no match. Search options that pass can share one real-clock match. G-101 and G-102 share their test data.

**Exclude each other**

| Choose one | Why |
|---|---|
| N-105, N-106 | two ways to make the net cheaper after the drop |
| N-107, N-108 | two ways to a wider net |
| N-112, N-128 | N-112 removes the rim rows that N-128 uses |
| N-115, N-128 | two ways to the same information at countdown 1 |
| I-115, I-123 | they act largely on the same moves |
| I-118, I-119 | the tables make the eval term unnecessary |
| the three patches of S-106 | the same change three times; `S-04-9.patch` or `S-05-4.patch` has the guard for old AMD processors |

N-105, N-106, N-107, N-108, N-116 and N-127 all use the same free field of the net header. N-107, N-112 to N-115, N-124, N-125 and N-128 each call themselves feature set 2. Only one of each group can go in as it is.

**Better on a rented box:** the search matches and the real-clock match after them, the full data of N-104 (5.5 h on the M5 Pro, ESTIMATE) and N-118 (11.8 h on the M5 Pro). The rest is short on the Mac.

## The three best net designs

| | N-103 | N-104 | N-105 |
|---|---|---|---|
| Idea | a cleaner training target: later scores of the game, almost no weight on the result | training positions from inside the search | half the width after the drop |
| Layers | as now | as now | 256 before the drop, 128 after |
| File | 4,414,544 bytes | 4,414,544 bytes | 3,021,904 bytes |
| Cost per evaluation | as now | as now | 52 % of the operations after the drop (ESTIMATE) |
| Engine change | none | none in the normal build | src/nnue.c and src/nnue.h |
| New data | none | 5.9M labels for the test, 60M for the full net | none |
| Why it may work | error of the target 11.74 today, 5.96 with the change (MEASURED, round 3) | the net is 2.2 times as wrong on such positions, the hand-written eval only 1.3 times (MEASURED) | 13 to 15 % fewer instructions per node (MEASURED) |
| Main risk | the judge of the target is the present net | accuracy lost on normal positions | a weaker late half, where 85 % of the evaluations are |
| Kill test | about 10 min | about 45 min | 21 min without training, then about 30 min |
| Elo | unknown | unknown | unknown |

**Recommendation: N-103 first, judged with N-101.** It needs no engine change and no new data, the control net b3n exists, and a second check on other positions found the same order of the targets. N-104 goes well with it, since both change only what the net learns from. N-105 is separate: its first step is a match without any training, which shows the most the speed could be worth.

## Refuted

The full entries, so that nobody has to work them out a second time.

| ID | Claim | Reason |
|---|---|---|
| B-109 | the info lines do not name the move that PartialIter plays | The output is as described (last line d3h7, then bestmove g2g3), but it is known and documented: docs/design.md:137-139 says of `PartialIter` that no info line shows that move. The patch works, so it can stay as a small wish for the play page, not as a new bug. |
| I-105 | the centipawn margins were accepted with v12k200; b2n needs wider ones | The scale is right: over 1,200 positions b2n gives 1.41, 1.26, 1.23 and 1.47 times the mean absolute score of v12k200 (countdown 13-24, 5-12, 1-4, 0). But the tuning that the finding asks for as a fallback has been done with b2n: 30,000 SPSA pairs moved MarginPct from 80 to 81. A simulation of the same SPSA rule says it would have ended near 98 (+/- 4) if 105 were worth 4 Elo, and near 92 (+/- 5) if it were worth 2. |
| I-112 | the 64 cp cap cuts a fifth to two fifths of all corrections, but a larger cap is not better | The SPSA run of 23.12.2026 tuned CorrCap in 30,000 pairs with b2n and moved it the other way, from 64 to 42. A simulation of the same rule ends near 99 (+/- 10) if 128 were worth 4 Elo and near 75 (+/- 13) for 1 Elo. The share of clipped corrections depends on how full the table is: 19 % with a cleared table at depth 10, 29 % at depth 12, 34 % when it carries over between positions. |
| N-126 | a second, small net (H 64) where one side is far ahead in material | Ran `gate_check` again and got the same table: with 300 cp more material the nets disagree at least as often as elsewhere, so a clear position is not an easy one. The limit is not usable either: b1sc, a full-size net trained from zero and better than v12k200, disagrees with b2n in 26.8 % there against the limit of 13.7 %. The number measures common origin as much as quality, so any small net from zero fails. |

### B-109: the info lines do not name the move that PartialIter plays

- **Where:** src/search.c:1789-1797, deepen
- **What:** When time or nodes end inside an iteration, `PartialIter` replaces the best move but prints no info line for it. The last `info depth` line shows the pv and score of another move.
- **Why:** `position fen r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 11`, `go nodes 11903`: the last line is `depth 11 score cp 0 ... pv d3h7 g8h7 d1c2 h7h8`, then `bestmove g2g3`. Correct: the last line starts with g2g3. tools/play.py takes score and pv from the last info line, so the play page and any GUI show the line of a move that was not played. B-13 of docs/hunt.md is about which move is chosen, not about this output.
- **Change:** B-07-1.patch: `Search` gets `int root_score`, set at ply 0 where `pv[0]` is written. In the `PartialIter` branch of `deepen`, if `print` and `S->found.depth`, call `print_line` with depth `d`, `root_score` and the one-move pv. The score can be a lower bound; `lowerbound` is not printed, as for no other line.
- **Evidence:** MEASURED. `go nodes N` with the position above, N from 2,000 to 200,000 in steps of 3,301: bestmove differs from the last pv in 2 of 60 runs (0 of 60 from the start position). With the patch, N 11903 ends with `depth 12 score cp 25 ... pv g2g3`, `bestmove g2g3`. Patched build (with B-110): bench 58667, perftbench 14272527, tests/test_go.py, test_multipv.py and test_options.py pass.
- **Checked again:** The output is as described (last line d3h7, then bestmove g2g3), but it is known and documented: docs/design.md:137-139 says of `PartialIter` that no info line shows that move. The patch works, so it can stay as a small wish for the play page, not as a new bug.
- **Status:** REFUTED. Low: cosmetic, 2 of 60 runs in one position by the finding's own count, and documented
- **Risk:** a tool that expects each depth to be complete sees a one-move pv. test_go.py and test_multipv.py pass.
- **Test:** in tests/test_go.py, run the position and node count above (hand or built-in net, fixed by the test) and require that the first pv move of the last `info depth` line equals bestmove.
- **Effort:** 10 min code, no match.
- **Depends on:** none

### I-105: the centipawn margins were accepted with v12k200; b2n needs wider ones

- **Where:** src/search.c:250-260, RFP_MARGIN, FUT_MARGIN, DELTA_MARGIN, FUT_STEP (MarginPct, line 110)
- **What:** b2n scores on a wider centipawn scale than v12k200, and MarginPct=80 was confirmed with v12k200. From this the finding concluded that the matching value for b2n is about 85 to 105.
- **Why:** 4,000 positions of data/v2, not in check: mean absolute static eval 671 (b2n) against 515 (v12k200), ratio 1.30; countdown 13-24: 1.56; countdown 5-12 and 1-4: 1.25; after the drop: 1.29. On 1,562 quiet and close positions the mean distance from static eval to a depth 8 search is 144 against 115 cp (before the drop 115 against 82), at depth 2 it is 87 against 61. With the old net 65 was close to beating 80 (+2.71 +/- 2.38), so the matching value for b2n is about 85 to 105. tools/box_plan.py lists MarginPct for SPSA, but no tuning run is recorded in docs/results.md. The WDL fit in src/search.c was also made with v12k200.
- **Change:** play MarginPct=105. If it passes, make it the default and pin bench again. If it fails, run SPSA on MarginPct together with DeltaVal (I-106), SingMargin, AspWindow and CorrCap, which are also in centipawns.
- **Evidence:** MEASURED: mean absolute static eval of b2n over that of v12k200 is 1.2 to 1.5 in every phase, in two samples. MarginPct=105 gives bench 73988 and 19 to 21 % more nodes per position (geometric mean). Against it: the SPSA run of 23.12.2026 played 30,000 pairs with b2n and moved MarginPct from 80 to 81. A simulation of the rule in tools/spsa.py (8 runs per case, one parameter, a parabola for the Elo) ends at 98 +/- 4 if 105 is worth 4 Elo more than 80, and at 92 +/- 5 for 2 Elo.
- **Checked again:** The scale is right: over 1,200 positions b2n gives 1.41, 1.26, 1.23 and 1.47 times the mean absolute score of v12k200 (countdown 13-24, 5-12, 1-4, 0). But the tuning that the finding asks for as a fallback has been done with b2n: 30,000 SPSA pairs moved MarginPct from 80 to 81. A simulation of the same SPSA rule says it would have ended near 98 (+/- 4) if 105 were worth 4 Elo, and near 92 (+/- 5) if it were worth 2.
- **Status:** REFUTED. No gain to expect; a gain of 1 to 2 Elo is not excluded
- **Risk:** more nodes per depth. Bench changes; tests/test_bench.py and the signature catch it.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt MarginPct=105 --clock 2+0.02 --nodes-time 1000 --workers 0 --sprt 0 4 --pairs 10000`
- **Effort:** code 2 min; up to 42 min on the M5 Pro (docs/hunt.md: 12.5 min per 3,000 pairs, ESTIMATE since b2n)
- **Depends on:** none

### I-112: the 64 cp cap cuts a fifth to two fifths of all corrections, but a larger cap is not better

- **Where:** src/search.c:485, corrected (option CorrCap, src/search.c:178)
- **What:** The applied correction is clipped at +-64 cp, and the entries often hold more. The finding proposed CorrCap=128.
- **Why:** At main search evals the unclipped sum is above 64 cp in 39 to 41 % of cases, above 128 in 22 to 24 %, above 256 in 8 to 9 %. A larger cap brought the corrected eval closer to the search result before and after the drop. It acts on RFP, futility, null move and quiescence stand pat, so only a match can tell.
- **Change:** No code for the test: `CorrCap=128`. If it passes, set `opt_corr_cap = 128` in src/search.c:107, update the status text at line 178, the row in docs/design.md:176 and the bench signatures.
- **Evidence:** MEASURED: unclipped sum above 64 cp at 19 % of the main search evals (cleared table, depth 10), 29 % (cleared, depth 12), 34 % (table kept between positions) and 39 to 41 % in the first count. In shadow tables a larger cap brought the corrected eval closer to the search score, which is a proxy. Against it: 30,000 SPSA pairs with b2n moved CorrCap from 64 to 42 (campaigns/m10_spsa.json). If 128 were worth 2 Elo more, a simulation of that rule ends at 84 +/- 12.
- **Checked again:** The SPSA run of 23.12.2026 tuned CorrCap in 30,000 pairs with b2n and moved it the other way, from 64 to 42. A simulation of the same rule ends near 99 (+/- 10) if 128 were worth 4 Elo and near 75 (+/- 13) for 1 Elo. The share of clipped corrections depends on how full the table is: 19 % with a cleared table at depth 10, 29 % at depth 12, 34 % when it carries over between positions.
- **Status:** REFUTED. No gain to expect from a larger cap
- **Risk:** A larger correction can push RFP or null move over the fixed margins. An entry filled by a lost-king score (up to 512 cp) acts more strongly, so CorrKing (NULL at cap 64) may matter then. tests/test_tactics.py and tests/test_symmetry.py cover breakage.
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --a-opt CorrCap=128 --clock 2+0.02 --nodes-time 1000 --workers 0 --pairs 10000 --sprt 0 4`. If it passes, try 192 against 128, then a real clock.
- **Effort:** code none; up to 42 min per match (the figure of docs/hunt.md for this instrument, ESTIMATE).
- **Depends on:** none

### N-126: a second, small net (H 64) where one side is far ahead in material

- **Where:** src/eval.c:250 `eval`, src/nnue.c (one global net), src/search.c:1067 and 1246 (callers)
- **What:** two nets. If the difference in material is at least 300 cp, the small one answers. If its score then lies near zero, the large one is asked after all.
- **Why:** 51.9 % of the evaluations have such a difference, and in 94 % of these the score of `b2n` is above 400 cp (MEASURED). There a coarse answer may do.
- **Change:** `Net nets[2]` in src/nnue.c, each with its own `NNState`. In `nnue_eval_kept`: material difference (100 / 300 / 320 / 480 / 900) of at least 300, then the small net; below 250 cp in size, the large net. Both numbers are first guesses. A file of format 2 holds both nets.
- **Design:**

  ```
  large: (11 x 768 -> 256) x 2 -> 16 -> 32 -> 1, 8 stacks    as now
  small: (11 x 768 ->  64) x 2 -> 16 -> 32 -> 1, 8 stacks    563,464 weights, 1,111,376 bytes
  ```
  Together 5.5 MB. The small net takes 1,155 instructions per evaluation in place of 2,619 (MEASURED, walking through games) and 2,048 multiply-adds in the first small layer in place of 8,192. For the whole engine about 11 % fewer instructions at a limit of 300 and 7 % at 500, before the second questions and the longer way back to the large net's sums (ESTIMATE: 0.57 evaluations per node x share x 1,464). tools/nnuedata.c and tools/train.py need no change: `--hidden 64` exists. Data: the pack of the newest round.
- **Kill test:** no engine code needed.
  `python3 tools/train.py run data/b3.pack --name s64 --hidden 64 --factor --epochs 8`, at most 10 min (ESTIMATE: 0.91M positions per second, measured with H 256), then
  `python3 tools/gate_check.py build/dump nets/s64_XXXXXXXXXXXX.nnue` (N-07-3.patch, about 15 s; `build/dump` is the engine built with `-DEVAL_DUMP`).
  It asks the net about positions from real searches and counts how often its score is on the other side of beta than that of `b2n`. Kill it if that is above 13.7 % in the column "300". That is the value of `b1ft`, which lost to `b2n` by 12.86 +/- 6.48 Elo. If only the scale is wrong, correct the header field `scale` and ask again.
- **Evidence:** MEASURED with gate_check.py, 324,060 evaluations in a null window:

  | Net | All | Material 300 | 500 | 900 |
  |---|---|---|---|---|
  | share of the evaluations | 100 % | 51.9 % | 32.2 % | 15.2 % |
  | `b3ft` (+2.78 +/- 6.43 Elo against b2n) | 3.70 % | 3.89 % | 4.24 % | 4.73 % |
  | `b3n` (-4.17 +/- 6.22) | 5.64 % | 5.54 % | 5.74 % | 6.28 % |
  | `b1ft` (b2n won by 12.86 +/- 6.48) | 11.46 % | 13.74 % | 14.96 % | 18.01 % |
  | `v12k200` | 21.57 % | 26.12 % | 26.19 % | 28.68 % |

  So a clear position is not an easy one here. The nets disagree there as often or more, because the windows of the search move along with the score. That speaks against the idea, and the test is cheap.
- **Checked again:** Ran `gate_check` again and got the same table: with 300 cp more material the nets disagree at least as often as elsewhere, so a clear position is not an easy one. The limit is not usable either: b1sc, a full-size net trained from zero and better than v12k200, disagrees with b2n in 26.8 % there against the limit of 13.7 %. The number measures common origin as much as quality, so any small net from zero fails.
- **Status:** REFUTED. Not worth building; the reason given for it is wrong by its own measurement
- **Risk:** two scales in one search tree, and the correction history learns from both. More cache use. tests/test_nnue.py must run on both nets, and symtest catches a gate that depends on the colour
- **Test:** `python3 tools/match.py build/trapdoor build/trapdoor --openings openings/trapdoor_2-6_seed3_bal200.epd --pairs 5000 --clock 5+0.05 --a-opt EvalFile=nets/dual.nnue --b-opt EvalFile=nets/b2n_f7bba62ca0b1.nnue`
- **Effort:** kill test 15 min. Only if it passes: 3 to 4 h of code, a match of about 3.5 h (ESTIMATE)
- **Depends on:** the two-net code of N-01-1.patch would save part of the work. Do N-106 first, it needs no second set of sums
