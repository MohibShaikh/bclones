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
#include <sys/utsname.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <time.h>
#include <unistd.h>

// ---- What Linux and macOS call by different names.
#ifdef __APPLE__
#include <mach-o/dyld.h>
#include <sys/acl.h>
#include <sys/attr.h>
#include <sys/mount.h>
#include <sys/param.h>
#define flistxattr(fd, to, n) flistxattr(fd, to, n, 0)
#define fgetxattr(fd, name, to, n) fgetxattr(fd, name, to, n, 0, 0)
#define fsetxattr(fd, name, from, n, flags) fsetxattr(fd, name, from, n, 0, flags)
#define fremovexattr(fd, name) fremovexattr(fd, name, 0)
#define PASS O_SEARCH
#define UNCHANGEABLE (UF_IMMUTABLE | UF_APPEND | SF_IMMUTABLE | SF_APPEND | SF_RESTRICTED | SF_NOUNLINK)
// Flags that say how a file is stored, and not what somebody chose for it.
#define STORED (UF_COMPRESSED | UF_TRACKED | SF_ARCHIVED | SF_DATALESS | SF_FIRMLINK)
static int rename_free(int a, const char *x, int b, const char *y) { return renameatx_np(a, x, b, y, RENAME_EXCL); }
static int rename_swap(int a, const char *x, int b, const char *y) { return renameatx_np(a, x, b, y, RENAME_SWAP); }
static int own_file(struct stat *s) {
    char path[4096];
    uint32_t n = sizeof path;
    return _NSGetExecutablePath(path, &n) || stat(path, s);
}
// The system sets these itself, and nobody can take them away or copy them.
static int by_system(const char *name) { return !strcmp(name, "com.apple.provenance") || !strcmp(name, "com.apple.macl"); }
static int label(const char *name) { return by_system(name); }
static int fixed(int fd) { struct stat s; return fstat(fd, &s) || (s.st_flags & UNCHANGEABLE); }
// fsync() alone leaves the data in the memory of the disk. Not every file system can do more.
static int none_here(int code) { return code == ENOTSUP || code == ENOTTY || code == EINVAL; }
static int to_disk(int fd) { return !fcntl(fd, F_FULLFSYNC) ? 0 : none_here(errno) ? fsync(fd) : -1; }
#else
#include <linux/openat2.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#define PASS (O_PATH | O_DIRECTORY)
static int rename_free(int a, const char *x, int b, const char *y) { return renameat2(a, x, b, y, RENAME_NOREPLACE); }
static int rename_swap(int a, const char *x, int b, const char *y) { return renameat2(a, x, b, y, RENAME_EXCHANGE); }
static int own_file(struct stat *s) { return stat("/proc/self/exe", s); }
static int by_system(const char *name) { return !strncmp(name, "security.", 9); }
static int label(const char *name) { return !strcmp(name, "security.selinux"); }
static int fixed(int fd) {
    struct statx x;
    return statx(fd, "", AT_EMPTY_PATH, STATX_BASIC_STATS, &x) || (x.stx_attributes & (STATX_ATTR_IMMUTABLE | STATX_ATTR_APPEND));
}
static int to_disk(int fd) { return fsync(fd); }
#endif

// The access list of a file on macOS as text, or 0. It isn't one of the attributes there. Linux has it
// among them. `bad` is set if it can't be read.
static char *access_list(int fd, int *bad) {
#ifdef __APPLE__
    acl_t a = acl_get_fd_np(fd, ACL_TYPE_EXTENDED);
    if (!a) { if (errno != ENOENT && errno != ENOTSUP) *bad = 1; return 0; }
    char *t = acl_to_text(a, 0);
    if (!t) *bad = 1;
    acl_free(a);
    return t;
#else
    (void)fd, (void)bad;
    return 0;
#endif
}
static void drop_list(char *t) {
#ifdef __APPLE__
    if (t) acl_free(t);
#else
    (void)t;
#endif
}
// Flags such as "hidden", which only macOS has here.
static uint32_t flags_of(int fd) {
#ifdef __APPLE__
    struct stat s;
    return fstat(fd, &s) ? 0 : s.st_flags & ~(uint32_t)STORED;
#else
    (void)fd;
    return 0;
#endif
}

