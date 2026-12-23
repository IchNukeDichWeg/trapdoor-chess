/* search.h -- iterative deepening PVS with quiescence and a TT. */
#pragma once
#include "position.h"

#define MAX_PLY 128
#define MATE 32000
#define MATE_BOUND (MATE - MAX_PLY)   /* |score| above this is a mate score */

typedef struct {
    int depth;            /* 0 = no limit */
    uint64_t nodes;       /* 0 = no limit */
    int movetime;         /* ms, 0 = none */
    int wtime, btime, winc, binc, movestogo;   /* ms; wtime/btime < 0 = none */
    int infinite;         /* no time limit, also when no other limit is set */
    /* another thread ends the search by raising *stopped to id or more; NULL = never */
    const _Atomic uint64_t *stopped;
    uint64_t id;
} Limits;

typedef struct {
    Move best;
    int score, depth;
    uint64_t nodes;
} SearchResult;

void search_init(void);
void tt_resize(int mb);
/* how many threads search, 1 to SEARCH_MAX_THREADS. Only one thread gives the same
 * search every time. 0 = no memory, nothing changed. */
#define SEARCH_MAX_THREADS 128
/* for a thread that searches: a frame of search() is about 10 kB, and the
 * default stack of a thread on macOS only 512 kB */
#define SEARCH_STACK (16 << 20)
int search_threads(int n);
int search_thread_count(void);
void search_clear(void);   /* TT, history, killers: a new game */
void search_print_options(void);   /* the toggles, as UCI option lines */
void wdl(const Pos *p, int score, int *w, int *d, int *l);   /* permille, side to move */
/* 1 = name is a search option (applied, or an error printed), 0 = not one;
 * names match without regard to case, as UCI asks */
int search_set_option(const char *name, const char *value);

/* symtest: do the shortcuts for the quiet moves ml of p agree with the long
 * way? NULL, or what is wrong. */
const char *search_check(const Pos *p, const Move *ml, int n);

/* hist[0..n] is the game so far, hist[n] the position to search.
 * print: send info lines. */
SearchResult search_run(const Pos *hist, int n, const Limits *lim, int print);
/* tests: the score of a search without pruning, and in *want plain minimax */
int search_exact(const Pos *p, int depth, int *want);
