# Making a release

1. The tree is clean and pushed, and `make test` passes.
2. Raise `VERSION` in `src/uci.c`, commit and push. `id name` shows it.
3. `sh tools/freeze.sh HEAD vX.Y` keeps this engine for later matches. Add its row to
   the table in `docs/testing.md`.
4. `make dist` builds `build/trapdoor-X.Y-macos.tar.gz`, one file for Apple Silicon
   and Intel, with the browser pages.
5. Unpack it into an empty directory and run `trapdoor bench` there, also with
   `arch -x86_64`. Both must print the number in `tests/bench_signature.txt`.
   Start `python3 tools/play.py` there too and play a move, in a normal browser with an
   ad blocker: v1.3 was tested only without one, and its pages stayed empty.
6. Tag the commit `vX.Y`, push the tag, and publish the file with the notes on GitHub.
7. Download it from GitHub again and compare its SHA-256.

The notes have one headline, a block with Elo, SPRT, games, base and bench, and then
what this release changed and its known limits. Elo comes with its error, from a match
against the frozen engine of the release before.
