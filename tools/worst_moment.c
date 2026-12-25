// For save_test.py. MODE=run runs $RUN right before the first swap, and with KILL the program dies
// right after it. WHEN is the number of the swap, if it isn't the first. MODE=keep edits the kept file right before the swap. MODE=gone lets a new
// file land right before it, and removes its name before bclones can put it back.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
// AT=syncfs runs $RUN before the first flush of a disk instead. That is after delete has compared.
static int at_flush(void) { const char *a = getenv("AT"); return a && !strcmp(a, "syncfs"); }
int syncfs(int fd) {
    static int (*real)(int), done;
    if (!real) real = dlsym(RTLD_NEXT, "syncfs");
    if (at_flush() && !done++) { char *c = strdup(getenv("RUN")); unsetenv("LD_PRELOAD"); if (system(c)) done++; }
    return real(fd);
}
int renameat2(int a, const char *x, int b, const char *y, unsigned f) {
    static int (*real)(int, const char *, int, const char *, unsigned);
    static int n;
    if (!real) real = dlsym(RTLD_NEXT, "renameat2");
    const char *m = at_flush() ? "none" : getenv("MODE");
    n++;
    if (n == (getenv("WHEN") ? atoi(getenv("WHEN")) : 1) && !strcmp(m, "run")) { char *c = strdup(getenv("RUN")); unsetenv("LD_PRELOAD"); if (system(c)) n += 100; }
    if (n == 1 && !strcmp(m, "keep")) { FILE *k = fopen(getenv("KEEP"), "w"); fputs("EDITED", k); fclose(k); }
    if (n == 1 && !strcmp(m, "gone")) { char t[4096]; snprintf(t, sizeof t, "%s.n", y); FILE *k = fopen(t, "w"); fputs("NEW FILE", k); fclose(k); rename(t, y); }
    if (n == 2 && !strcmp(m, "gone")) unlink(y);
    int r = real(a, x, b, y, f);
    if (getenv("KILL")) kill(getpid(), 9);
    return r;
}
