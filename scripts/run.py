"""Start the Compose stack and pass the checked-out commit SHA to the version endpoint."""

import os
import subprocess
import sys


def git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main():
    environment = dict(os.environ, GIT_SHA=git_sha())
    # Docker installs dependencies; starting the stack must also work with plain Python.
    command = ["docker", "compose", "up", "--build"]
    return subprocess.call(command, env=environment)


if __name__ == "__main__":
    sys.exit(main())
