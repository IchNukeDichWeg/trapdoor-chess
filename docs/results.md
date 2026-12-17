# Measured results

Every measurement, newest last. Elo always with its error margin; a test
that stopped at an SPRT bound gives a verdict, not an effect size. Runs from
different instruments are never pooled.

| Date | Machine | Instrument | What | Result |
|------|---------|------------|------|--------|
| 17.12.2026 | Apple M5 Pro, macOS 27.2.1, Python 3.14.8 | wall clock | `make test` (oracle suite) | all checks pass, 3.5 s |
| 17.12.2026 | Apple M5 Pro, macOS 27.2.1, Python 3.14.8 | wall clock | `make test-full` (oracle suite `--full`) | all checks pass, 7.9 s |
