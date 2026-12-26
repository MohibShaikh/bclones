// For save_test.py. MODE=run runs $RUN right before the first swap, and with KILL the program dies
// right after it. WHEN is the number of the swap, if it isn't the first. MODE=keep edits the kept file right before the swap. MODE=gone lets a new
// file land right before it, and removes its name before bclones can put it back.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
// While bclones works on a file, the system lets nobody open it for writing. So a command that isn't done
// after a second goes on beside bclones.
static int run(const char *what) {
    char *c = strdup(what);
    unsetenv("LD_PRELOAD");
    pid_t p = fork();
    if (!p) execl("/bin/sh", "sh", "-c", c, (char *)0), _exit(127);
    for (int i = 0; i < 100; i++, usleep(10000)) if (waitpid(p, 0, WNOHANG)) return 0;
    return 1;
}
// AT=syncfs runs $RUN before the first flush of a disk instead. That is after delete has compared.
static int at_flush(void) { const char *a = getenv("AT"); return a && !strcmp(a, "syncfs"); }
int syncfs(int fd) {
    static int (*real)(int), done;
    if (!real) real = dlsym(RTLD_NEXT, "syncfs");
    if (at_flush() && !done++) run(getenv("RUN"));
    return real(fd);
}
int renameat2(int a, const char *x, int b, const char *y, unsigned f) {
    static int (*real)(int, const char *, int, const char *, unsigned);
    static int n;
    if (!real) real = dlsym(RTLD_NEXT, "renameat2");
    const char *m = at_flush() ? "none" : getenv("MODE");
    n++;
    if (n == (getenv("WHEN") ? atoi(getenv("WHEN")) : 1) && !strcmp(m, "run")) run(getenv("RUN"));
    if (n == 1 && !strcmp(m, "keep")) run("printf EDITED > \"$KEEP\"");
    if (n == 1 && !strcmp(m, "gone")) { char t[4096]; snprintf(t, sizeof t, "%s.n", y); FILE *k = fopen(t, "w"); fputs("NEW FILE", k); fclose(k); rename(t, y); }
    if (n == 2 && !strcmp(m, "gone")) unlink(y);
    int r = real(a, x, b, y, f);
    if (getenv("KILL")) kill(getpid(), 9);
    return r;
}
