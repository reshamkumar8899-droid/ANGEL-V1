"""Look at the settings window without starting Angel: the real page and the real settings.py and panel.py, with an engine that has no voice, no microphone and no hands,
a .env and a memory of its own. Pictures go to the folder you name.
  python tests/see_settings.py pictures            all pages, light and dark, wide and narrow
  python tests/see_settings.py check               uses the page like a user would and says what is wrong
  python tests/see_settings.py serve 8123          only the page, to look at it yourself: http://127.0.0.1:8123/settings.html"""
import asyncio
import http.server
import json
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["LUNA"] = os.environ["LUNA_EYES"] = "off"


class Pretend:
    """her.told: what the page sent that would do something. her.answers: {"brain": [...]} replaces an answer of panel.py."""

    def __init__(self, port=0, new=False, system="windows"):
        import angel
        import ears
        import luna
        import panel
        import settings
        self.folder = tempfile.mkdtemp(prefix="angel-settings-")
        settings.ENV_PATH = os.path.join(self.folder, ".env")
        for r in settings.ROWS:
            os.environ.pop(r.name, None)
        os.environ["CALL_ME"] = "" if new else "Sam"
        os.environ["WELCOMED"] = "" if new else "on"
        self.settings, self.panel, self.angel, self.told, self.answers = settings, panel, angel, [], {}
        e = angel.engine = self.engine = angel.AngelEngine(db_path=os.path.join(self.folder, "t.db"), autostart=False)
        for name in ("send_message", "hush", "listen", "use_backend", "use_luna", "use_eyes", "use_eleven", "other_ears", "new_lines", "start_mic", "_launch", "_wake_local_ai", "_speak"):
            setattr(e, name, lambda *a, _n=name: self.told.append((_n, *a)))
        ears.microphones = lambda: ["Headset (USB Audio)", "Microphone Array"]
        self.system = system
        real, spoken = settings.message, {}
        spoken["view"] = settings.view

        def view(engine):
            data = spoken["view"](engine)
            data["system"] = self.system
            data["talk_key"] = {"mac": "Control+Option"}.get(self.system, "Ctrl+Space")
            return data
        settings.view = view

        def message(engine, msg, tell):
            self.told.append((msg["type"], msg))
            if msg["type"] in self.answers:
                for data in self.answers[msg["type"]]:
                    tell(data)
            else:
                real(engine, msg, tell)
        settings.message = message
        settings.MESSAGES = {**settings.MESSAGES, "settings": lambda engine, msg, tell: tell(settings.view(engine))}
        luna.find = lambda: None
        panel._ollama = lambda *a, **k: {"models": [{"name": "gemma3:4b", "size": 3338801804}, {"name": "qwen3:latest", "size": 5e9}]}
        self.answers["listen_to"] = [{"type": "sample", "voice": "en-US-EmmaMultilingualNeural", "state": "playing"}]
        self.answers["level"] = [{"type": "ears", "state": "ready"}, {"type": "level", "level": 0.55}]
        self.loop, up = asyncio.new_event_loop(), threading.Event()

        async def run():
            import websockets
            async with websockets.serve(angel.ws_handler, "127.0.0.1", 0, max_size=64 * 1024) as s:
                self.ws_port = s.sockets[0].getsockname()[1]
                up.set()
                await asyncio.Future()
        threading.Thread(target=lambda: self.loop.run_until_complete(run()), daemon=True).start()
        up.wait(10)
        her = self

        class Pages(angel.SilentHandler):
            def do_GET(self):
                name = self.path.split("?")[0].lstrip("/")
                if name in ("settings.html", "settings.js"):            # her real port may be in use on this computer
                    with open(os.path.join(ROOT, "web", name), encoding="utf-8") as f:
                        data = f.read().replace("127.0.0.1:7772", f"127.0.0.1:{her.ws_port}").encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html" if name.endswith("html") else "text/javascript")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                else:
                    super().do_GET()
        self.web = http.server.ThreadingHTTPServer(("127.0.0.1", port), Pages)
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.web.server_port}/settings.html"

    def fill(self, facts=6):
        """A life with her. Hindi and Urdu, very long and very short things, and a try to put HTML on the page."""
        m, now = self.engine._memory, time.time()
        for text in ["Sara's birthday is on 4 May", "Allergic to nuts", "मेरी बहन दिल्ली में रहती है", "میرا لاکر نمبر بارہ ہے", "<img src=x onerror=alert(1)> <b>bold</b>", "Works at a very long company name " + "Donaudampfschifffahrtsgesellschaft" * 4,
                     *[f"Fact number {n}, something small about the user" for n in range(max(0, facts - 6))]]:
            m.keep("fact", text)
        for name, things in {"shopping": ["milk", "eggs", "दूध", "دو کلو آٹا"], "to-do": ["call the bank", "send the report to Sara before Friday, and ask her about the second page"]}.items():
            for t in things:
                m.keep("item", t, name)
        m.tick(m.kept("item")[0][0])
        m.keep("routine", "open Notepad\nplay lofi on YouTube", "study time")
        for wait, label, repeat in ((3600, "drink water", ""), (90000, "پانی پینا", "daily"), (200000, "call Sara", "weekly")):
            self.engine._reminders.schedule(wait, label, self.engine._emit, self.engine._speak, m, repeat=repeat)
        with m._lock:
            for n in range(130):
                at = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now - (130 - n) * 1800))
                who, text = ("user", ["open YouTube", "मौसम कैसा है?", "what is on my shopping list?", "یوٹیوب کھولو"][n // 2 % 4]) if n % 2 == 0 else ("assistant", ["[gesture:nod] Opening YouTube for you, Daddy~", "आज धूप है।", "Milk, eggs and two more things.", "یوٹیوب کھول رہی ہوں۔"][n // 2 % 4])
                m._conn.execute("INSERT INTO messages (role, content, timestamp) VALUES (?, ?, ?)", (who, text, at))
            m._conn.commit()
        j = self.engine._journal
        j.note("open Spotify", "Opening Spotify for you")
        j.begin("write a mail to Sara and say that I am late")
        j.step("Opening Outlook")
        j.step("Pressing New mail")
        j.step("Typing into To", "Sara")
        j.step("Typing into the message", "Hi Sara, I will be late today because the train stands still. " * 3)
        j.end("I wrote it. Press Send when it is right.", "done")
        j.begin("रोशनी कम करो")
        j.step("Pressing Brightness", ok=False)
        j.end("I couldn't find the slider.", "problem")
        j.begin("draw a house")
        j.step("Drawing the roof")
        j.end("", "stopped")

    def close(self):
        self.web.shutdown()
        self.engine._reminders.cancel_all()


PAGES = ["you", "voice", "hearing", "brain", "looks", "computer", "memory", "activity", "privacy", "help", "about"]


def browser(p):
    return p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None, headless=True)


def pictures(folder):
    from playwright.sync_api import sync_playwright
    os.makedirs(folder, exist_ok=True)
    her = Pretend()
    her.fill(300)
    wrong = []
    with sync_playwright() as p:
        b = browser(p)
        for scheme, width, height in (("light", 960, 700), ("dark", 960, 700), ("light", 640, 480), ("dark", 320, 640), ("light", 1600, 900)):
            c = b.new_context(color_scheme=scheme, viewport={"width": width, "height": height}, reduced_motion="reduce")
            g = c.new_page()
            g.on("pageerror", lambda e: wrong.append(str(e)))
            g.on("console", lambda m: m.type == "error" and "icon.svg" not in str(m.location) and wrong.append(m.text))
            for name in PAGES:
                g.goto(f"{her.url}?page={name}")
                g.wait_for_selector("#body > *")
                g.wait_for_timeout(350)
                g.screenshot(path=os.path.join(folder, f"{name}-{scheme}-{width}.png"))
                if g.evaluate("document.documentElement.scrollWidth > innerWidth || document.getElementById('page').scrollWidth > document.getElementById('page').clientWidth"):
                    wrong.append(f"{name} at {width} is wider than the window")
            c.close()
        b.close()
    her.close()
    print(json.dumps(wrong[:20], indent=1) if wrong else "No mistakes")


def check():
    """Exit code 0: all good, 1: something is wrong, 77: there is no browser here."""
    try:
        from playwright.sync_api import Error, expect, sync_playwright
    except ImportError:
        sys.exit(77)
    expect.set_options(timeout=4000)
    her = Pretend()
    her.fill()
    with sync_playwright() as p:
        try:
            b = browser(p)
        except Error:
            sys.exit(77)
        g, wrong = b.new_page(), []
        g.on("pageerror", lambda e: wrong.append(str(e)))
        row = lambda name: g.locator(f"[data-row={name}]")  # noqa: E731
        # A choice brings the rows that belong to it, and takes them away again
        g.goto(f"{her.url}?page=brain")
        expect(row("LOCAL_MODEL")).to_be_visible()
        expect(row("OPENAI_BASE_URL")).to_have_count(0)
        g.locator("#set-LLM_BACKEND").select_option("openai")
        expect(row("OPENAI_BASE_URL")).to_be_visible()
        expect(row("LOCAL_MODEL")).to_have_count(0)
        expect(row("LLM_BACKEND").locator(".saved")).to_have_text("Saved")
        g.locator("#set-OPENAI_BASE_URL").fill("localhost:1")
        g.keyboard.press("Tab")
        expect(row("OPENAI_BASE_URL")).to_contain_text("Start with http")
        expect(g.locator("#set-OPENAI_BASE_URL")).to_have_value("localhost:1")          # stays there to be corrected
        g.locator("#set-LLM_BACKEND").select_option("local")
        expect(row("LOCAL_MODEL")).to_be_visible()
        # Changed by voice while the page is open
        expect(row("LUNA_EYES")).to_have_count(0)
        her.settings.change(her.engine, "LUNA", "on")
        expect(row("LUNA_EYES")).to_be_visible()
        # Her words stand here only when she isn't on the desktop: there she has her own speech bubble
        her.engine._mate = object()
        her.engine._emit("message", {"role": "assistant", "content": "Done, all of it!"})
        g.wait_for_timeout(300)
        expect(g.locator("#bubble")).not_to_contain_text("Done")
        her.engine._mate = None
        her.engine._emit("message", {"role": "assistant", "content": "Done, all of it!"})
        expect(g.locator("#bubble")).to_have_text("Done, all of it!")
        # What the user wrote is only text, and comes at once when she learns it
        g.goto(f"{her.url}?page=memory")
        expect(g.locator("#panel")).to_contain_text("<img src=x onerror=alert(1)>")
        expect(g.locator("#panel img")).to_have_count(0)
        her.engine._memory.keep("fact", "Likes tea")
        expect(g.locator("#panel")).to_contain_text("Likes tea")
        # The welcome is remembered
        os.environ["WELCOMED"] = ""
        g.goto(f"{her.url}?page=welcome")
        g.locator("#welcome-name").fill("Sara")
        g.keyboard.press("Enter")
        expect(g.locator(".step h1")).to_have_text("Can you hear me?")
        g.get_by_role("button", name="Skip the tour").click()
        expect(g.locator("#title")).to_have_text("What can I say?")
        b.close()
    her.close()
    if wrong or (os.environ["CALL_ME"], os.environ["WELCOMED"]) != ("Sara", "on"):
        sys.exit(f"WRONG {wrong} {os.environ['CALL_ME']!r} {os.environ['WELCOMED']!r}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        sys.exit(check())
    if sys.argv[1:2] == ["serve"]:
        her = Pretend(int(sys.argv[2]))
        her.fill()
        print(her.url)
        threading.Event().wait()
    pictures(sys.argv[1] if len(sys.argv) > 1 else "settings-pictures")
