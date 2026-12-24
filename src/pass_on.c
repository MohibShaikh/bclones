// Becomes the real fclones: execv() on the first "fclones" on PATH that isn't this program.
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

// args: count NUL-terminated strings, one after the other. Returns an errno, or never.
int32_t bclones_pass_on(const char *args, size_t len, uint64_t count) {
    const char *path = getenv("PATH");
    struct stat self, st;
    char **argv = calloc(count + 2, sizeof *argv), file[4096];
    if (!argv) return ENOMEM;
    // Two copies of bclones that are both called fclones would hand over to each other forever.
    if (getenv("BCLONES_PASSED_ON")) return ENOENT;
    if (!path || stat("/proc/self/exe", &self)) return ENOENT;
    const char *end = args + len;
    argv[0] = "fclones";
    for (uint64_t i = 0; i < count && args < end; i++, args += strlen(args) + 1) argv[i + 1] = (char *)args;
    while (*path) {
        size_t n = strcspn(path, ":");
        // Empty and relative entries would run a program from the current directory.
        if (n && path[0] == '/' && n + sizeof "/fclones" <= sizeof file) {
            memcpy(file, path, n);
            strcpy(file + n, "/fclones");
            if (!stat(file, &st) && S_ISREG(st.st_mode) && !access(file, X_OK) && (st.st_dev != self.st_dev || st.st_ino != self.st_ino)) {
                argv[0] = file;
                signal(SIGPIPE, SIG_DFL);
                setenv("BCLONES_PASSED_ON", "1", 1);
                execv(file, argv);
                return errno;
            }
        }
        path += n;
        if (*path) path++;
    }
    return ENOENT;
}

// Raises the soft limit of open files as far as allowed, and answers what it is now.
uint64_t bclones_open_files(void) {
    struct rlimit r;
    if (getrlimit(RLIMIT_NOFILE, &r)) return 64;
    if (r.rlim_cur < r.rlim_max) {
        rlim_t was = r.rlim_cur;
        r.rlim_cur = r.rlim_max;
        if (setrlimit(RLIMIT_NOFILE, &r)) r.rlim_cur = was;
    }
    return r.rlim_cur;
}
