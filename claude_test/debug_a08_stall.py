# Run A08 with a GIL ticker and driver timestamps to find what stalls
# the camera reader threads past 500 ms (2026-12-17). Moves joint1 +5 deg.
import sys
import threading
import time
import traceback

sys.path.insert(0, "claude_test")
import verify_follower as vf  # noqa: E402

t0 = time.monotonic()
gaps = []
events = []
running = True


def tick():
    last = time.monotonic()
    while running:
        time.sleep(0.005)
        now = time.monotonic()
        if now - last > 0.05:
            gaps.append((last - t0, now - last))
        last = now


def wrap(obj, name):
    original = getattr(obj, name)

    def wrapped(*args, **kwargs):
        start = time.monotonic()
        try:
            return original(*args, **kwargs)
        finally:
            end = time.monotonic()
            events.append((start - t0, end - start, name))

    setattr(obj, name, wrapped)


robot = vf.make_robot_from_config(vf.make_config())
robot.connect()
driver = robot.driver
for name in (
    "_end_servo_session_locked",
    "_release_control",
    "_connect_control",
    "_begin_servo_session",
    "_enter_motion_mode",
):
    wrap(driver, name)
threading.Thread(target=tick, daemon=True).start()
try:
    vf.a08(robot)
except Exception:
    traceback.print_exc()
finally:
    running = False
    robot.disconnect()
print("driver calls (start s, duration s, name):")
for start, duration, name in events:
    print(f"  {start:8.3f} {duration:6.3f} {name}")
print("GIL gaps > 50 ms (start s, gap s):")
for start, gap in gaps:
    print(f"  {start:8.3f} {gap:6.3f}")
