/*
 * Irrlicht Macropad — launcher for the Mac host daemon.
 *
 *   irrlicht-macropad PROGRAM [ARGUMENTS...]
 *
 * Starts PROGRAM as a child process and keeps running itself. That makes this
 * app the responsible process for macOS: permission prompts (Accessibility,
 * Automation) say "Irrlicht Macropad" instead of python3 or DeRez.
 * An exec() would replace the launcher with Python and lose exactly that.
 *
 * SIGTERM/SIGINT/SIGHUP are forwarded to the child (the daemon then releases
 * key 2); the child's exit code is passed on so launchd restarts it.
 */

#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>

extern char **environ;

static volatile pid_t child;

static void forward(int sig)
{
    if (child > 0)
        kill(child, sig);
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "Usage: %s PROGRAM [ARGUMENTS...]\n", argv[0]);
        return 64;
    }

    struct sigaction sa = {0};
    sa.sa_handler = forward;
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGHUP, &sa, NULL);

    pid_t pid;
    int err = posix_spawn(&pid, argv[1], NULL, NULL, argv + 1, environ);
    if (err) {
        fprintf(stderr, "irrlicht-macropad: %s: %s\n", argv[1], strerror(err));
        return 1;
    }
    child = pid;

    int status;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR) {
            perror("irrlicht-macropad: waitpid");
            return 1;
        }
    }
    if (WIFEXITED(status))
        return WEXITSTATUS(status);
    return 128 + WTERMSIG(status);
}
