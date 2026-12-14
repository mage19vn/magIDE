"""Executed by the standalone Python runtime, before starting a POSIX shell."""
import fcntl
import os
import sys
import termios

if __name__ == '__main__':
    # Popen created a new session and connected fd 0 to the PTY slave. Acquire
    # its controlling terminal here, without preexec_fn in a threaded Qt app.
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    os.execvpe(sys.argv[1], sys.argv[1:], os.environ)
