"""A Mac doesn't show other programs in a screenshot without permission. So this opens her desktop window once more, with a line into it, and asks the window itself."""
import asyncio
import base64
import json
import os
import subprocess
import sys
import urllib.request

import websockets

sys.path.insert(0, ".")
import desk  # noqa: E402


async def main():
    command, env = desk.overlay()
    # A computer in a data center has no graphics card; a real one doesn't need the last switch
    window = subprocess.Popen([*command[:-1], "--remote-debugging-port=9333", "--enable-unsafe-swiftshader", command[-1]], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            await asyncio.sleep(1)
            try:
                page = next(p for p in json.load(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=5)) if "7771" in p["url"])
                break
            except (OSError, StopIteration):
                continue
        else:
            raise SystemExit("WRONG her window did not open")
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as w:
            n = 0

            async def ask(method, **params):
                nonlocal n
                n += 1
                await w.send(json.dumps({"id": n, "method": method, "params": params}))
                while True:
                    m = json.loads(await asyncio.wait_for(w.recv(), 30))
                    if m.get("id") == n:
                        return m.get("result", {})

            async def run(js):
                return (await ask("Runtime.evaluate", expression=js, returnByValue=True, awaitPromise=True)).get("result", {}).get("value")
            if not await run("!!document.createElement('canvas').getContext('webgl2')"):
                print("NOT CHECKED: this computer has no graphics card, so nothing 3D can be drawn here")
                return
            state = None
            for _ in range(40):
                state = await run("window.angelReady && window.mateDebug && JSON.stringify((({mode,x,y,H})=>({mode,x,y,H}))(mateDebug()))")
                if state and json.loads(state)["mode"] in ("stand", "walk", "sit"):
                    break
                await asyncio.sleep(1)
            print("her window:", state, await run("innerWidth+' x '+innerHeight"), "graphics:", await run(
                "(()=>{const g=document.createElement('canvas').getContext('webgl2');return g?g.getParameter(g.RENDERER):'none'})()"))
            shot = await ask("Page.captureScreenshot", format="png")
            with open("in-her-window.png", "wb") as f:
                f.write(base64.b64decode(shot["data"]))
            if not state:
                raise SystemExit("WRONG she isn't there")
            print("ok    she stands on the desktop")
        if desk.MAC:
            import Quartz
            for each in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0):
                if "electron" in str(each.get("kCGWindowOwnerName", "")).lower() or "angel" in str(each.get("kCGWindowOwnerName", "")).lower():
                    print("on the screen:", each.get("kCGWindowOwnerName"), "layer", each.get("kCGWindowLayer"), dict(each["kCGWindowBounds"]))
    finally:
        window.terminate()


os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
asyncio.run(main())
