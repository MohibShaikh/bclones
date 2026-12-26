// For the tests on a Mac, which has no strace. Loaded into bclones, INJECT=call,call:SIGNAL:N sends it
// the signal at the Nth of each of these calls, before the call does anything.
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>
static void at(const char *call, atomic_int *seen) {
    const char *want = getenv("INJECT"), *sig = want ? strchr(want, ':') : 0, *when = sig ? strchr(sig + 1, ':') : 0;
    if (!when) return;
    size_t n = strlen(call);
    for (const char *p = want; p < sig; p += strcspn(p, ",:") + 1)
        if (strcspn(p, ",:") == n && !strncmp(p, call, n)) {
            if (atomic_fetch_add(seen, 1) + 1 != atoi(when + 1)) return;
            if (strncmp(sig + 1, "SIGKILL", 7)) { raise(sig[4] == 'I' ? SIGINT : SIGTERM); return; }
            kill(getpid(), SIGKILL);
            pause();
        }
}
#define HOOK(name, ret, args, pass) \
    static ret my_##name args { static atomic_int seen; at(#name, &seen); return name pass; } \
    __attribute__((used, section("__DATA,__interpose"))) static const struct { const void *to, *from; } hook_##name = {(const void *)my_##name, (const void *)name};
HOOK(renameatx_np, int, (int a, const char *x, int b, const char *y, unsigned f), (a, x, b, y, f))
HOOK(unlinkat, int, (int d, const char *p, int f), (d, p, f))
HOOK(unlink, int, (const char *p), (p))
HOOK(rmdir, int, (const char *p), (p))
HOOK(mkdir, int, (const char *p, mode_t m), (p, m))
HOOK(mkdirat, int, (int d, const char *p, mode_t m), (d, p, m))
HOOK(symlinkat, int, (const char *t, int d, const char *p), (t, d, p))
HOOK(linkat, int, (int a, const char *x, int b, const char *y, int f), (a, x, b, y, f))
HOOK(link, int, (const char *x, const char *y), (x, y))
HOOK(rename, int, (const char *x, const char *y), (x, y))
HOOK(sync_volume_np, int, (const char *p, int f), (p, f))
HOOK(utimensat, int, (int d, const char *p, const struct timespec t[2], int f), (d, p, t, f))
HOOK(futimens, int, (int d, const struct timespec t[2]), (d, t))
HOOK(fchmod, int, (int d, mode_t m), (d, m))
HOOK(fchown, int, (int d, uid_t u, gid_t g), (d, u, g))
HOOK(write, ssize_t, (int d, const void *b, size_t n), (d, b, n))
static int my_openat(int d, const char *p, int f, ...) {
    static atomic_int seen;
    va_list l;
    va_start(l, f);
    int m = f & O_CREAT ? va_arg(l, int) : 0;
    va_end(l);
    at("openat", &seen);
    return openat(d, p, f, m);
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *to, *from; } hook_openat = {(const void *)my_openat, (const void *)openat};
// fsync of strace: here a flush of one file is a call of fcntl.
static int my_fcntl(int d, int what, ...) {
    static atomic_int seen;
    va_list l;
    va_start(l, what);
    void *x = va_arg(l, void *);
    va_end(l);
    if (what == F_FULLFSYNC) at("fsync", &seen);
    return fcntl(d, what, x);
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *to, *from; } hook_fcntl = {(const void *)my_fcntl, (const void *)fcntl};
