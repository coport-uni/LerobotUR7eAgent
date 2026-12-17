# Check whether ur_rtde stopScript/disconnect hold the GIL
# (A08 frame-age crash, 2026-12-17). No motion.
import threading
import time

from rtde_control import RTDEControlInterface

host = "192.168.1.238"
gaps = []
running = True


def tick():
    last = time.monotonic()
    while running:
        time.sleep(0.005)
        now = time.monotonic()
        gaps.append((now, now - last))
        last = now


t = threading.Thread(target=tick, daemon=True)
t.start()
for i in range(3):
    t0 = time.monotonic()
    ctl = RTDEControlInterface(host)
    t1 = time.monotonic()
    ctl.stopScript()
    t2 = time.monotonic()
    ctl.disconnect()
    t3 = time.monotonic()
    time.sleep(0.5)

    def worst(a, b):
        return max((g for ts, g in gaps if a <= ts <= b + 0.05), default=0)

    print(
        f"run {i}: connect {t1 - t0:.3f}s "
        f"(max tick gap {worst(t0, t1) * 1000:.0f} ms), "
        f"stopScript {t2 - t1:.3f}s (gap {worst(t1, t2) * 1000:.0f} ms), "
        f"disconnect {t3 - t2:.3f}s (gap {worst(t2, t3) * 1000:.0f} ms)"
    )
running = False
