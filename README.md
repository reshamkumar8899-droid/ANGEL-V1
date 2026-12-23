<div align="center">

# A.N.G.E.L — Variant I

**A 3D companion who lives on your Windows desktop, talks out loud, and uses the mouse for you.**

<img src="docs/desktop.png" alt="Angel sitting on a window on the desktop" width="760"/>

</div>

She skydives in when you start her, walks along the taskbar, sits on your windows and enjoys head pats. Ask her to do something and she flies to the button and presses it with her own hand.

## Install

1. Install [Python 3.12](https://www.python.org/downloads/) (tick **Add Python to PATH**) and [Node.js](https://nodejs.org/).
2. [Download Angel](https://github.com/reshamkumar8899-droid/ANGEL-V1/archive/refs/heads/master.zip) and unzip it.
3. Double-click **ANGEL.bat**. The first start sets everything up and takes a few minutes. After that she jumps straight onto your desktop.

She can open apps, set reminders, control music and move straight away. No account or key is needed.

**To give her a brain:** install [Ollama](https://ollama.com/download), then run `ollama pull gemma3:4b` once in a terminal (about 3 GB). It runs on your own computer, free, and with an NVIDIA card it also makes her hearing four times faster.

Prefer a normal window? Run `ANGEL.bat window`.

## Talking to her

- Say it in one go: **"Angel, open YouTube"**. No shouting and no waiting. If you only say "Angel?", she answers and then listens.
- After she replies you can keep talking for a few seconds without saying her name.
- Or hold **Ctrl+Space** in any program, talk, and let go.
- Green bars next to her head mean she hears a voice. Below her you see what she understood.

Her hearing runs on your computer: no sound is saved or sent anywhere, and talk that isn't for her is dropped. She ignores everyone while Windows is locked. The first start downloads her ears (150 to 460 MB).

## Playing with her

| Do this | What happens |
|---|---|
| Click her | Opens the message box |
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
| "17 times 23" | Does the sum |
| "hello", "dance", "I love you", "salute" | She answers and moves |
| "open spotify", "open youtube and play lofi" | Opens apps from your Start menu, or searches YouTube |
| "volume up", "pause", "next song" | Controls sound and music |
| "take a screenshot" | Saves one for you |
| "remind me to drink water in 10 minutes" | Reminds you out loud |
| Anything else | Answers with AI, and searches the web when it helps |

Every answer is spoken as well as shown.

**She stays careful.** She asks before pressing things like Send, Delete, Buy or Install, unless you named that button yourself. She never types into password boxes. Say or type **stop**, press **Esc**, or just move the mouse to take over. She finds buttons through Windows accessibility, the way screen readers do, so she can't press things in most games or drawings.

She remembers your chats between sessions, in a file that stays on your computer.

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
| Setup stopped halfway | Check your internet and open **ANGEL.bat** again. |

## For developers

`angel.py` is the backend (AI, voice, memory), `hands.py` finds buttons and uses the mouse and keyboard. `web/avatar.js` draws her and `web/mate.js` is her life on the desktop. `overlay/` is the see-through window.

```
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest tests
```

## License

The code is [MIT](LICENSE). The included avatar, "Darkness Shibu", is CC0 (free for any use).

Credits and licences: see [CREDITS.md](CREDITS.md).
