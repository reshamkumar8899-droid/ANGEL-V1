"""Talks to a running Angel, for the tests on new computers. Extra questions: python tests/talk_to_her.py "say this=>expect this" """
import asyncio
import json
import sys
import time

import websockets

ASK = ["remind me tomorrow at 5 pm to call mom=>tomorrow at 5 pm", "what reminders do i have=>call mom", "cancel my reminder=>cancelled", "what is 12 times 12=>144"]


async def main():
    for _ in range(90):
        try:
            w = await websockets.connect("ws://127.0.0.1:7772", origin="http://127.0.0.1:7771", max_size=None)
            break
        except OSError:
            await asyncio.sleep(1)
    else:
        raise SystemExit("she did not start")
    await asyncio.sleep(12)
    wrong = 0
    for line in ASK + sys.argv[1:]:
        say, want = line.split("=>")
        await w.send(json.dumps({"type": "message", "content": say}))
        end, heard = time.time() + 20, []
        while time.time() < end and not any(want in h for h in heard):
            try:
                m = json.loads(await asyncio.wait_for(w.recv(), 1))
            except asyncio.TimeoutError:
                continue
            if m.get("type") == "message" and m.get("role") != "user":
                heard.append(m["content"])
        good = any(want in h for h in heard)
        wrong += not good
        print("ok   " if good else "WRONG", say, "->", heard, flush=True)
        await asyncio.sleep(3)
    raise SystemExit(bool(wrong))


asyncio.run(main())