// args: count NUL-terminated strings, one after the other. Returns an errno, or never.
int32_t bclones_pass_on(const char *args, size_t len, uint64_t count) {
    const char *path = getenv("PATH");
    struct stat self, st;
    char **argv = calloc(count + 2, sizeof *argv), file[4096];
    if (!argv) return ENOMEM;
    // Two copies of bclones that are both called fclones would hand over to each other forever.
    if (getenv("BCLONES_PASSED_ON")) return ENOENT;
    if (!path || own_file(&self)) return ENOENT;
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

// The attributes of an open file that somebody chose, and how many bytes they take, or -1.
static ssize_t names_of(int fd, char *names, size_t room) {
    ssize_t n = flistxattr(fd, names, room), kept = 0;
    if (n < 0) return errno == ENOTSUP ? 0 : -1;
#ifdef __APPLE__
    for (char *p = names; p < names + n;) {
        size_t len = strlen(p) + 1;
        char *next = p + len;
        if (!by_system(p)) memmove(names + kept, p, len), kept += (ssize_t)len;
        p = next;
    }
    return kept;
#else
    (void)kept;
    return n;
#endif
}
// The value of an attribute, or -1 if it is too long. macOS would answer with a part of it.
static ssize_t value_of(int fd, const char *name, char *value, size_t room) {
    ssize_t n = fgetxattr(fd, name, 0, 0);
    if (n > (ssize_t)room) { errno = ERANGE; return -1; }
    return n < 0 ? n : fgetxattr(fd, name, value, room);
}

// Whether two open files have different extended attributes, such as labels and access lists.
// Not knowing counts as different, and so do capabilities, which only root can give back.
int32_t bclones_xattrs_differ(int32_t a, int32_t b) {
    char names[4096], other[4096], va[4096], vb[4096];
    ssize_t n = names_of(a, names, sizeof names), m = names_of(b, other, sizeof other);
    if (n < 0 || n != m || flags_of(a) != flags_of(b)) return 1;
    for (char *p = names; p < names + n; p += strlen(p) + 1) {
        if (!strcmp(p, "security.capability")) return 1;
        ssize_t x = value_of(a, p, va, sizeof va), y = value_of(b, p, vb, sizeof vb);
        if (x < 0 || x != y || memcmp(va, vb, (size_t)x)) return 1;
    }
    int bad = 0;
    char *x = access_list(a, &bad), *y = access_list(b, &bad);
    int other_list = bad || !x != !y || (x && strcmp(x, y));
    drop_list(x), drop_list(y);
    return other_list;
}

// Swaps two names in one step. Both are NUL-terminated. Returns an errno, or 0.
int32_t bclones_exchange(const char *a, size_t a_len, const char *b, size_t b_len) {
    (void)a_len, (void)b_len;
    return rename_swap(AT_FDCWD, a, AT_FDCWD, b) ? errno : 0;
}

// Gives a file a name that must be free. Both are NUL-terminated. Returns an errno, or 0.
int32_t bclones_rename_free(const char *a, size_t a_len, const char *b, size_t b_len) {
    (void)a_len, (void)b_len;
    return rename_free(AT_FDCWD, a, AT_FDCWD, b) ? errno : 0;
}

// Gives a new file the access list and the flags of `from`, or none if that is -1.
static int copy_list(int from, int to) {
#ifdef __APPLE__
    acl_t a = from < 0 ? 0 : acl_get_fd_np(from, ACL_TYPE_EXTENDED);
    if (from >= 0 && !a && errno != ENOENT && errno != ENOTSUP) return errno;
    acl_t has = acl_get_fd_np(to, ACL_TYPE_EXTENDED);
    int code = 0;
    if (a || has) {
        acl_t set = a ? a : acl_init(1);
        if (!set || acl_set_fd_np(to, set, ACL_TYPE_EXTENDED)) code = errno;
        if (set) acl_free(set);
    }
    if (has) acl_free(has);
    // Never one that would keep us from giving the file its name.
    struct stat s;
    uint32_t flags = from < 0 ? 0 : flags_of(from) & UF_SETTABLE & ~(uint32_t)UNCHANGEABLE;
    if (!code && fstat(to, &s)) code = errno;
    if (!code && flags != (s.st_flags & ~(uint32_t)STORED) && fchflags(to, flags | (s.st_flags & STORED))) code = errno;
    return code;
#else
    (void)from, (void)to;
    return 0;
#endif
}

// Gives a new file the extended attributes of another, and takes away others that it got from its
// folder. Returns an errno, or 0. The system sets security labels by itself. Not its access list on
// macOS, which could forbid the rest.
int32_t bclones_copy_xattrs(int32_t from, int32_t to) {
    char names[4096], value[4096];
    ssize_t n = names_of(to, names, sizeof names);
    if (n < 0) return errno;
    for (char *p = names; p < names + n; p += strlen(p) + 1)
        if (!by_system(p) && fgetxattr(from, p, 0, 0) < 0 && fremovexattr(to, p)) return errno;
    n = names_of(from, names, sizeof names);
    if (n < 0) return errno;
    for (char *p = names; p < names + n; p += strlen(p) + 1) {
        ssize_t v = value_of(from, p, value, sizeof value);
        if (v < 0) return errno;
        if (fsetxattr(to, p, value, (size_t)v, 0) && !by_system(p)) return errno;
    }
    return copy_list(-1, to);
}
// That comes last.
int32_t bclones_copy_list(int32_t from, int32_t to) { return copy_list(from, to); }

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
// Waits for 10 milliseconds.
void bclones_pause(void) { struct timespec t = {.tv_nsec = 10000000}; nanosleep(&t, 0); }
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
    if (!code && to_disk(fd)) code = errno;
    if (code && !ftruncate(fd, s.st_size)) to_disk(fd);
    return code;
}

