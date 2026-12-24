// Becomes the real fclones: execv() on the first "fclones" on PATH that isn't this program.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/xattr.h>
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

// Whether two open files have different extended attributes, such as labels and access lists.
// Not knowing counts as different, and so do capabilities, which only root can give back.
int32_t bclones_xattrs_differ(int32_t a, int32_t b) {
    char names[4096], other[4096], va[4096], vb[4096];
    ssize_t n = flistxattr(a, names, sizeof names), m = flistxattr(b, other, sizeof other);
    if (n < 0 && errno == ENOTSUP) n = 0;
    if (m < 0 && errno == ENOTSUP) m = 0;
    if (n < 0 || n != m) return 1;
    for (char *p = names; p < names + n; p += strlen(p) + 1) {
        if (!strcmp(p, "security.capability")) return 1;
        ssize_t x = fgetxattr(a, p, va, sizeof va), y = fgetxattr(b, p, vb, sizeof vb);
        if (x < 0 || x != y || memcmp(va, vb, (size_t)x)) return 1;
    }
    return 0;
}

// Swaps two names in one step. Both are NUL-terminated. Returns an errno, or 0.
int32_t bclones_exchange(const char *a, size_t a_len, const char *b, size_t b_len) {
    (void)a_len, (void)b_len;
    return renameat2(AT_FDCWD, a, AT_FDCWD, b, RENAME_EXCHANGE) ? errno : 0;
}

// Gives a file a name that must be free. Both are NUL-terminated. Returns an errno, or 0.
int32_t bclones_rename_free(const char *a, size_t a_len, const char *b, size_t b_len) {
    (void)a_len, (void)b_len;
    return renameat2(AT_FDCWD, a, AT_FDCWD, b, RENAME_NOREPLACE) ? errno : 0;
}

// Gives a new file the extended attributes of another, and takes away others that it got from its
// folder. Returns an errno, or 0. The system sets security labels by itself.
int32_t bclones_copy_xattrs(int32_t from, int32_t to) {
    char names[4096], value[4096];
    ssize_t n = flistxattr(to, names, sizeof names);
    if (n < 0 && errno != ENOTSUP) return errno;
    for (char *p = names; n > 0 && p < names + n; p += strlen(p) + 1)
        if (strncmp(p, "security.", 9) && fgetxattr(from, p, 0, 0) < 0 && fremovexattr(to, p)) return errno;
    n = flistxattr(from, names, sizeof names);
    if (n < 0) return errno == ENOTSUP ? 0 : errno;
    for (char *p = names; p < names + n; p += strlen(p) + 1) {
        ssize_t v = fgetxattr(from, p, value, sizeof value);
        if (v < 0) return errno;
        if (fsetxattr(to, p, value, (size_t)v, 0) && strncmp(p, "security.", 9)) return errno;
    }
    return 0;
}

// Gives a file the owner and group of another. Returns an errno, or 0.
int32_t bclones_copy_owner(int32_t from, int32_t to) {
    struct stat a, b;
    if (fstat(from, &a) || fstat(to, &b)) return errno;
    if (a.st_uid == b.st_uid && a.st_gid == b.st_gid) return 0;
    return fchown(to, a.st_uid, a.st_gid) ? errno : 0;
}

static volatile sig_atomic_t stopping;
static void stop(int signal) { (void)signal; stopping = 1; }

// From now on, Ctrl-C and the like only set a mark, so that work ends between two files.
void bclones_catch_stop(void) {
    struct sigaction a = {.sa_handler = stop, .sa_flags = SA_RESTART};
    sigaction(SIGINT, &a, 0), sigaction(SIGTERM, &a, 0), sigaction(SIGHUP, &a, 0);
}
int32_t bclones_stopping(void) { return stopping; }

int32_t bclones_sync(int32_t fd) { return fsync(fd) ? errno : 0; }

// Waits until everything on the file system of `path` is on the disk. Returns an errno, or 0.
int32_t bclones_sync_disk(const char *path, size_t len) {
    (void)len;
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return errno;
    int code = syncfs(fd) ? errno : 0;
    close(fd);
    return code;
}

// Whether `path` is on an overlay, as in a container. Files of its lower layers can't be freed.
int32_t bclones_on_overlay(const char *path, size_t len) {
    (void)len;
    struct statfs f;
    return !statfs(path, &f) && f.f_type == 0x794c7630;
}

// Whether a folder has a name that starts with `start`.
int32_t bclones_has_start(const char *path, size_t len, const char *start, size_t start_len) {
    (void)len;
    DIR *d = opendir(path);
    int32_t found = 0;
    for (struct dirent *e; d && !found && (e = readdir(d));) found = !strncmp(e->d_name, start, start_len - 1);
    if (d) closedir(d);
    return found;
}

// Reads the symbolic link `name`, which ends in a zero byte, in folder `dir`. Answers the length
// of the target, or -1.
int64_t bclones_read_link(int32_t dir, const char *name, size_t len, char *to, size_t room) {
    (void)len;
    return readlinkat(dir, name, to, room);
}
