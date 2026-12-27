/* SPDX-License-Identifier: GPL-3.0-only */
/* Four fixed entry points, chosen at build time. Only the default (admin
 * authenticated) action can install a rule. The automatic action checks the
 * persisted grant again even when polkit has not finished reloading rules. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pwd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

#if defined(AUTOMATIC) + defined(FORGET) + defined(CLEANUP) > 1
#error "Use one entry point per executable"
#endif
enum { GRANT, OPEN, REVOKE, REMOVE_ALL };
#if defined(AUTOMATIC)
static const int operation = OPEN;
#elif defined(FORGET)
static const int operation = REVOKE;
#elif defined(CLEANUP)
static const int operation = REMOVE_ALL;
#else
static const int operation = GRANT;
#endif

#define PREFIX "49-local.rog.lighting.account-"
#define LETTERS "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
#define DIGITS "0123456789"
#define RULE_SIZE 768
#define NAME_SIZE 64

/* Require a canonical decimal uid and a local, unambiguous passwd record.
 * Account names also become string literals in polkit's JavaScript. */
static int valid_id(const char *id) {
    if (!id || !*id || *id == '0' || strlen(id) > 10 || id[strspn(id,DIGITS)]) return 0;
    return strtoul(id,NULL,10) < (uid_t)-1;
}

static int valid_name(const char *name) {
    return *name && strchr(LETTERS,*name) && strlen(name) <= NAME_SIZE &&
           !name[strspn(name,LETTERS DIGITS ".-")];
}

static int local_user(const char *id, char *name) {
    if (!valid_id(id)) return 0;
    uid_t uid = (uid_t)strtoul(id,NULL,10);
    struct passwd *pw = getpwuid(uid);
    if (!pw || !pw->pw_gid || !valid_name(pw->pw_name)) return 0;
    strcpy(name,pw->pw_name);
    pw = getpwnam(name);
    if (!pw || pw->pw_uid != uid) return 0;
    FILE *fp = fopen("/etc/passwd","re");
    if (!fp) return 0;
    int count = 0;
    while ((pw = fgetpwent(fp))) {
        int same = !strcmp(pw->pw_name,name);
        if (pw->pw_uid == uid || same) {
            if (!same || pw->pw_uid != uid || !pw->pw_gid) { count = -1; break; }
            ++count;
        }
    }
    int ok = count == 1 && feof(fp) && !ferror(fp);
    fclose(fp);
    return ok;
}

static int rule_text(char *buf, const char *id, const char *name) {
    return snprintf(buf,RULE_SIZE,
        "// rog-lighting-v1 %s %s\n"
        "polkit.addRule(function(action, subject) {\n"
        "    if (action.id === \"local.rog.lighting.automatic\" &&\n"
        "        subject.local && subject.active && subject.user === \"%s\" &&\n"
        "        action.lookup(\"program\") === \"/opt/rog-lighting/automatic-lights\" &&\n"
        "        action.lookup(\"user\") === \"root\") return polkit.Result.YES;\n"
        "});\n",id,name,name);
}

