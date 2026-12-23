<div align="center">

# A.N.G.E.L — Variant I

**A 3D companion who lives on your Windows desktop, talks out loud, and uses the mouse for you.**

<img src="docs/desktop.png" alt="Angel sitting on a window on the desktop" width="760"/>

</div>

She skydives in when you start her, walks along the taskbar, sits on your windows and enjoys head pats. Ask her to do something and she flies to the button and presses it with her own hand.

## Install

Open **PowerShell** (press Start, type `powershell`, press Enter), paste this and press Enter:

```powershell
irm https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.ps1 | iex
```

**Prefer one click?** Download [Install-Angel.bat](https://github.com/reshamkumar8899-droid/ANGEL-V1/releases/latest/download/Install-Angel.bat) and double-click it. Windows may warn you because the file isn't signed: choose **More info**, then **Run anyway**.

Both do the same: they install Python and Node.js if you don't have them, put Angel in one folder (`%LOCALAPPDATA%\Programs\Angel`), add an **Angel** shortcut to your desktop and start her. You need Windows 10 or 11. The first time takes a few minutes. Run it again to update her; your settings and chats stay.

<details>
<summary>Install by hand</summary>

1. Install [Python 3.12](https://www.python.org/downloads/) (tick **Add Python to PATH**) and [Node.js](https://nodejs.org/).
2. [Download Angel](https://github.com/reshamkumar8899-droid/ANGEL-V1/archive/refs/heads/master.zip) and unzip it.
3. Double-click **ANGEL.bat**. For a normal window instead of the desktop, run `ANGEL.bat window`.

</details>

**To remove her:** close Angel, then delete that folder and the shortcut.

## Her brain

She can open apps, set reminders, control music and move without any brain. For chatting and bigger jobs, pick one. Neither needs a key.

| | Free brain (Gemma) | Smart brain (Luna) |
|---|---|---|
| What it is | [Ollama](https://ollama.com/download) with `gemma3:4b`, on your own computer | OpenAI's GPT-6 Luna, through your own ChatGPT app login |
| Good at | Chatting, simple jobs | Longer jobs, drawing, making small apps |
| Private | Your questions stay on your computer | Your questions go to OpenAI |
| Costs | Free, about 4 GB to download | Uses your ChatGPT plan's allowance |
| Turn it on | Say yes in the installer, or run `ollama pull gemma3:4b` | Install the ChatGPT desktop app and sign in, then write `LUNA=on` in the `.env` file in Angel's folder |

With both, she uses Luna and **switches to Gemma by herself** when Luna can't answer, then back again. Ask her "which brain are you using?" any time.

**Eyes (optional):** add `LUNA_EYES=on` too, and Luna also gets a picture of the window Angel is working in. She can then use things without normal buttons, move sliders, drag and draw. A picture is only taken during a job you give her, only of that window, with password boxes blacked out. She takes none of password managers and private browser windows.

## Talking to her

<img src="docs/message.png" alt="Angel sitting on a window with her message box open" width="760"/>

- Say it in one go: **"Angel, open YouTube"**. No shouting and no waiting. If you only say "Angel?", she answers and then listens.
- After she replies you can keep talking for a few seconds without saying her name.
- Or hold **Ctrl+Space** in any program, talk, and let go. (off while a game is in front, because Minecraft uses the same keys: say her name there)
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
| "make me a calculator", then "make it pink" | Writes a small app, tests it, opens it and keeps it in your `Angel apps` folder (needs Luna) |
| "17 times 23" | Does the sum |
| "hello", "dance", "I love you", "salute" | She answers and moves |
| "open spotify", "open youtube and play lofi" | Opens apps from your Start menu, or searches YouTube |
| "volume up", "pause", "next song" | Controls sound and music |
| "take a screenshot" | Saves one for you |
| "remind me to drink water in 10 minutes" | Reminds you out loud |
| Anything else | Answers with AI, and searches the web when it helps |

Every answer is spoken as well as shown.

<img src="docs/make-app.png" alt="Angel next to a calculator she made" width="760"/>

### How she stays careful

She asks before pressing things like Send, Delete, Buy or Install, unless you named that button yourself. She closes one window per request, and always asks before closing a terminal or code editor. She never types into password boxes. Say or type **stop**, press **Esc**, or just move the mouse to take over.

She isn't perfect: long jobs with many steps can go wrong, and she doesn't work in most games. Watch her when it matters.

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
| "Ports may already be in use" | Angel is already open. Close the other window first. |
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
