// Becomes the real fclones: execv() on the first "fclones" on PATH that isn't this program.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/openat2.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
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

// Whether the C library and the system agree on the processor. A 64-bit ARM can say that it is a 32-bit
// one, and then Blood would open folders with the wrong flags.
int32_t bclones_cpu_known(void) {
#ifdef __aarch64__
    struct utsname u;
    return !uname(&u) && (!strcmp(u.machine, "aarch64") || !strcmp(u.machine, "arm64"));
#else
    return 1;
#endif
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
    // What is made under a temporary name gets its permissions later, and has to be ours until then.
    umask(077);
    sigaction(SIGINT, &a, 0), sigaction(SIGTERM, &a, 0), sigaction(SIGHUP, &a, 0);
}
int32_t bclones_stopping(void) { return stopping; }

// Appends to a log and waits for the disk. If that fails, the log is as it was. Returns an errno, or 0.
int32_t bclones_append(int32_t fd, const char *data, size_t len) {
    struct stat s;
    if (fstat(fd, &s)) return errno;
    int code = 0;
    for (size_t at = 0; at < len && !code;) {
        ssize_t n = write(fd, data + at, len - at);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) code = n ? errno : EIO;
        else at += (size_t)n;
    }
    if (!code && fsync(fd)) code = errno;
    if (code && !ftruncate(fd, s.st_size)) fsync(fd);
    return code;
}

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

// ---- For `delete` and its undo. No part of a path may be a symbolic link, so nothing leads
// elsewhere if somebody changes a folder in the meantime. Paths are full, and NUL-terminated.

// Opens the folder that `path` is in. Returns -errno if that fails, or if a link is in the way.
static int parent_of(const char *path, const char **leaf) {
    if (!strcmp(path, "/")) { *leaf = "."; int top = open("/", O_PATH | O_DIRECTORY | O_CLOEXEC); return top < 0 ? -errno : top; }
    const char *cut = strrchr(path, '/');
    if (!cut || !cut[1]) return -EINVAL;
    *leaf = cut + 1;
    size_t n = cut == path ? 1 : (size_t)(cut - path);
    char *dir = strndup(path, n);
    if (!dir) return -ENOMEM;
    struct open_how how = {.flags = O_PATH | O_DIRECTORY | O_CLOEXEC, .resolve = RESOLVE_NO_SYMLINKS};
    int fd = (int)syscall(SYS_openat2, AT_FDCWD, dir, &how, sizeof how);
    if (fd < 0 && (errno == ENOSYS || errno == EPERM || errno == ENAMETOOLONG)) {
        // An older kernel, or a container that forbids the call: one folder after the other.
        fd = open("/", O_PATH | O_DIRECTORY | O_CLOEXEC);
        for (char *at = 0, *p = strtok_r(dir, "/", &at); p && fd >= 0; p = strtok_r(0, "/", &at)) {
            int next = openat(fd, p, O_PATH | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC), code = errno;
            close(fd);
            fd = next;
            errno = code;
        }
    }
    int code = errno;
    free(dir);
    return fd < 0 ? -code : fd;
}

int32_t bclones_parent(const char *path, size_t len) {
    const char *leaf;
    (void)len;
    return parent_of(path, &leaf);
}

// Runs `call` with the open parent `d` and the last part `leaf` of `path`. Answers an errno, or 0.
#define IN_PARENT(path, call) \
    const char *leaf; \
    int d = parent_of(path, &leaf); \
    if (d < 0) return -d; \
    int code = (call) ? errno : 0; \
    close(d); \
    return code

