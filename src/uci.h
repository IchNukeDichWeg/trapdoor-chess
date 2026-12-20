#pragma once
#include <stdint.h>
#include "position.h"

void uci_init(void);
int uci_command(char *line);   /* 0 on quit */
void uci_finish(void);         /* the end of the input: wait for the search, end an infinite one */
uint64_t perft(const Pos *p, int depth);
