<div align="center">

# A.N.G.E.L — Variant I

**A 3D companion who lives on your desktop, talks out loud, and on Windows even uses the mouse for you.**

<img src="docs/desktop.png" alt="Angel sitting on a window on the desktop" width="760"/>

</div>

She skydives in when you start her, walks along the taskbar, sits on your windows and enjoys head pats. Ask her to do something and she flies to the button and presses it with her own hand.

## Install

### Windows

Open **PowerShell** (press Start, type `powershell`, press Enter), paste this and press Enter:

```powershell
irm https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.ps1 | iex
```

**Prefer one click?** Download [Install-Angel.bat](https://github.com/reshamkumar8899-droid/ANGEL-V1/releases/latest/download/Install-Angel.bat) and double-click it. Windows may warn you because the file isn't signed: choose **More info**, then **Run anyway**.

Both do the same: they install Python and Node.js if you don't have them, put Angel in one folder (`%LOCALAPPDATA%\Programs\Angel`), add an **Angel** shortcut to your desktop and start her. You need Windows 10 or 11. The first time takes a few minutes. Run it again to update her; your settings and chats stay.

### Mac and Linux

Open **Terminal**, paste this and press Enter:

```sh
curl -fsSL https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.sh | sh
```

It brings its own Python, puts Angel in one folder (`~/.angel`) and starts her. Next time, open **Angel** on your Mac's desktop or in the app menu of Linux. Run it again to update her. Linux may ask for your password once or twice, for the microphone package and the safe window she runs in.

<img src="docs/mac.png" alt="Angel on a Mac, next to the calculator she just opened" width="560"/>

| | Windows | Mac and Linux |
|---|---|---|
| Lives on your desktop, sits on windows, moods | ✅ | ✅ |
| Hears you, talks, every language | ✅ | ✅ |
| Opens apps and websites, volume, music, screenshots | ✅ | ✅ |
| Reminders, chatting, writing programs | ✅ | ✅ |
| Uses the mouse and keyboard for you, sees the screen | ✅ | Not yet. She tells you so |
| Hold to talk | Ctrl+Space | Control+Option on a Mac, Ctrl+Space on Linux with X11 |

- **Mac:** allow the microphone when your Mac asks. Keep the small Terminal window open: she lives in there. For screenshots, allow Terminal under Privacy & Security, Screen Recording.
- **Linux with Wayland** (most new versions): she can't see where most of your windows are, so she sits on fewer of them, and there is no hold-to-talk key. Say her name instead.
- **To remove her:** close Angel, then delete `~/.angel` and the shortcut.

<details>
<summary>Install by hand (Windows)</summary>

1. Install [Python 3.12](https://www.python.org/downloads/) (tick **Add Python to PATH**) and [Node.js](https://nodejs.org/).
2. [Download Angel](https://github.com/reshamkumar8899-droid/ANGEL-V1/archive/refs/heads/master.zip) and unzip it.
3. Double-click **ANGEL.bat**. For a normal window instead of the desktop, run `ANGEL.bat window`.

</details>

**To remove her from Windows:** close Angel, then delete that folder and the shortcut.

## Her brain

She can open apps, set reminders, control music and move without any brain. For chatting and bigger jobs, pick one. Neither needs a key.

| | Free brain (Gemma) | Smart brain (Luna) |
|---|---|---|
| What it is | [Ollama](https://ollama.com/download) with `gemma3:4b`, on your own computer | OpenAI's GPT-6 Luna, through your own ChatGPT app login |
| Good at | Chatting, simple jobs | Longer jobs, drawing, making small apps |
| Private | Your questions stay on your computer | Your questions go to OpenAI, and for jobs on the screen also the words in that window (see below) |
| Costs | Free, about 4 GB to download | Uses your ChatGPT plan's allowance |
| Turn it on | Say yes in the installer, or run `ollama pull gemma3:4b` | Install the ChatGPT desktop app and sign in, then write `LUNA=on` in the `.env` file in Angel's folder |

With both, she uses Luna and **switches to Gemma by herself** when Luna can't answer, then back again. Ask her "which brain are you using?" any time.

**What Luna gets:** what you ask, and the last few messages. When you give her a job or a question about the screen, also the title of the window, the names of its buttons, links and list entries, and what is written in its text boxes. Never what is in password boxes, and nothing from password managers and private browser windows. When she writes or changes a program for you, its code too.

**Eyes (optional):** add `LUNA_EYES=on` too, and Luna also gets a picture of the window Angel is working in. She can then use things without normal buttons, move sliders, drag and draw. A picture is only taken during a job you give her, only of that window, with password boxes blacked out. She takes none of password managers and private browser windows.

## Talking to her

<img src="docs/message.png" alt="Angel sitting on a window with her message box open" width="760"/>

- Say it in one go: **"Angel, open YouTube"**. No shouting and no waiting. If you only say "Angel?", she answers and then listens.
- After she replies you can keep talking for a few seconds without saying her name.
- Or hold **Ctrl+Space** in any program, talk, and let go. While a game is in front these keys belong to the game (in Minecraft they are sprint and jump), so say her name there.
- Green bars next to her head mean she hears a voice. Below her you see what she understood.

### In your language

Talk or type in your own language, and she does it and answers in that language: "एंजल, यूट्यूब खोलो", "Angel, abre YouTube", "エンジェル、元気？". You can switch at any time.

- This needs Luna to work well. Gemma only manages simple requests.
- It works best with an NVIDIA graphics card with 6 GB. Without one she uses a smaller model, which is much weaker outside English.
- If she keeps mishearing your language, say "listen in Marathi" (or your language). "Listen in every language" goes back. Tamil, Telugu and Bengali are still hard for her.

Her hearing runs on your computer: no sound is saved or sent anywhere, and talk that isn't for her is dropped. She ignores everyone while Windows is locked. The first start downloads her ears (150 MB, or 1.6 GB with a good graphics card).

## Playing with her

| Do this | What happens |
|---|---|
| Click her | Opens the message box. Close it with ✕, Esc or a click somewhere else |
| Rub her head with the mouse | Head pats |
| Drag her and let go | She skydives down and lands on whatever is below |
| Move the mouse near her | She looks at it and reaches for it |
| Right-click her | Menu: talk, size, sit, chat history, close |
| Press Alt+F4 twice after clicking her | Closes her too |

## What she can do

| Say or type | What happens |
|---|---|
| "click sign in", "double click report", "scroll down" | Flies there and uses the mouse |
| "open notepad and type hello" | Does several steps in a row |
| "new tab", "go back", "press ctrl+s", "maximize" | Uses the keyboard and windows |
| "fill in this form with my name", "turn on dark mode" | Looks at the screen and works out the steps herself |
| "where's the save button?", "how do I change the font here?" | Flies there and points. You do the click |
| "what's on my screen?" | Looks at the window and tells you |
| "draw a house in Paint", "set the slider to the middle" | Uses the mouse on what she sees (needs Luna and eyes) |
| "no, make it 8 instead" while she works | Changes course and keeps the rest. Say "Angel" first, or type it |
| "after that, open YouTube" while she works | Does it when the first job is finished |
| "make me a calculator", then "make it pink" | Writes a small app, tests it, opens it and keeps it in your `Angel apps` folder (needs Luna) |
| "make a calculator in C in VS Code", then "run it" | Writes a real program in C, C++, Python, Java, JavaScript, C# and more, checks it if your computer can, and opens it in VS Code (needs Luna) |
| "17 times 23" | Does the sum |
| "hello", "dance", "I love you", "salute" | She answers and moves |
| "open spotify", "open youtube and play lofi" | Opens apps from your Start menu, or searches YouTube |
| "open WhatsApp", "open WhatsApp in the browser" | Opens the app if you have it. The second one opens the website |
| "volume up", "pause", "next song" | Controls sound and music |
| "take a screenshot" | Saves one for you |
| "remind me to drink water in 10 minutes", "remind me tomorrow at 5 pm to call mom", "wake me every day at 7 am" | Reminds you out loud |
| "what reminders do I have?", "cancel the reminder about water" | Lists or cancels them |
| Anything else | Answers with AI, and searches the web when it helps |

Every answer is spoken as well as shown.

<img src="docs/make-app.png" alt="Angel next to a calculator she made" width="760"/>

### How she stays careful

**How she works:** she looks at the window, does each step while Luna is still writing the next one, and looks again. A line under her says what she is doing. Most buttons she presses herself, so your mouse stays yours. She borrows it for drawing, dragging, double clicks and buttons Windows can't press for her. Grab it whenever you like: she waits, and goes on when you let go. The window she works in does come to the front.

**The whole computer:** she isn't stuck in one window. She can go to the desktop, open a page of the Windows settings, make and rename folders, use right-click menus and switch between programs. Try *"turn on dark mode"* or *"make a folder on my desktop called homework"*.

**Play with her:** pick her up with the mouse. She is cross for a moment, then she likes it. Put her down on a window or a tab and she sits there, also when you move the window. She makes little faces by herself.

**Watch her work:** when she writes a program, a board next to her shows the code word by word, and a new program also grows in VS Code while she writes it. During a job on the screen, a small list ticks off every step and shows the words she is typing. Her speech bubble writes itself while she talks.

She asks before pressing things like Send, Delete, Buy or Install, unless you named that button yourself. She closes one window per request, and always asks before closing a terminal or code editor. She never types into password boxes. Say or type **stop**, press **Esc**, or just move the mouse to take over.

She isn't perfect: long jobs with many steps can go wrong, and she can't play games for you: she keeps her hands off the mouse while a game is in front. Watch her when it matters.

She remembers your chats between sessions, in a file on your computer. With Luna on, the last few messages go along with each question.

<img src="docs/gestures.png" alt="Eight of Angel's movements: wave, heart, think, salute, clap, excited, shy and sad" width="760"/>

## Make her yours

**Another avatar:** replace `web/angel.vrm` with any VRM model, for example one you make in [VRoid Studio](https://vroid.com/en/studio). The movements adapt to the new body.

**Voice:** she uses a free natural voice that needs internet, and the Windows voice when offline. For other voices:
- **ElevenLabs:** put your key in `.env` as `ELEVENLABS_API_KEY`.
- **A cloned voice (needs an NVIDIA graphics card):** install [PyTorch](https://pytorch.org/get-started/locally/) and `coqui-tts`, then add a clean 10 to 30 second recording named `angel_voice.wav`. Only use your own voice, or one you have permission to use.

**Another AI:** set `LLM_BACKEND=openai` in `.env` and `OPENAI_BASE_URL` to use LM Studio or any OpenAI-compatible service.

## If something goes wrong

| Problem | Fix |
|---|---|
| "I'm already here, Daddy!" | Angel is already open. Look for her on your desktop. |
| "Angel is open" during an update | Right-click her, choose **Close Angel**, and run the installer again. |
| You can't see her after the first start | She needs internet the first time, to load her 3D parts. She keeps trying and appears when it is back. |
| She says her brain isn't running | Open Ollama, and check that you ran `ollama pull gemma3:4b`. |
| She doesn't hear you | Allow the microphone in Windows Settings, under Privacy & security. |
| Setup stopped halfway | Check your internet and run the installer again. |

## For developers

`angel.py` is the backend (AI, voice, memory), `hands.py` finds buttons and uses the mouse and keyboard, `ears.py` hears, `languages.py` handles other languages, `soul.py` is her character, `luna.py` talks to Luna and `apps.py` makes small apps. `web/avatar.js` draws her and `web/mate.js` is her life on the desktop. `overlay/` is the see-through window.

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest tests
```

## License

The code is [MIT](LICENSE). The included avatar, "Darkness Shibu", is CC0 (free for any use).

Credits and licences: see [CREDITS.md](CREDITS.md).
