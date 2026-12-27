/* SPDX-License-Identifier: GPL-3.0-only */
/* The sole target of local.rog.lighting.hardware. A normal executable, no setuid bit.
 * No paths, commands, environment options or extra arguments are accepted. */
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/resource.h>
#ifndef DESKTOP_UID
#error "Build for one non-root desktop uid"
#endif
int main(int argc, char **argv) {
    (void)argv;
    const char *id = getenv("PKEXEC_UID");
    struct stat in, out;
    struct rlimit limit = {0, 0};
    if (argc != 1 || geteuid() != 0 || !id || strcmp(id,DESKTOP_UID) || !strcmp(id,"0"))
        return 64;
    if (fstat(STDIN_FILENO,&in) || fstat(STDOUT_FILENO,&out) ||
        !S_ISFIFO(in.st_mode) || !S_ISFIFO(out.st_mode)) return 65;
    if (chdir("/") || setrlimit(RLIMIT_CORE, &limit) ||
        prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) return 66;
    umask(0077);
    char *const args[] = {"/usr/bin/python3","-I","-B","-S",
                          "/usr/lib/rog-lighting-access/session.py",NULL};
    char *const envp[] = {"PKEXEC_UID=" DESKTOP_UID, "PATH=/usr/bin:/bin",
                           "LANG=C.UTF-8",NULL};
    execve(args[0],args,envp);
    return 67;
}