// Gives `path` another name in the same folder, which must be free.
int32_t bclones_move_beside(const char *path, size_t len, const char *name, size_t name_len) {
    (void)len, (void)name_len;
    IN_PARENT(path, renameat2(d, leaf, d, name, RENAME_NOREPLACE));
}
int32_t bclones_remove(const char *path, size_t len, int32_t folder) {
    (void)len;
    IN_PARENT(path, unlinkat(d, leaf, folder ? AT_REMOVEDIR : 0));
}
// The same for a folder that is open already, which may have been moved since. All answer an errno.
int32_t bclones_move_in(int32_t d, const char *a, size_t a_len, const char *b, size_t b_len) {
    (void)a_len, (void)b_len;
    return renameat2(d, a, d, b, RENAME_NOREPLACE) ? errno : 0;
}
int32_t bclones_remove_in(int32_t d, const char *a, size_t a_len) {
    (void)a_len;
    return unlinkat(d, a, 0) ? errno : 0;
}
int32_t bclones_make_folder(const char *path, size_t len, uint32_t mode) {
    (void)len;
    IN_PARENT(path, mkdirat(d, leaf, mode));
}
int32_t bclones_make_link(const char *to, size_t to_len, const char *path, size_t len) {
    (void)to_len, (void)len;
    IN_PARENT(path, symlinkat(to, d, leaf));
}
int32_t bclones_set_times(const char *path, size_t len, int64_t sec, int64_t nsec) {
    (void)len;
    struct timespec t[2] = {{.tv_sec = sec, .tv_nsec = nsec}, {.tv_sec = sec, .tv_nsec = nsec}};
    IN_PARENT(path, utimensat(d, leaf, t, AT_SYMLINK_NOFOLLOW));
}
int32_t bclones_set_owner(const char *path, size_t len, uint32_t uid, uint32_t gid) {
    (void)len;
    struct stat s;
    IN_PARENT(path, fstatat(d, leaf, &s, AT_SYMLINK_NOFOLLOW) || ((s.st_uid != uid || s.st_gid != gid) && fchownat(d, leaf, uid, gid, AT_SYMLINK_NOFOLLOW)));
}

// A second name for the file at `from`.
int32_t bclones_join(const char *from, size_t from_len, const char *path, size_t len) {
    (void)from_len;
    const char *a;
    int f = parent_of(from, &a);
    if (f < 0) return -f;
    const char *leaf;
    (void)len;
    int d = parent_of(path, &leaf), code = d < 0 ? -d : linkat(f, a, d, leaf, 0) ? errno : 0;
    if (d >= 0) close(d);
    close(f);
    return code;
}

// Opens a file, never a link. Returns -errno if that fails.
int32_t bclones_open(const char *path, size_t len, int32_t flags, uint32_t mode) {
    (void)len;
    const char *leaf;
    int d = parent_of(path, &leaf);
    if (d < 0) return d;
    int fd = openat(d, leaf, flags | O_NOFOLLOW | O_CLOEXEC, mode), code = errno;
    close(d);
    return fd < 0 ? -code : fd;
}

// Where the link at `path` leads. Answers the length, or -errno.
int64_t bclones_link_at(const char *path, size_t len, char *to, size_t room) {
    (void)len;
    const char *leaf;
    int d = parent_of(path, &leaf);
    if (d < 0) return d;
    ssize_t n = readlinkat(d, leaf, to, room);
    int code = errno;
    close(d);
    return n < 0 ? -code : n;
}

int32_t bclones_set_folder_mode(const char *path, size_t len, uint32_t mode) {
    int fd = bclones_open(path, len, O_RDONLY | O_DIRECTORY, 0);
    if (fd < 0) return -fd;
    int code = fchmod(fd, mode) ? errno : 0;
    close(fd);
    return code;
}

// Why a folder can't be emptied, removed and made again: 1 for extended attributes, such as an
// access list, 2 if it can't be written, 0 if it can. The system sets the label of SELinux itself.
int32_t bclones_folder_trouble(const char *path, size_t len) {
    const char *leaf;
    int d = parent_of(path, &leaf);
    if (d < 0) return 2;
    int no = faccessat(d, leaf, W_OK | X_OK, AT_EACCESS);
    close(d);
    if (no) return 2;
    int fd = bclones_open(path, len, O_RDONLY | O_DIRECTORY, 0);
    if (fd < 0) return 2;
    struct statx x;
    int fixed = !statx(fd, "", AT_EMPTY_PATH, STATX_BASIC_STATS, &x) && (x.stx_attributes & (STATX_ATTR_IMMUTABLE | STATX_ATTR_APPEND));
    char names[4096];
    ssize_t n = flistxattr(fd, names, sizeof names);
    int found = n < 0 && errno != ENOTSUP;
    for (char *p = names; n > 0 && p < names + n; p += strlen(p) + 1) if (strcmp(p, "security.selinux")) found = 1;
    close(fd);
    return fixed ? 2 : found;
}

