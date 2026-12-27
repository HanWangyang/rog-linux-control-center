/* SPDX-License-Identifier: GPL-3.0-only */
/* Fixed application entry point. Never a general-purpose Python command. */
#include <Python.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if ((argc != 1 && argc != 2) || (argc == 2 && strcmp(argv[1], "--preview") != 0))
        return 64;
    if (geteuid() == 0 || geteuid() != getuid() || getegid() != getgid())
        return 77;
    char *python[] = {
        "/usr/bin/python3", "-I", "-B", "/opt/rog-lighting/app.py",
        argc == 2 ? "--preview" : NULL, NULL
    };
    return Py_BytesMain(argc + 3, python);
}
