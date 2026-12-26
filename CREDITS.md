# Credits

Angel uses ideas and formats from these projects. Thank you!

- **[Freefall](https://github.com/walidboulanouar/freefall)** (MIT): the short command lines the AI writes (`press #3`, `type #2 "..."`,
  `point #1 "..."`, `done "..."`) and parts of their instructions, the look-act-look loop, Guide mode (explain and point, never press),
  hold Ctrl+Space to talk, and starting the transcription in the pause before a sentence ends,
  and talking to GPT-6 Luna through the user's own Codex program, locked down (`luna.py`).
- **[Silero VAD](https://github.com/snakers4/silero-vad)** (MIT, Copyright (c) 2020-present Silero Team): `models/silero_vad.onnx`, hears what is speech.
- **[faster-whisper](https://github.com/SYSTRAN/faster-whisper)** and **[Whisper](https://github.com/openai/whisper)** (MIT): speech to text. With a graphics card, the [large-v3-turbo model converted by Mobius Labs](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo) (MIT).
- **[AnyASCII](https://github.com/anyascii/anyascii)** (ISC): finds her name in other alphabets.
- **[three-vrm](https://github.com/pixiv/three-vrm)** 3.3.3 (MIT, pixiv Inc.) and **[three.js](https://github.com/mrdoob/three.js)** 0.169.0 (MIT, three.js authors): drawing her. Both are in `web/vendor`, with their licences.
- **[Jeepney](https://gitlab.com/takluyver/jeepney)** (MIT): talks to the Linux desktop.
- **Weather:** [Weather data by Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
- **Money rates:** [Rates By Exchange Rate API](https://www.exchangerate-api.com).
- **Her avatar** "Darkness Shibu" (CC0): free for any use.
- **Letters:** [Baloo 2](https://github.com/EkType/Baloo2), [Exo 2](https://github.com/googlefonts/Exo-2.0), Rajdhani by the Indian Type Foundry and Share Tech Mono by Carrois Type Design
  (SIL Open Font License 1.1). Each licence is next to its font in `web/vendor/fonts`.

The MIT License, for Freefall (Copyright (c) 2026 Freefall contributors) and Silero VAD:

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
