"""Linux with a (pretend) screen: is everything around her see-through, do clicks go through, and can she be picked up and put on a window?"""
import subprocess
import sys
import time

from PIL import ImageGrab

sys.path.insert(0, ".")
import desk  # noqa: E402

do = lambda *a: subprocess.run(["xdotool", *map(str, a)], capture_output=True, text=True).stdout.strip()  # noqa: E731
wrong = 0


def check(what, good, more=""):
    global wrong
    wrong += not good
    print("ok   " if good else "WRONG", what, more, flush=True)


def her():
    """The middle of her red hair."""
    shot = ImageGrab.grab(xdisplay=None).convert("RGB")
    dots = [(x, y) for x in range(0, shot.width, 3) for y in range(0, shot.height, 3) if (lambda r, g, b: r > 110 and g < 60 and 40 < b < 130)(*shot.getpixel((x, y)))]
    if len(dots) < 20:
        return shot, None
    xs, ys = sorted(x for x, _ in dots), sorted(y for _, y in dots)
    return shot, (xs[len(xs) // 2], ys[len(ys) // 2])


subprocess.Popen(["xterm", "-geometry", "70x18+120+330", "-bg", "white", "-T", "a window", "-e", "sleep", "300"])
time.sleep(4)
shot, at = her()
shot.save("before.png")
check("she can be seen", at, at)
check("the desktop shows around her", shot.getpixel((640, 30)) != (0, 0, 0), shot.getpixel((640, 30)))
window = next((w for w in desk.windows() if 0 < w.rect[0] < 200), None)
check("she knows where windows are", window, desk.windows())
do("mousemove", 640, 60, "click", 1)
time.sleep(0.5)
beside = her()[1] or (0, 0)
do("mousemove", 180 if beside[0] > 330 else 500, 450)      # on the window, but not on her
time.sleep(0.5)
do("click", 1)
time.sleep(1)
name = do("getactivewindow", "getwindowname")
check("a click goes through to the window behind", "a window" in name, name)
if at and window:
    for _ in range(12):                         # she may be out for a walk: wait until she stands still
        first = her()[1]
        time.sleep(0.7)
        at = her()[1]
        if first and at and abs(first[0] - at[0]) < 4:
            break
    x, y = at[0], at[1] + 90
    do("mousemove", x, y)
    time.sleep(0.25)
    do("mousedown", 1)
    to = (window.rect[0] + 260, window.rect[1] + 20)
    for i in range(1, 31):
        do("mousemove", round(x + (to[0] - x) * i / 30), round(y + (to[1] - y) * i / 30))
        time.sleep(0.03)
    time.sleep(1)
    her()[0].save("carried.png")
    do("mouseup", 1)
    time.sleep(2.5)
    do("mousemove", 1200, 60)
    time.sleep(1.5)
    shot, now = her()
    print(desk.windows())
    shot.save("seated.png")
    check("she sits where she was put down", now and abs(now[0] - to[0]) < 90 and now[1] < window.rect[1] + 20, (now, window.rect))
sys.exit(bool(wrong))
