// For save_test.py. Loaded into bclones, it replaces a file right before bclones swaps it.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static void intrude(const char *b) {
    static unsigned n, seed = 7;
    pthread_mutex_lock(&lock);
    if (rand_r(&seed) % 100 < 45) {
        char tmp[4096];
        snprintf(tmp, sizeof tmp, "%s.intruder", b);
        FILE *f = fopen(tmp, "w"), *log = fopen(getenv("INTRUDER_LOG"), "a");
        fprintf(f, "intruder %u", ++n), fclose(f), rename(tmp, b);
        fprintf(log, "%u\t%s\n", n, b), fclose(log);
    }
    pthread_mutex_unlock(&lock);
}
#ifdef __APPLE__
static int my_rename(int a, const char *x, int b, const char *y, unsigned f) { intrude(y); return renameatx_np(a, x, b, y, f); }
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *to, *from; } hook = {(const void *)my_rename, (const void *)renameatx_np};
#else
int renameat2(int ad, const char *a, int bd, const char *b, unsigned flags) {
    static int (*real)(int, const char *, int, const char *, unsigned);
    if (!real) real = dlsym(RTLD_NEXT, "renameat2");
    intrude(b);
    return real(ad, a, bd, b, flags);
}
#endif
