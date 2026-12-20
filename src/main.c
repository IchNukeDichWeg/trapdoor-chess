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
        uci_finish();
        return 0;
    }
    while (fgets(line, sizeof line, stdin)) {
        size_t n = strlen(line);
        if (n == sizeof line - 1 && line[n - 1] != '\n') {
            /* longer than the buffer: drop the rest of the line, one error,
             * so its tail never runs as a second command */
            int c;
            while ((c = getchar()) != EOF && c != '\n')
                ;
            printf("info string error input line longer than %zu bytes\n",
                   sizeof line - 2);
            fflush(stdout);
            continue;
        }
        if (!uci_command(line))
            break;
    }
    uci_finish();
    return 0;
}
