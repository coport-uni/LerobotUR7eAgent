"""``ur7e-keys``: forward terminal key presses to a pipe.

``lerobot-record`` runs its own terminal key listener (n / r / q and
the arrow keys) whenever stdin is a TTY, and two readers on one TTY
each receive only part of the keystrokes; ``q`` also stops recording.
Piping the keys in turns LeRobot's listener off (it only reads a TTY)
and leaves every key to ``ur7e_keyboard``::

    ur7e-keys | lerobot-record --teleop.type=ur7e_keyboard ...

Episodes then end by ``--dataset.episode_time_s`` instead of n / q.
``lerobot-teleoperate`` has no key listener and needs no pipe.
"""

import os
import select
import sys
import termios
import tty

from .ur7e_keyboard import help_text

chunk_bytes = 64
poll_ms = 100


def main() -> int:
    """Copy keys from the terminal to stdout until the reader exits.

    Ends by itself when the process reading the pipe (lerobot-record)
    closes it, so no Ctrl-C is needed after the last episode; Ctrl-C
    still ends the whole pipeline at any time.

    Returns:
        Process exit code.
    """
    tty_fd = os.open("/dev/tty", os.O_RDONLY)
    saved = termios.tcgetattr(tty_fd)
    out_fd = sys.stdout.fileno()
    print(f"ur7e-keys -> pipe\n{help_text}", file=sys.stderr, flush=True)
    try:
        # cbreak keeps ISIG, so Ctrl-C still interrupts the pipeline.
        tty.setcbreak(tty_fd)
        poller = select.poll()
        poller.register(tty_fd, select.POLLIN)
        # A pipe's write end reports POLLERR once the reader has gone.
        poller.register(out_fd, 0)
        while True:
            for fd, event in poller.poll(poll_ms):
                if fd == out_fd and event & (select.POLLERR | select.POLLHUP):
                    return 0
                if fd == tty_fd and event & select.POLLIN:
                    data = os.read(tty_fd, chunk_bytes)
                    if not data:
                        return 0
                    os.write(out_fd, data)
    except (KeyboardInterrupt, BrokenPipeError):
        return 0
    finally:
        termios.tcsetattr(tty_fd, termios.TCSADRAIN, saved)
        os.close(tty_fd)


if __name__ == "__main__":
    raise SystemExit(main())
