#pragma once
#include <stdint.h>
#include "position.h"

void uci_init(void);
int uci_command(char *line);   /* 0 on quit */
void uci_loop(void);           /* reads stdin until quit or its end */
uint64_t perft(const Pos *p, int depth);