// Whether something in the folder can get another name, or go.
int32_t bclones_can_change(const char *path, size_t len) {
    (void)len;
    const char *leaf;
    int d = parent_of(path, &leaf);
    if (d < 0) return 0;
    struct statx x;
    int fine = !faccessat(d, leaf, W_OK | X_OK, AT_EACCESS) && !statx(d, leaf, AT_SYMLINK_NOFOLLOW, STATX_BASIC_STATS, &x) && !(x.stx_attributes & (STATX_ATTR_IMMUTABLE | STATX_ATTR_APPEND));
    close(d);
    return fine;
}

// A number for the extended attributes of an open file, 0 if it has none. And whether it is marked as
// unchangeable.
uint64_t bclones_attrs_of(int32_t fd) {
    char names[4096], value[4096];
    ssize_t n = flistxattr(fd, names, sizeof names);
    if (n < 0) return errno != ENOTSUP;
    uint64_t all = 0;
    for (char *p = names; p < names + n; p += strlen(p) + 1) {
        if (!strcmp(p, "security.selinux")) continue;
        ssize_t v = fgetxattr(fd, p, value, sizeof value);
        uint64_t h = 14695981039346656037u ^ (uint64_t)v;
        for (char *q = p; *q; q++) h = (h ^ (unsigned char)*q) * 1099511628211u;
        for (ssize_t i = 0; i < v; i++) h = (h ^ (unsigned char)value[i]) * 1099511628211u;
        // The order of the names means nothing.
        all += h | 1;
    }
    return n && !all ? 1 : all;
}
// Takes away what a new file got from its folder, such as an access list. Returns an errno, or 0.
int32_t bclones_clear_xattrs(int32_t fd) {
    char names[4096];
    ssize_t n = flistxattr(fd, names, sizeof names);
    if (n < 0) return errno == ENOTSUP ? 0 : errno;
    for (char *p = names; p < names + n; p += strlen(p) + 1)
        if (strncmp(p, "security.", 9) && fremovexattr(fd, p)) return errno;
    return 0;
}
int32_t bclones_is_fixed(int32_t fd) {
    struct statx x;
    return !statx(fd, "", AT_EMPTY_PATH, STATX_BASIC_STATS, &x) && (x.stx_attributes & (STATX_ATTR_IMMUTABLE | STATX_ATTR_APPEND));
}

// The same for a new folder.
int32_t bclones_plain_folder(const char *path, size_t len) {
    int fd = bclones_open(path, len, O_RDONLY | O_DIRECTORY, 0);
    if (fd < 0) return -fd;
    int code = bclones_clear_xattrs(fd);
    close(fd);
    return code;
}

// Whether this user can give a new file to this owner and group.
int32_t bclones_can_give(uint32_t uid, uint32_t gid) {
    if (geteuid() == 0) return 1;
    if (uid != geteuid()) return 0;
    if (gid == getegid()) return 1;
    static gid_t groups[65536];
    int n = getgroups(65536, groups);
    for (int i = 0; i < n; i++) if (groups[i] == gid) return 1;
    return 0;
}

// Writes `data` at `at`, but leaves holes where 4096 bytes in a row are zero.
int32_t bclones_write_holes(int32_t fd, const char *data, size_t len, uint64_t at) {
    static const char zero[4096];
    for (size_t i = 0; i < len;) {
        size_t n = len - i < 4096 ? len - i : 4096;
        if (n == 4096 && !memcmp(data + i, zero, n)) { i += n; continue; }
        ssize_t w = pwrite(fd, data + i, n, (off_t)(at + i));
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) return w ? errno : EIO;
        i += (size_t)w;
    }
    return 0;
}

// Whether the file system of `path` can show files that are also somewhere else: over a network, or
// put together from other folders. A FUSE file system on a disk of its own has a device number.
int32_t bclones_is_view(const char *path, size_t len) {
    (void)len;
    struct statfs f;
    struct stat s;
    if (statfs(path, &f) || stat(path, &s)) return 1;
    switch ((uint32_t)f.f_type) {
    case 0x6969: case 0x517B: case 0xFF534D42: case 0xFE534D42: case 0x01021997: case 0x794c7630: case 0xf15f: case 0x00c36400: case 0x5346414F: case 0x786f4256: return 1;
    case 0x65735546: return major(s.st_dev) == 0;
    }
    return 0;
}
