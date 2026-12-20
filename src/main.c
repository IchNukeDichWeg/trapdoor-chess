/* main.c -- TrapDoorEngine entry point.
 *   trapdoor            UCI loop on stdin
 *   trapdoor bench      runs one command (the arguments joined) and exits */
#include <stdio.h>
#include <string.h>
#include "position.h"
#include "search.h"
#include "uci.h"

int main(int argc, char **argv)
{
    static char line[1 << 16];
    pos_init();
    search_init();
    uci_init();
    if (argc > 1) {
        line[0] = 0;
        for (int i = 1; i < argc; i++) {
            if (i > 1)
                strncat(line, " ", sizeof line - strlen(line) - 1);
            strncat(line, argv[i], sizeof line - strlen(line) - 1);
        }
        uci_command(line);
        return 0;
    }
    uci_loop();
    return 0;
}
