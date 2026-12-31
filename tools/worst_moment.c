// For save_test.py. MODE=run runs $RUN right before the first swap, and with KILL the program dies
// right after it. WHEN is the number of the swap, if it isn't the first. MODE=keep edits the kept file right before the swap. MODE=gone lets a new
// file land right before it, and removes its name before bclones can put it back.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
// While bclones works on a file, the system lets nobody open it for writing. So a command that isn't done
// after a second goes on beside bclones.
static int run(const char *what) {
    char *c = strdup(what);
    unsetenv("LD_PRELOAD"), unsetenv("DYLD_INSERT_LIBRARIES");
    pid_t p = fork();
    if (!p) execl("/bin/sh", "sh", "-c", c, (char *)0), _exit(127);
    for (int i = 0; i < 100; i++, usleep(10000)) if (waitpid(p, 0, WNOHANG)) return 0;
    return 1;
}
// AT=syncfs runs $RUN before the first flush of a disk instead. That is after delete has compared.
static int at_flush(void) { const char *a = getenv("AT"); return a && !strcmp(a, "syncfs"); }
static void before_flush(void) { static int done; if (at_flush() && !done++) run(getenv("RUN")); }
static void before_swap(const char *y) {
    static int n;
    const char *m = at_flush() || !getenv("MODE") ? "none" : getenv("MODE");
    n++;
    if (n == (getenv("WHEN") ? atoi(getenv("WHEN")) : 1) && !strcmp(m, "run")) run(getenv("RUN"));
    if (n == 1 && !strcmp(m, "keep")) run("printf EDITED > \"$KEEP\"");
    if (n == 1 && !strcmp(m, "gone")) { char t[4096]; snprintf(t, sizeof t, "%s.n", y); FILE *k = fopen(t, "w"); fputs("NEW FILE", k); fclose(k); rename(t, y); }
    if (n == 2 && !strcmp(m, "gone")) unlink(y);
}
// AFTER=N runs $RUN right after the Nth swap.
static int after_swap(int r) { static int n; const char *a = getenv("AFTER"); if (a && ++n == atoi(a)) run(getenv("RUN")); if (getenv("KILL")) kill(getpid(), 9); return r; }
#ifdef __APPLE__
#include <sys/stat.h>
static int my_rename(int a, const char *x, int b, const char *y, unsigned f) { before_swap(y); return after_swap(renameatx_np(a, x, b, y, f)); }
static int my_sync(const char *p, int f) { before_flush(); return sync_volume_np(p, f); }
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *to, *from; } hooks[] = {{(const void *)my_rename, (const void *)renameatx_np}, {(const void *)my_sync, (const void *)sync_volume_np}};
#else
int syncfs(int fd) { static int (*real)(int); if (!real) real = dlsym(RTLD_NEXT, "syncfs"); before_flush(); return real(fd); }
// LINK=N runs $RUN before the Nth link.
static void before_link(void) { static int n; const char *l = getenv("LINK"); if (l && ++n == atoi(l)) run(getenv("RUN")); }
int link(const char *x, const char *y) { static int (*real)(const char *, const char *); if (!real) real = dlsym(RTLD_NEXT, "link"); before_link(); return real(x, y); }
int linkat(int a, const char *x, int b, const char *y, int f) { static int (*real)(int, const char *, int, const char *, int); if (!real) real = dlsym(RTLD_NEXT, "linkat"); before_link(); return real(a, x, b, y, f); }
int renameat2(int a, const char *x, int b, const char *y, unsigned f) {
    static int (*real)(int, const char *, int, const char *, unsigned);
    if (!real) real = dlsym(RTLD_NEXT, "renameat2");
    before_swap(y);
    return after_swap(real(a, x, b, y, f));
}
// With NO_LEASE the system can't keep others from writing, as on a Mac.
int fcntl(int fd, int what, ...) {
    static int (*real)(int, int, void *);
    if (!real) real = dlsym(RTLD_NEXT, "fcntl");
    if (what == F_SETLEASE && getenv("NO_LEASE")) { errno = EINVAL; return -1; }
    va_list l;
    va_start(l, what);
    void *x = va_arg(l, void *);
    va_end(l);
    return real(fd, what, x);
}
#endif