int32_t bclones_sync(int32_t fd) { return to_disk(fd) ? errno : 0; }

// Waits until everything on the file system of `path` is on the disk. Returns an errno, or 0.
int32_t bclones_sync_disk(const char *path, size_t len) {
    (void)len;
#ifdef __APPLE__
    int code = sync_volume_np(path, SYNC_VOLUME_FULLSYNC | SYNC_VOLUME_WAIT);
    if (code < 0) code = errno;
    if (!none_here(code)) return code;
    // A file system that can't do both in one step: first out of memory, then out of the disk's memory.
    code = sync_volume_np(path, SYNC_VOLUME_WAIT);
    if (code) return code < 0 ? errno : code;
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return errno;
    code = to_disk(fd) ? errno : 0;
    close(fd);
    return code;
#else
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return errno;
    int code = syncfs(fd) ? errno : 0;
    close(fd);
    return code;
#endif
}

// Whether `path` is on an overlay, as in a container. Files of its lower layers can't be freed.
int32_t bclones_on_overlay(const char *path, size_t len) {
    (void)len;
#ifdef __APPLE__
    (void)path;
    return 0;
#else
    struct statfs f;
    return !statfs(path, &f) && f.f_type == 0x794c7630;
#endif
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
    if (!strcmp(path, "/")) { *leaf = "."; int top = open("/", PASS | O_CLOEXEC); return top < 0 ? -errno : top; }
    const char *cut = strrchr(path, '/');
    if (!cut || !cut[1]) return -EINVAL;
    *leaf = cut + 1;
    size_t n = cut == path ? 1 : (size_t)(cut - path);
    char *dir = strndup(path, n);
    if (!dir) return -ENOMEM;
#ifdef __APPLE__
    int fd = open(dir, PASS | O_NOFOLLOW_ANY | O_CLOEXEC);
    if (fd < 0 && errno == ENAMETOOLONG) {
#else
    struct open_how how = {.flags = O_PATH | O_DIRECTORY | O_CLOEXEC, .resolve = RESOLVE_NO_SYMLINKS};
    int fd = (int)syscall(SYS_openat2, AT_FDCWD, dir, &how, sizeof how);
    if (fd < 0 && (errno == ENOSYS || errno == EPERM || errno == ENAMETOOLONG)) {
#endif
        // An older kernel, or a container that forbids the call: one folder after the other.
        fd = open("/", PASS | O_CLOEXEC);
        for (char *at = 0, *p = strtok_r(dir, "/", &at); p && fd >= 0; p = strtok_r(0, "/", &at)) {
            int next = openat(fd, p, PASS | O_NOFOLLOW | O_CLOEXEC), code = errno;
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
    IN_PARENT(path, rename_free(d, leaf, d, name));
}
int32_t bclones_remove(const char *path, size_t len, int32_t folder) {
    (void)len;
    IN_PARENT(path, unlinkat(d, leaf, folder ? AT_REMOVEDIR : 0));
}
// The same for a folder that is open already, which may have been moved since. All answer an errno.
int32_t bclones_move_in(int32_t d, const char *a, size_t a_len, const char *b, size_t b_len) {
    (void)a_len, (void)b_len;
    return rename_free(d, a, d, b) ? errno : 0;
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
// Links have permissions of their own on macOS.
int32_t bclones_set_link_mode(const char *path, size_t len, uint32_t mode) {
    (void)len;
#ifdef __APPLE__
    IN_PARENT(path, fchmodat(d, leaf, (mode_t)mode, AT_SYMLINK_NOFOLLOW));
#else
    (void)path, (void)mode;
    return 0;
#endif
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
    int stays = fixed(fd), bad = 0;
    char names[4096], *list = access_list(fd, &bad);
    ssize_t n = names_of(fd, names, sizeof names);
    int found = n < 0 || bad || list || flags_of(fd);
    for (char *p = names; n > 0 && p < names + n; p += strlen(p) + 1) if (!label(p)) found = 1;
    drop_list(list);
    close(fd);
    return stays ? 2 : found;
}

// Whether something in the folder can get another name, or go.
int32_t bclones_can_change(const char *path, size_t len) {
    (void)len;
    const char *leaf;
    int d = parent_of(path, &leaf);
    if (d < 0) return 0;
#ifdef __APPLE__
    struct stat x;
    int fine = !faccessat(d, leaf, W_OK | X_OK, AT_EACCESS) && !fstatat(d, leaf, &x, AT_SYMLINK_NOFOLLOW) && !(x.st_flags & UNCHANGEABLE);
#else
    struct statx x;
    int fine = !faccessat(d, leaf, W_OK | X_OK, AT_EACCESS) && !statx(d, leaf, AT_SYMLINK_NOFOLLOW, STATX_BASIC_STATS, &x) && !(x.stx_attributes & (STATX_ATTR_IMMUTABLE | STATX_ATTR_APPEND));
#endif
    close(d);
    return fine;
}

static uint64_t mix(uint64_t h, const char *from, size_t n) {
    for (size_t i = 0; i < n; i++) h = (h ^ (unsigned char)from[i]) * 1099511628211u;
    return h;
}

// A number for the extended attributes of an open file, 0 if it has none. And whether it is marked as
// unchangeable.
uint64_t bclones_attrs_of(int32_t fd) {
    char names[4096], value[4096];
    ssize_t n = names_of(fd, names, sizeof names);
    if (n < 0) return 1;
    uint64_t all = 0, start = 14695981039346656037u;
    int any = 0;
    for (char *p = names; p < names + n; p += strlen(p) + 1) {
        if (label(p)) continue;
        ssize_t v = value_of(fd, p, value, sizeof value);
        // The order of the names means nothing.
        all += mix(mix(start ^ (uint64_t)v, p, strlen(p)), value, v > 0 ? (size_t)v : 0) | 1, any = 1;
    }
    int bad = 0;
    char *list = access_list(fd, &bad);
    if (list || bad) all += mix(start, list ? list : "?", list ? strlen(list) : 1) | 1, any = 1;
    drop_list(list);
    uint32_t flags = flags_of(fd);
    if (flags) all += (start ^ flags) * 1099511628211u | 1, any = 1;
    return any && !all ? 1 : all;
}
// Takes away what a new file got from its folder, such as an access list. Returns an errno, or 0.
int32_t bclones_clear_xattrs(int32_t fd) {
    char names[4096];
    ssize_t n = names_of(fd, names, sizeof names);
    if (n < 0) return errno;
    for (char *p = names; p < names + n; p += strlen(p) + 1)
        if (!by_system(p) && fremovexattr(fd, p)) return errno;
    return copy_list(-1, fd);
}
int32_t bclones_is_fixed(int32_t fd) { return fixed(fd); }

// ---- Whether somebody writes to a file that is about to go.

// Keeps everybody from opening the file `fd` for writing until `fd` is closed or, on most systems, 45
// seconds have gone by. Answers 0 if that works, 1 if a program has it open for writing already, and 2
// if the system can't tell: on macOS, on some file systems, or for a file of somebody else. Also 2 if
// it isn't file `ino`.
int32_t bclones_hold(int32_t fd, uint64_t ino) {
    struct stat s;
    if (fstat(fd, &s) || s.st_ino != ino) return 2;
#ifdef F_SETLEASE
    // It would end the program, when somebody else wants to write.
    signal(SIGIO, SIG_IGN);
    if (!fcntl(fd, F_SETLEASE, F_RDLCK)) return 0;
    return errno == EAGAIN ? 1 : 2;
#else
    return 2;
#endif
}
// Whether nobody has asked to write since.
int32_t bclones_holds(int32_t fd) {
#ifdef F_SETLEASE
    return fcntl(fd, F_GETLEASE) == F_RDLCK;
#else
    (void)fd;
    return 0;
#endif
}
void bclones_let_go(int32_t fd) {
#ifdef F_SETLEASE
    fcntl(fd, F_SETLEASE, F_UNLCK);
#else
    (void)fd;
#endif
}

// The full path of a folder, without symbolic links and as the disk spells it. Answers its length, or
// -errno.
int64_t bclones_real_path(const char *path, size_t len, char *to, size_t room) {
    (void)len;
    int fd = open(path, PASS | O_CLOEXEC), code = 0;
    if (fd < 0) return -errno;
#ifdef __APPLE__
    char real[MAXPATHLEN];
    ssize_t n = 0;
    if (fcntl(fd, F_GETPATH, real)) code = errno;
    else if ((size_t)(n = (ssize_t)strlen(real)) > room) code = ENAMETOOLONG;
    else memcpy(to, real, (size_t)n);
#else
    char name[64];
    snprintf(name, sizeof name, "/proc/self/fd/%d", fd);
    ssize_t n = readlink(name, to, room);
    if (n < 0) code = errno;
#endif
    close(fd);
    return code ? -code : n;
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
        if (n == 4096 && !memcmp(data + i, zero, n)) {
            size_t from = i;
            while (len - i >= 4096 && !memcmp(data + i, zero, 4096)) i += 4096;
#ifdef __APPLE__
            // APFS takes space for the whole file, so this gives it back. If that fails, it only costs room.
            struct fpunchhole hole = {.fp_offset = (off_t)(at + from), .fp_length = (off_t)(i - from)};
            fcntl(fd, F_PUNCHHOLE, &hole);
#else
            (void)from;
#endif
            continue;
        }
        ssize_t w = pwrite(fd, data + i, n, (off_t)(at + i));
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) return w ? errno : EIO;
        i += (size_t)w;
    }
    return 0;
}

int32_t bclones_set_size(int32_t fd, uint64_t size) { return ftruncate(fd, (off_t)size) ? errno : 0; }

// Whether the file `name` in folder `dir` is a clone on APFS: other files use the same space, so that
// deleting it frees nothing. `cp -c`, the Finder, pnpm, bun and uv make those.
int32_t bclones_is_clone(int32_t dir, const char *name, size_t len) {
    (void)len;
#if defined __APPLE__ && defined ATTR_CMNEXT_CLONE_REFCNT
    struct attrlist want = {.bitmapcount = ATTR_BIT_MAP_COUNT, .commonattr = ATTR_CMN_RETURNED_ATTRS, .forkattr = ATTR_CMNEXT_CLONE_REFCNT};
    struct { uint32_t length; attribute_set_t has; uint32_t count; } __attribute__((packed, aligned(4))) got = {0};
    if (getattrlistat(dir, name, &want, &got, sizeof got, FSOPT_NOFOLLOW | FSOPT_ATTR_CMN_EXTENDED)) return 0;
    return (got.has.forkattr & ATTR_CMNEXT_CLONE_REFCNT) && got.count > 1;
#else
    (void)dir, (void)name;
    return 0;
#endif
}

// Whether the file system of `path` can show files that are also somewhere else: over a network, or
// put together from other folders. A FUSE file system on a disk of its own has a device number.
int32_t bclones_is_view(const char *path, size_t len) {
    (void)len;
    struct statfs f;
    struct stat s;
    if (statfs(path, &f) || stat(path, &s)) return 1;
#ifdef __APPLE__
    static const char *const disks[] = {"apfs", "hfs", "exfat", "msdos", "udf"};
    for (size_t i = 0; i < sizeof disks / sizeof *disks; i++) if (!strcmp(f.f_fstypename, disks[i])) return 0;
    return 1;
#else
    switch ((uint32_t)f.f_type) {
    case 0x6969: case 0x517B: case 0xFF534D42: case 0xFE534D42: case 0x01021997: case 0x794c7630: case 0xf15f: case 0x00c36400: case 0x5346414F: case 0x786f4256: return 1;
    case 0x65735546: return major(s.st_dev) == 0;
    }
    return 0;
#endif
}