/* Walk immutable directory components without following symlinks. */
static int rules_dir(void) {
    const char *dirs[] = {"/","usr","share","polkit-1","rules.d",NULL};
    int dir = AT_FDCWD;
    for (int i=0; dirs[i]; ++i) {
        int next = openat(dir,dirs[i],O_DIRECTORY | O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
        if (dir != AT_FDCWD) close(dir);
        if (next < 0) return -1;
        struct stat st;
        if (fstat(next,&st) || st.st_uid || (st.st_mode & 0022)) {
            close(next);
            return -1;
        }
        dir = next;
    }
    return dir;
}

/* Match the entire generated file before trusting it or deleting it. A NULL
 * account is only used at uninstall, after users may have been removed. */
static int matches(int dir, const char *file, const char *id, const char *account) {
    int fd = openat(dir,file,O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return 0;
    struct stat st;
    char buf[RULE_SIZE], expected[RULE_SIZE], uid[11], name[NAME_SIZE+1];
    int valid = !fstat(fd,&st) && S_ISREG(st.st_mode) && !st.st_uid && !st.st_gid &&
        (st.st_mode & 07777) == 0644 && st.st_nlink == 1 && st.st_size > 0 &&
        st.st_size < RULE_SIZE && read(fd,buf,sizeof(buf)-1) == st.st_size;
    close(fd);
    if (!valid) return 0;
    buf[st.st_size] = 0;
    if (sscanf(buf,"// rog-lighting-v1 %10s %64s",uid,name) != 2 ||
        strcmp(id,uid) || !valid_name(name) || (account && strcmp(account,name))) return 0;
    return rule_text(expected,id,name) == st.st_size && !memcmp(buf,expected,st.st_size);
}

static int install_rule(int dir, const char *file, const char *id, const char *name) {
    char buf[RULE_SIZE], tmp[96];
    int n = rule_text(buf,id,name);
    if (n <= 0 || n >= RULE_SIZE) return 69;
    snprintf(tmp,sizeof(tmp),".rog-lighting-%s-%ld.tmp",id,(long)getpid());
    int fd = openat(dir,tmp,O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW | O_CLOEXEC,0600);
    if (fd < 0) return 69;
    int ok = write(fd,buf,n) == n && !fchown(fd,0,0) && !fchmod(fd,0644) && !fsync(fd);
    if (close(fd) || !ok || renameat2(dir,tmp,dir,file,RENAME_NOREPLACE)) {
        unlinkat(dir,tmp,0);
        return 69;
    }
    return fsync(dir) ? 69 : 0;
}

static int update(int dir, const char *id, const char *name) {
    char file[96];
    snprintf(file,sizeof(file),PREFIX "%s.rules",id);
    struct stat st;
    if (fstatat(dir,file,&st,AT_SYMLINK_NOFOLLOW)) {
        if (errno != ENOENT) return 69;
        if (operation == GRANT) return install_rule(dir,file,id,name);
        return operation == REVOKE ? 0 : 68;
    }
    if (!S_ISREG(st.st_mode) || !matches(dir,file,id,name)) return 68;
    if (operation == REVOKE && (unlinkat(dir,file,0) || fsync(dir))) return 69;
    return 0;
}

static int cleanup(int dir) {
    DIR *stream = fdopendir(dir);
    if (!stream) return 69;
    int rc = 0;
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(stream);
        if (!entry) { if (errno) rc = 69; break; }
        const char *file = entry->d_name;
        char uid[11];
        int len = 0;
        if (sscanf(file,PREFIX "%10[0-9].rules%n",uid,&len) != 1 ||
            !len || file[len] || !valid_id(uid)) continue;
        struct stat st;
        if (fstatat(dir,file,&st,AT_SYMLINK_NOFOLLOW)) { rc = 69; continue; }
        if (S_ISREG(st.st_mode) && matches(dir,file,uid,NULL) && unlinkat(dir,file,0))
            rc = 69;
    }
    if (fsync(dir)) rc = 69;
    closedir(stream);
    return rc;
}

int main(int argc, char **argv) {
    (void)argv;
    if (argc != 1 || geteuid()) return 64;
    umask(0077);
    struct rlimit limit = {0,0};
    if (chdir("/") || setrlimit(RLIMIT_CORE,&limit) ||
        prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) return 66;
    const char *id = getenv("PKEXEC_UID");
    char name[NAME_SIZE+1];
    if (operation != REMOVE_ALL && !local_user(id,name)) return 64;
    if (operation == GRANT || operation == OPEN) {
        struct stat in, out;
        if (fstat(STDIN_FILENO,&in) || fstat(STDOUT_FILENO,&out) ||
            !S_ISFIFO(in.st_mode) || !S_ISFIFO(out.st_mode)) return 65;
    }
    int dir = rules_dir();
    if (dir < 0 || flock(dir,LOCK_EX | LOCK_NB)) return 66;
    if (operation == REMOVE_ALL) return cleanup(dir);
    int rc = update(dir,id,name);
    close(dir);
    if (rc || operation == REVOKE) return rc;

    char origin[32];
    snprintf(origin,sizeof(origin),"PKEXEC_UID=%s",id);
    char *const args[] = {"/usr/bin/python3","-I","-B","-S",
                          "/opt/rog-lighting/session.py",NULL};
    char *const env[] = {origin,"PATH=/usr/bin:/bin","LANG=C.UTF-8",NULL};
    execve(args[0],args,env);
    return 67;
}
