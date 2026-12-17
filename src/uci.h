#pragma once
#include <stdint.h>
#include "position.h"

void uci_init(void);
int uci_command(char *line);   /* 0 on quit */
uint64_t perft(const Pos *p, int depth);
