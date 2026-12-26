<div align="center">

# A.N.G.E.L — Variant I

**A 3D companion who lives on your desktop, talks with you in your language, and uses the mouse and keyboard for you.**

Windows, Mac and Linux. Free and open source.

<img src="docs/desktop.jpg" alt="Angel sitting on a Notepad window on a Windows desktop" width="800"/>

</div>

She skydives in when you start her, walks around, sits on your windows and enjoys head pats. Ask her for something and she flies to the button and presses it with her own hand:

<div align="center">
<img src="docs/click.gif" alt="Angel flies to 'Bluetooth and devices' in the Windows settings and presses it" width="640"/>

*"Angel, click Bluetooth & devices"*
</div>

## Install

### Windows 10 and 11

**One click:** download [Install-Angel.bat](https://github.com/reshamkumar8899-droid/ANGEL-V1/releases/latest/download/Install-Angel.bat) and double-click it. Windows may warn you because the file isn't signed: choose **More info**, then **Run anyway**.

**Or one line:** open **PowerShell** (press Start, type `powershell`, press Enter) and paste this:

```powershell
irm https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.ps1 | iex
```

### Mac and Linux

Open **Terminal**, paste this and press Enter:

```sh
curl -fsSL https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.sh | sh
```

The first time takes 3 to 10 minutes. She brings everything she needs, lives in one folder, and says hello with a short welcome. She needs internet for the installation; after that she also appears without it.

**Updating:** she tells you when there is a new version. Say *"update yourself"*. Your settings, lists and chats stay. You can switch this off in her settings.

<table>
<tr>
<td><img src="docs/mac.jpg" alt="Angel on a Mac, next to a text she typed in TextEdit"/></td>
<td><img src="docs/linux.jpg" alt="Angel on Linux, sitting on a text editor"/></td>
</tr>
<tr>
<td align="center">On a Mac: <i>"open TextEdit and type Hello from your Mac, Sam!"</i></td>
<td align="center">On Linux: <i>"open text editor and type Hello from Linux, Sam!"</i></td>
</tr>
</table>

<details>
<summary><b>What to allow on a Mac, and what works on Linux</b></summary>

- **Mac:** your Mac asks before she may do things. Allow the **microphone** to talk to her. To let her click and type, switch on **Angel** in System Settings, Privacy & Security, **Accessibility**. For screenshots and "what's on my screen?" also in **Screen Recording**. Her settings window shows what is still missing.
- **Linux with X11:** everything works.
- **Linux with Wayland** (the newest Ubuntu, Fedora and KDE versions have nothing else): Wayland lets no program use the mouse and keyboard for you, so she can't click or type there, and she tells you so. She also can't see most windows to sit on, and there is no key to hold for talking. Talking, apps, websites, music, reminders, lists and chatting work.

</details>

## Talk to her

- Say it in one go: **"Angel, open YouTube"**. No shouting and no waiting. After she replies you can go on for a few seconds without her name.
- Or hold **Ctrl+Space** (on a Mac **Control+Option**), talk, and let go. While a game is in front, these keys belong to the game.
- Or click her and type.
- **Talk in your own language.** "एंजल, यूट्यूब खोलो", "Angel, abre YouTube", "エンジェル、元気？": she does it and answers in that language. You can also ask for two things at once: *"what's the weather in Lahore, and then open Notepad"*.

Other languages need Luna to work well (see [Her brain](#her-brain)), and she hears them best with an NVIDIA graphics card with 6 GB. If she keeps mixing languages up, choose yours in her settings.

## What she can do

You don't have to learn any of these words. They are only examples.

### Use your computer

| Say or type | What happens |
|---|---|
| "click sign in", "scroll down", "new tab", "press ctrl+s" | Flies there and does it |
| "open notepad and type hello" | Does several steps in a row |
| "turn on dark mode", "make a folder on my desktop called homework" | Works out the steps herself |
| "where's the save button?" | Flies there and points. You do the click |
| "what's on my screen?" | Looks at the window and tells you |
| "open WhatsApp", "open YouTube and play lofi", "next song" | Apps, websites and music |
| "volume to 40", "make the screen darker", "how much battery is left?" | Sound, screen and computer |
| "find my file called tax" | Shows what she found, and opens the one you choose |
| "take a screenshot", "lock the computer" | Does it |

### Write and translate

<img src="docs/polite.jpg" alt="Angel made the text in a Notepad window more polite and offers to undo it" width="640"/>

- Select a text anywhere and say *"make this more polite"*, *"fix the spelling"*, *"translate this into Hindi"*, *"explain this"* or *"read this out loud"*. *"Undo"* brings the old text back.
- Say *"write down what I say"* and she types every sentence where you clicked, until you say *"stop dictation"*.

### Remember things for you

<img src="docs/list.jpg" alt="Angel sitting on a window with a shopping list on the board next to her" width="640"/>

- **Lists and notes:** *"add milk and eggs to my shopping list"*, *"note: the door code changes on Friday"*. Click a line to tick it.
- **Reminders and timers:** *"remind me tomorrow at 5 pm to call mom"*, *"wake me every day at 7 am"*, *"set a timer for 10 minutes"*, *"help me focus for 25 minutes"*.
- **Facts:** *"remember that my sister's birthday is on 4 May"*. Ask *"what do you know about me?"* and delete whatever you like.
- **Your day:** *"what's my day like?"* tells you the weather, reminders and lists.
- **Routines:** *"when I say good night, pause the music and lock the computer"*.

### Make programs

*"Make me a calculator"*, then *"make it pink"*: she writes a small app, tests it and opens it. *"Make a calculator in C in VS Code"* gives you a real program in C, C++, Python, Java, JavaScript, C# and more. A board next to her shows the code while she writes. This needs Luna.

## Play with her

<img src="docs/gestures.png" alt="Eight of Angel's movements: wave, heart, think, salute, clap, excited, shy and sad" width="760"/>

- Pick her up with the mouse: she is cross for a moment, then she likes it. Put her down on a window and she sits there, also when you move it.
- Rub her head for head pats. Say *"dance"*, *"sleep"*, *"sit on the window"* or *"I love you"*.
- *"Make yourself bigger"*, *"go left"*. Drop any `.vrm` avatar on her, for example one from [VRoid Studio](https://vroid.com/en/studio), and she can wear it.
- She lives next to the clock too: click her picture there to call her, right-click it for the menu. Say *"hide"* and she is gone but still listens and reminds you. *"Angel, come back"* brings her back.

## Make her yours

<img src="docs/settings.jpg" alt="Angel's settings window" width="640"/>

Say *"open your settings"*. No files to edit: her name for you, three manners (playful, calm, professional), voices with speed and pitch, languages, her brain, size, colours and text size. You can also see everything she remembers and did, and delete it.

## Her brain

Apps, reminders, lists, music and clicks work without any AI. For chatting and bigger jobs, pick one. Neither needs a key.

| | Free brain (Gemma) | Smart brain (Luna) |
|---|---|---|
| What it is | [Ollama](https://ollama.com/download) with `gemma3:4b`, on your own computer | OpenAI's GPT-6 Luna, through your own ChatGPT app login |
| Good at | Chatting, simple jobs | Longer jobs, every language, writing, making programs |
| Private | Your questions stay on your computer | Your questions go to OpenAI (see below) |
| Costs | Free, about 4 GB to download | Uses your ChatGPT plan's allowance |
| Turn it on | Say yes in the installer | Install the ChatGPT desktop app and sign in, then her settings, **Brain**, **Use Luna** |

With both, she uses Luna and **switches to Gemma by herself** when Luna can't answer, then back again. LM Studio and other OpenAI-compatible services work too.

## Private and careful

- **Her hearing runs on your computer.** No sound is saved or sent anywhere, and talk that isn't for her is dropped. She ignores everyone while the computer is locked.
- **What Luna gets, if you switch it on:** what you ask and the last few messages, and texts you ask her to change. For jobs on the screen also the title of that window, its buttons and lists, and what is written in its text boxes. Never password boxes, password managers or private browser windows.
- **Luna may see** is a separate switch. With it she also gets a picture of the one window Angel works in, only during a job.
- **Other addresses:** Microsoft or ElevenLabs for her voice, open-meteo.com for the weather (only the name of your city), open.er-api.com for money rates, a web search when a question needs one, and GitHub for updates.
- **She asks first** before pressing things like Send, Delete, Buy or Install, unless you named that button yourself. She never types into password boxes.
- **You are in charge.** Say or type *"stop"*, press **Esc**, or just grab the mouse.
- Everything she remembers is in files in her own folder. On Windows and Mac you can hide her from screen sharing.

**She isn't perfect.** Small jobs on the screen can take 7 to 20 seconds, long jobs with many steps can go wrong, and she can't play games for you. Watch her when it matters.

## If something goes wrong

| Problem | Fix |
|---|---|
| "I'm already here!" | She is already open. Look for her on your desktop or next to the clock |
| She doesn't hear you | Allow the microphone in the settings of your computer, and choose the right one in her settings, **Hearing** |
| She says her brain isn't running | Open Ollama, or run the installer again and say yes to the free brain |
| She can't click on a Mac | Allow **Angel** under Privacy & Security, Accessibility |
| Setup stopped halfway | Check your internet and run the installer again |
| Python was removed or she doesn't start | Run the installer again. Your things stay |
| Something else | Look at `angel.log` in her folder, and [tell me about it](https://github.com/reshamkumar8899-droid/ANGEL-V1/issues). Read it first: it can contain private things |

### Remove her

- **Windows:** Settings, Apps, Installed apps, **Angel**, Uninstall.
- **Mac and Linux:** `sh ~/.angel/uninstall.sh`

<details>
<summary>If your computer doesn't allow scripts</summary>

Close her from her picture next to the clock. Copy `angel_memory.db` and `.env` from her folder if you want to keep her memory and settings. Then delete the folder `%LOCALAPPDATA%\Programs\Angel` and the Angel shortcuts on your desktop, in the Start menu and in Startup.

</details>

## For developers

```
git clone https://github.com/reshamkumar8899-droid/ANGEL-V1
cd ANGEL-V1
ANGEL.bat                  # Windows. On Mac and Linux: sh ANGEL.sh
.venv\Scripts\python -m pip install pytest
.venv\Scripts\python -m pytest tests
```

| Files | What they do |
|---|---|
| `angel.py`, `soul.py` | The engine, and her character |
| `luna.py`, `languages.py`, `ears.py` | Her smart brain, other languages, her hearing |
| `hands.py` with `hands_windows.py`, `hands_mac.py`, `hands_linux.py` | Finds buttons and uses the mouse and keyboard |
| `controls.py`, `machine.py`, `desk.py`, `files.py` | Sound, screen, apps and files |
| `skills.py`, `keeping.py`, `clocks.py`, `routines.py`, `day.py` | Lists, reminders, timers, routines |
| `writing.py`, `dictation.py`, `apps.py` | Texts, dictation, making programs |
| `settings.py`, `panel.py`, `update.py` | Her settings window and updates |
| `web/`, `overlay/` | How she looks and moves, and her see-through window |

More than 2,600 tests run on Windows, Mac and Linux, and every version is installed on clean computers before it is published. Found a security problem? See [SECURITY.md](SECURITY.md).

## License

The code is [MIT](LICENSE). The included avatar, "Darkness Shibu", is CC0 (free for any use). Thanks to everyone in [CREDITS.md](CREDITS.md), above all to [Freefall](https://github.com/walidboulanouar/freefall).
