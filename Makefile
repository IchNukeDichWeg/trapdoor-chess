# TrapDoorEngine build and test entry points.
#
#   make release    optimized build for this machine      -> build/trapdoor
#   make portable   optimized build, no CPU-specific flags -> build/trapdoor-portable
#   make debug      asserts on, -O1 -g                     -> build/trapdoor-debug
#   make sanitize   address + undefined sanitizers         -> build/trapdoor-sanitize
#   make race       thread sanitizer                       -> build/trapdoor-race
#   make plain      release without the net's vector code  -> build/trapdoor-plain
#   make pgo        profile-guided build (bench and a net) -> build/trapdoor-pgo (clang only)
#   make dist       the macOS release file, for Apple Silicon and Intel -> build/*.tar.gz
#   make texel      the eval tuner (tools/texel.c)         -> build/texel
#   make relabel    new labels and tree positions (tools/relabel.c) -> build/relabel
#   make nnuedata   training positions for tools/train.py   -> build/libnnuedata.so
#   make test       every correctness suite; run before each commit
#                   (add each new suite under tests/ to this target)
#   make test-full  everything in test, deeper on the debug build, 50,000 fuzz games
#
# Build variants are separate targets, not variables, so nothing about the
# build depends on the environment.

CC      := cc
PYTHON  := python3
SRCS    := $(wildcard src/*.c)
# the net in use; src/net.S builds it into the engine
NET     := nets/r100rold_ce36e5e5f8f8.nnue
NETOBJ  := -DNET_FILE='"$(NET)"' src/net.S
NETDEP  := src/net.S $(NET) Makefile   # the Makefile too: another NET is another engine
HDRS    := $(wildcard src/*.h)
BUILD   := build

ARCH := $(shell uname -m)
ifeq ($(ARCH),arm64)
  NATIVE := -mcpu=native
else ifeq ($(ARCH),aarch64)
  NATIVE := -mcpu=native
else
  NATIVE := -march=native
endif

# gnu11 and not c11: glibc hides clock_gettime, nanosleep and strdup from c11
WARN    := -std=gnu11 -Wall -Wextra -Wshadow -Wno-unused-parameter
OPT     := -O3 -DNDEBUG -flto
LDLIBS  := -lpthread -lm

# Apple clang must merge with its own llvm-profdata (behind xcrun); a Homebrew
# llvm-profdata on PATH can write a profile version Apple clang rejects.
ifeq ($(shell uname -s),Darwin)
  PROFDATA := xcrun llvm-profdata
else
  PROFDATA := llvm-profdata
endif

.PHONY: all dist release portable debug sanitize race plain pgo texel relabel nnuedata test test-full test-avx2 clean no-src

all: release

no-src:
	@if [ -z "$(SRCS)" ]; then echo "no C sources in src/ yet"; exit 1; fi

release: no-src $(BUILD)/trapdoor
portable: no-src $(BUILD)/trapdoor-portable
debug: no-src $(BUILD)/trapdoor-debug
sanitize: no-src $(BUILD)/trapdoor-sanitize
plain: no-src $(BUILD)/trapdoor-plain
race: no-src $(BUILD)/trapdoor-race

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/trapdoor: $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) $(OPT) $(NATIVE) -o $@ $(SRCS) $(NETOBJ) $(LDLIBS)

$(BUILD)/trapdoor-portable: $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) $(OPT) -o $@ $(SRCS) $(NETOBJ) $(LDLIBS)

$(BUILD)/trapdoor-plain: $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) $(OPT) $(NATIVE) -DNN_PLAIN -o $@ $(SRCS) $(NETOBJ) $(LDLIBS)

$(BUILD)/trapdoor-debug: $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) -O1 -g -o $@ $(SRCS) $(NETOBJ) $(LDLIBS)

$(BUILD)/trapdoor-sanitize: $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) -O1 -g -fno-omit-frame-pointer \
		-fsanitize=address,undefined -fno-sanitize-recover=undefined \
		-o $@ $(SRCS) $(NETOBJ) $(LDLIBS)

# two threads that touch the same memory without atomics stop this build
$(BUILD)/trapdoor-race: $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) -O1 -g -fsanitize=thread -o $@ $(SRCS) $(NETOBJ) $(LDLIBS)

# One file with both architectures. The baselines are the M1 and an Intel Mac with
# AVX2; without them the net would run in its plain C version, which is slower.
VERSION := $(shell sed -n 's/^\#define VERSION "\(.*\)".*/\1/p' src/uci.c)
DISTDIR := trapdoor-$(VERSION)-macos
dist: no-src $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) $(OPT) -mmacosx-version-min=11.0 -arch arm64 -mcpu=apple-m1 -o $(BUILD)/dist-arm64 $(SRCS) $(NETOBJ) $(LDLIBS)
	$(CC) $(WARN) $(OPT) -mmacosx-version-min=11.0 -arch x86_64 -mavx2 -mbmi -mbmi2 -mpopcnt -o $(BUILD)/dist-x86_64 $(SRCS) $(NETOBJ) $(LDLIBS)
	rm -rf $(BUILD)/$(DISTDIR)
	mkdir $(BUILD)/$(DISTDIR)
	lipo -create -output $(BUILD)/$(DISTDIR)/trapdoor $(BUILD)/dist-arm64 $(BUILD)/dist-x86_64
	strip -x $(BUILD)/$(DISTDIR)/trapdoor
	codesign --force --sign - $(BUILD)/$(DISTDIR)/trapdoor
	cp LICENSE README.md $(BUILD)/$(DISTDIR)/
	mkdir -p $(BUILD)/$(DISTDIR)/tools/web $(BUILD)/$(DISTDIR)/oracle
	cp $(addprefix tools/,play.py pgn.py simulate.py match.py sprt.py cores.py) $(BUILD)/$(DISTDIR)/tools/
	cp $$(git ls-files tools/web) $(BUILD)/$(DISTDIR)/tools/web/
	cp oracle/trapdoor.py $(BUILD)/$(DISTDIR)/oracle/
	tar -C $(BUILD) --uid 0 --gid 0 --uname '' --gname '' --no-xattrs -czf $(BUILD)/$(DISTDIR).tar.gz $(DISTDIR)
	rm -f $(BUILD)/dist-arm64 $(BUILD)/dist-x86_64

texel: $(BUILD)/texel

$(BUILD)/texel: tools/texel.c $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) $(OPT) $(NATIVE) -o $@ tools/texel.c $(filter-out src/main.c,$(SRCS)) $(NETOBJ) $(LDLIBS)

relabel: $(BUILD)/relabel

$(BUILD)/relabel: tools/relabel.c $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) $(OPT) $(NATIVE) -DTREE_HOOK -o $@ tools/relabel.c $(filter-out src/main.c,$(SRCS)) $(NETOBJ) $(LDLIBS)

nnuedata: $(BUILD)/libnnuedata.so

$(BUILD)/libnnuedata.so: tools/nnuedata.c $(SRCS) $(HDRS) $(NETDEP) | $(BUILD)
	$(CC) $(WARN) $(OPT) $(NATIVE) -fPIC -shared -o $@ tools/nnuedata.c \
		$(filter-out src/main.c,$(SRCS)) $(NETOBJ) $(LDLIBS)

# Clang PGO: instrumented build, a training run with and without a net
# (tools/pgo_script.py says why it needs one), merged profile, final build.
# An error in its output stops the build. Its own output name, so a benchmark of
# build/trapdoor is never silently the PGO binary. The bench signature must equal
# the release one.
pgo: no-src | $(BUILD)
	rm -f $(BUILD)/*.profraw $(BUILD)/trapdoor.profdata
	$(CC) $(WARN) $(OPT) $(NATIVE) -fprofile-instr-generate \
		-o $(BUILD)/trapdoor-instr $(SRCS) $(NETOBJ) $(LDLIBS)
	$(PYTHON) tools/pgo_script.py > $(BUILD)/pgo.uci
	LLVM_PROFILE_FILE=$(BUILD)/pgo-%p.profraw $(BUILD)/trapdoor-instr < $(BUILD)/pgo.uci > $(BUILD)/pgo.out
	@! grep -E "info string (error|unknown command)" $(BUILD)/pgo.out
	$(PROFDATA) merge -output=$(BUILD)/trapdoor.profdata $(BUILD)/*.profraw
	$(CC) $(WARN) $(OPT) $(NATIVE) -fprofile-instr-use=$(BUILD)/trapdoor.profdata \
		-o $(BUILD)/trapdoor-pgo $(SRCS) $(NETOBJ) $(LDLIBS)
	rm -f $(BUILD)/trapdoor-instr $(BUILD)/*.profraw

# Gates (docs/testing.md): oracle suite, FEN input checks, perft, divide
# parity with the oracle, 10,000-game fuzz with the debug (asserts) and
# sanitize builds alongside release, bench signature on all three builds,
# match runner scoring checked game by game against the oracle.
TEST_BUILDS := $(BUILD)/trapdoor $(BUILD)/trapdoor-debug $(BUILD)/trapdoor-sanitize

# The AVX2 code of src/nnue.c, which no other build on an arm64 Mac compiles. Rosetta
# runs it, so this checks results and not speed.
test-avx2: no-src $(BUILD)/trapdoor | $(BUILD)
	@if [ "$$(uname -sm)" = "Darwin arm64" ] && arch -x86_64 /usr/bin/true 2>/dev/null; then \
		$(CC) -arch x86_64 -mavx2 -mbmi -mbmi2 -mpopcnt $(WARN) $(OPT) -o $(BUILD)/trapdoor-avx2 $(SRCS) $(NETOBJ) $(LDLIBS) && \
		$(PYTHON) tests/test_nnue.py $(BUILD)/trapdoor-avx2 $(BUILD)/trapdoor && \
		$(PYTHON) tests/test_bench.py $(BUILD)/trapdoor-avx2; \
	else echo "avx2: skipped, this needs an arm64 Mac with Rosetta"; fi

test: release debug sanitize race plain texel relabel nnuedata
	$(PYTHON) oracle/test_trapdoor.py
	$(PYTHON) tools/sprt.py --selftest
	for b in $(TEST_BUILDS); do $(PYTHON) tests/test_fen.py $$b || exit 1; done
	$(PYTHON) tests/test_perft.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_perft.py $(BUILD)/trapdoor-debug --quick
	$(PYTHON) tests/test_perft.py $(BUILD)/trapdoor-sanitize --quick
	$(PYTHON) tests/test_divide.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_divide.py $(BUILD)/trapdoor-debug --quick
	$(PYTHON) tests/test_divide.py $(BUILD)/trapdoor-sanitize --quick
	$(PYTHON) tests/fuzz.py $(TEST_BUILDS)
	$(PYTHON) tests/test_bench.py $(TEST_BUILDS)
	$(PYTHON) tests/test_match.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_campaign.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_symmetry.py $(TEST_BUILDS)
	$(PYTHON) tests/test_tactics.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_tactics.py $(BUILD)/trapdoor-sanitize
	$(PYTHON) tests/test_tactics.py $(BUILD)/trapdoor --opt 'EvalFile=<builtin>' --may-miss 3
	$(PYTHON) tests/test_datagen.py $(TEST_BUILDS)
	$(PYTHON) tests/test_texel.py $(BUILD)/trapdoor $(BUILD)/texel
	$(PYTHON) tests/test_nnue.py $(TEST_BUILDS) $(BUILD)/trapdoor-plain
	$(PYTHON) tests/test_traindata.py $(BUILD)/trapdoor $(BUILD)/libnnuedata.so $(BUILD)/relabel
	$(PYTHON) tests/test_records.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_netfile.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_runner.py $(BUILD)/trapdoor
	$(MAKE) test-avx2
	$(PYTHON) tests/test_threads.py $(BUILD)/trapdoor $(BUILD)/trapdoor-debug $(BUILD)/trapdoor-race
	$(PYTHON) tests/test_go.py $(BUILD)/trapdoor $(BUILD)/trapdoor-debug $(BUILD)/trapdoor-race
	$(PYTHON) tests/test_mate.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_endings.py $(BUILD)/trapdoor $(BUILD)/trapdoor-debug
	$(PYTHON) tests/test_exact.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_clock.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_options.py $(BUILD)/trapdoor-debug
	$(PYTHON) tests/test_multipv.py $(TEST_BUILDS) $(BUILD)/trapdoor-race
	$(PYTHON) tests/test_wdl.py $(TEST_BUILDS)
	$(PYTHON) tests/test_play.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_pgn.py $(BUILD)/trapdoor

# Everything in test, longer: the oracle's --full mode, full-depth perft and
# divide on the debug build, 50,000 fuzz games.
test-full: release debug sanitize race plain texel relabel nnuedata
	$(PYTHON) oracle/test_trapdoor.py --full
	$(PYTHON) tools/sprt.py --selftest
	for b in $(TEST_BUILDS); do $(PYTHON) tests/test_fen.py $$b || exit 1; done
	$(PYTHON) tests/test_perft.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_perft.py $(BUILD)/trapdoor-debug
	$(PYTHON) tests/test_perft.py $(BUILD)/trapdoor-sanitize --quick
	$(PYTHON) tests/test_divide.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_divide.py $(BUILD)/trapdoor-debug
	$(PYTHON) tests/test_divide.py $(BUILD)/trapdoor-sanitize --quick
	$(PYTHON) tests/fuzz.py --games 50000 $(TEST_BUILDS)
	$(PYTHON) tests/test_bench.py $(TEST_BUILDS)
	$(PYTHON) tests/test_match.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_campaign.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_symmetry.py $(TEST_BUILDS)
	$(PYTHON) tests/test_tactics.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_tactics.py $(BUILD)/trapdoor-sanitize
	$(PYTHON) tests/test_tactics.py $(BUILD)/trapdoor --opt 'EvalFile=<builtin>' --may-miss 3
	$(PYTHON) tests/test_datagen.py $(TEST_BUILDS)
	$(PYTHON) tests/test_texel.py $(BUILD)/trapdoor $(BUILD)/texel
	$(PYTHON) tests/test_nnue.py $(TEST_BUILDS) $(BUILD)/trapdoor-plain
	$(PYTHON) tests/test_traindata.py $(BUILD)/trapdoor $(BUILD)/libnnuedata.so $(BUILD)/relabel
	$(PYTHON) tests/test_records.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_netfile.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_runner.py $(BUILD)/trapdoor
	$(MAKE) test-avx2
	$(PYTHON) tests/test_threads.py $(BUILD)/trapdoor $(BUILD)/trapdoor-debug $(BUILD)/trapdoor-race
	$(PYTHON) tests/test_go.py $(BUILD)/trapdoor $(BUILD)/trapdoor-debug $(BUILD)/trapdoor-race
	$(PYTHON) tests/test_mate.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_endings.py $(BUILD)/trapdoor $(BUILD)/trapdoor-debug
	$(PYTHON) tests/test_exact.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_clock.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_options.py $(BUILD)/trapdoor-debug
	$(PYTHON) tests/test_multipv.py $(TEST_BUILDS) $(BUILD)/trapdoor-race
	$(PYTHON) tests/test_wdl.py $(TEST_BUILDS)
	$(PYTHON) tests/test_play.py $(BUILD)/trapdoor
	$(PYTHON) tests/test_pgn.py $(BUILD)/trapdoor

clean:
	rm -rf $(BUILD)
