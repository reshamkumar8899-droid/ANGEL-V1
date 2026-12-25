"""
Every language. Angel hears and answers in the language she is spoken to, but her commands are English:
the brain turns a request into English first, and her fixed lines back into the user's language.
"""

import difflib
import functools
import re
import unicodedata

from anyascii import anyascii

# ── Her name in other alphabets ───────────────────────────
# Written with Latin letters: एंजल emjl, اینجل ynjl, ஏஞ்சல் encl, Энджел endzhel, エンジェル enjieru, 엔젤 enjel
_NAME = re.compile(r"'?[aeiouy]{0,4}(?:[nm]g?y?(?:d?zh|tz|j|c|ch|sh)[aeiouy']*|n'?ge?|gge)l[aeiouy]{0,2}(?:ji)?|[ae]{1,2}[nm]gl")
_NOT_NAME = re.compile(r"[ae]m?n?j[a]?l[iy]+")     # अंजलि, the name Anjali
# Anjali, Anchal and "finger" (انگلی) sound like her name too
_OTHERS = frozenset("انجلی آنجلی انگلی آنچل आँचल आंचल अंचल".split())
# "हे एंजल" only calls her
_HEY = frozenset("हे है हेलो हैलो हेल्लो हलो हाय हाई अरे आरे अरी ओ ओए ए ऐ सुनो सुन सुनिए अच्छा यार ہے ہیلو ہلو ہائے ہائی ارے او اوئے اے سنو سن سنیے اچھا یار".split())
_PLEASE = frozenset("प्लीज़ प्लीज जल्दी अभी پلیز جلدی ابھی".split())
_NAME_CJK = re.compile(r"^(?:[^\w]*(?:嘿|嗨|你好|喂|ねえ|ねぇ|ハイ|ヘイ|おい|야|헤이)[\s,，、。!！]*)?"
                       r"(?:エンジェル|エンゼル|アンジェル|アンヘル|안젤|엔젤|앤젤|에인절|安吉[尔爾]|安[琪其]儿?[尔爾兒]?|天使)(?:さん|ちゃん|아|야)?[\s,，、。!！?？]*")


def foreign(text: str) -> bool:
    """Is it written in another alphabet?"""
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(ord(c) > 0x24F for c in letters) * 3 > len(letters)


def _bare(word: str) -> str:
    return word.strip(".,!?;:।۔؟،!…\"'")


def called(text: str):
    """(was she called?, the rest) for text in another alphabet: her name among the first three words, or the last."""
    m = _NAME_CJK.match(text)
    if m:
        return True, text[m.end():].strip()
    words = text.split()
    last = len(words) - 1 - (len(words) > 1 and _bare(words[-1]) in _PLEASE)
    for i in [*range(min(3, len(words))), last] if words else []:
        sound = re.sub(r"[^a-z']", "", anyascii(words[i]).lower())
        if _NAME.fullmatch(sound) and not _NOT_NAME.fullmatch(sound) and _bare(words[i]) not in _OTHERS:
            before, after = words[:i], words[i + 1:]
            if all(_bare(w) in _HEY for w in before) or len(before) == 1 and not (not after and is_one(before[0], YES | NO | STOP)):
                before = []                     # "हे एंजल" is only her name, but "रुको एंजल" means stop
            return True, " ".join(before + after).strip()
    return False, text


def flat(text: str) -> str:
    """'Ángel, ¿cómo estás?' -> 'Angel, ¿como estas?', so her name is found with accents too."""
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


# ── Yes, no and stop never wait for the brain, and never depend on a guess ──
def _words(text):
    return frozenset(w.strip() for w in text.split("|"))


YES = _words("हाँ|हां|जी हाँ|जी हां|हाँ जी|हां जी|हाँ करो|ठीक है|कर दो|यस|haan|haan ji|ji haan|haan karo|theek hai|kar do|ہاں|جی ہاں|ہاں جی|ہاں کرو|ٹھیک ہے|کر دو|یس|হ্যাঁ|ঠিক আছে|ஆம்|ஆமா|சரி|అవును|సరే|"
             "होय|ठीक आहे|હા|ઠીક છે|ಹೌದು|ಸರಿ|അതെ|ശരി|ਹਾਂ|ਹਾਂ ਜੀ|sí|si|claro|dale|vale|hazlo|oui|d'accord|vas y|ja|klar|mach das|sì|certo|va bene|sim|pode|"
             "да|давай|хорошо|так|evet|tamam|نعم|أجل|ايوه|بله|آره|ya|iya|boleh|có|được|vâng|はい|うん|いいよ|お願い|네|응|예|그래|是|是的|好|好的|可以|tak|dobrze|"
             "ναι|כן|ใช่|ได้|igen|ano|joo|kyllä|ndiyo|opo")
NO = _words("नहीं|नही|ना|जी नहीं|नहीं जी|नहीं करो|मत करो|मत करना|रहने दो|नो|na|nahi|nahin|ji nahi|nahi ji|nahi karo|mat karo|mat karna|rehne do|"
            "نہیں|نہ|نا|جی نہیں|نہیں جی|نہیں کرو|مت کرو|مت کرنا|رہنے دو|نو|না|இல்லை|வேண்டாம்|లేదు|వద్దు|नाही|नको|ના|નહીં|ಇಲ್ಲ|ಬೇಡ|ഇല്ല|വേണ്ട|ਨਹੀਂ|"
            "no|non|nein|não|nao|нет|не надо|ні|hayır|لا|نه|tidak|jangan|không|đừng|いいえ|いや|だめ|ダメ|やめて|아니|아니요|하지 마|不|不要|不行|nie|nee|nej|"
            "όχι|לא|ไม่|nem|ne|ei|nu|hapana|hindi")
STOP = _words("रुको|रुक|रुक जा|रुक जाओ|रोको|रोक दो|ठहरो|बंद करो|बस|बस कर|बस करो|चुप|चुप करो|चुप रहो|चुप हो जाओ|स्टॉप|नहीं रुको|"
              "ruko|ruk|ruk ja|ruk jao|roko|rok do|thehro|band karo|bas|bas kar|bas karo|chup|chup karo|chup raho|chup ho jao|nahi ruko|"
              "رکو|رک|رک جا|رک جاؤ|روکو|روک دو|ٹھہرو|بند کرو|بس|بس کر|بس کرو|چپ|چپ کرو|چپ رہو|چپ ہو جاؤ|اسٹاپ|سٹاپ|نہیں رکو|থামো|நிறுத்து|ఆపు|थांब|અટકો|ನಿಲ್ಲಿಸು|നിർത്തൂ|ਰੁਕੋ|para|detente|basta|alto|arrête|"
              "stopp|halt|aufhören|fermati|pare|стоп|хватит|остановись|dur|توقف|قف|berhenti|stop|dừng lại|止めて|止まって|ストップ|やめて|멈춰|그만|停|停下|停止|przestań|"
              "zatrzymaj się|stoppen|sluta|σταμάτα|די|עצור|หยุด")


@functools.lru_cache(maxsize=None)
def _only(words):
    one = "(?:" + "|".join(map(re.escape, sorted(words, key=len, reverse=True))) + ")"
    return re.compile(rf"(?:angel )?{one}(?: {one})*(?: angel)?")


def is_one(text: str, words) -> bool:
    """One of these words, also twice or two together: "रुको रुको", "haan kar do", "ruko Angel"."""
    text = re.sub(r"[.,!?;:।۔؟،、。！？…¡¿\"-]+", " ", text.lower()).split()
    return len(text) <= 10 and bool(_only(words).fullmatch(" ".join(text)))


def alphabet(text: str) -> str:
    """'DEVANAGARI', 'ARABIC', 'LATIN' ..."""
    return next((unicodedata.name(c, "?").split()[0] for c in text if c.isalpha() and ord(c) > 0x24F), "LATIN")


def sounds_in(heard: str, said: str) -> bool:
    """Is this part of what was said, only written in another alphabet? 'ہاں ڈیڈی' is 'हाँ, Daddy?'. Compares the consonants."""
    def bones(text):
        text = re.sub(r"[^a-z]|[aeiouwyh]", "", anyascii(text).lower()).translate(str.maketrans("nzgqc", "mjkkk"))
        return re.sub(r"(.)\1+", r"\1", text)
    heard, said = bones(heard), bones(said)
    if len(heard) < 6:                          # too short to look for inside a long sentence
        return bool(heard) and heard == said
    return any(difflib.SequenceMatcher(None, said[i:i + len(heard)], heard, False).ratio() >= 0.9 for i in range(max(1, len(said) - len(heard) + 1)))


# ── English or not? ───────────────────────────────────────
_COMMON = frozenset("""a about add after again all am an and angel any are at back be because been before best big book bored but buy by call can cat change
check clear click close come computer cool could cute daddy day delete did do does doing done down draw email enter every file find first fix folder for
from game get give go going good got great guess had happy has have he hello help her here hey hi him his hot how i if i'm in into is it it's joke just keep
know last left let like listen little long look love lunch make many maybe me mean message more morning much music my name need new next nice night not nothing
now of off old on one open or our out page paste pause people play please press put read really remind reply right sad save say screen scroll search see
select send set she show sing sleep so some something song sorry start stop story sure take talk tell than thank thanks that that's the their them then
there these they thing think this time tired to today tomorrow tonight too try turn two type undo up us use very volume wait wake want was watch we
weather website well went were what what's when where which who why will window with word work would write wrong year yes you your you're youtube notepad
chrome google spotify discord settings calculator minutes seconds lofi cute
restart minimize maximize restore switch tabs windows skip cancel never mind bye goodbye quiet repeat timer order install uninstall update download
record everything empty resume fix lock leave meeting reminder explain translate summarize describe
run execute build create develop generate convert lower refresh version downloaded installed louder quieter question answer solve brightness""".split())


# Hindi orders around an English word: "enter dabao" is "press Enter", not the text "dabao"
HINGLISH = re.compile(r"\b(?:kar(?:o|do|na|ke|ein)?|krd?o?|kijiye|dabaa?o?|likh(?:o|na)?|khol(?:o|na)?|baja(?:o|na)?|badha(?:o|na)?|hata(?:o|na)?|chala(?:o|na)?|chalu|bhej(?:o|na)?|jao|"
                      r"bana(?:o|na)?|laga(?:o|na)?|roko|sunao|batao|dikhao|padho|gaa?na|wal[aei]|chahiye|mujhe|nahi)\b", re.I)


_SHORT = {"whats": "what's", "wats": "what's", "hows": "how's", "wheres": "where's", "whos": "who's", "whens": "when's", "dont": "don't", "im": "I'm", "ive": "I've", "lets": "let's", "pls": "please", "plz": "please", "plse": "please", "u": "you", "ur": "your"}


def spelled(text: str) -> str:
    """'whats the time pls', the way many people type -> "what's the time please". Only the beginning and a please at the end: the rest can be words to keep or to type."""
    word = lambda m: _SHORT[m[0].lower()]  # noqa: E731
    text = re.sub(r"(?<=\w)([ ,]+)(?:pls|plz|plse)(?=[ .!?]*$)", r"\1please", text, flags=re.I)
    m = re.match(r"\s*(?:(?:hey|hi|ok|okay|and|so|angel|pls|plz|plse|please)[ ,.!]+)*(?:(?:whats|wats|hows|wheres|whos|whens|dont|im|ive|lets)\b|(?:can|could|will|would|do|did|are|who are|what are|what can|what do|how are|where are|how do) (?:u|ur)\b)?", text, re.I)
    meant = re.sub(rf"\b(?:{'|'.join(_SHORT)})\b", word, m[0], flags=re.I) + text[m.end():] if m[0] else text
    return text if re.match(r"\s*im\b", text, re.I) and not english(meant) else meant           # "im Haus" is German


def english(text: str) -> bool:
    if foreign(text) or re.search(r"\b(?:ka|ki|ke|ko|hai|hain|kya|mera|meri|mere|mein|bhi)\b", text, re.I):
        return False
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", text.lower())
    apps = {"youtube", "notepad", "chrome", "google", "spotify", "discord", "angel", "daddy", "whatsapp", "minecraft",      # the same in every language
            "app", "program", "programming", "code", "c", "vs", "game", "python", "java", "ok", "okay", "no"}
    judged = [w for w in words if w not in apps]
    if not judged:
        return True
    return sum(w in _COMMON for w in judged) * 5 >= len(judged) * 2


# ── What the brain is asked ───────────────────────────────
TOGETHER = """

THIS MESSAGE IS PROBABLY NOT IN ENGLISH. It usually comes from speech recognition, so words can be misspelled, and a language can be written in the alphabet of another: Tamil, Telugu, Marathi, Gujarati or Bengali in Hindi letters, Hindi or Urdu in Latin letters. Say it aloud in your head and go by the sound.
Answer with exactly two lines, nothing before them:
LANGUAGE: the language it is spoken in (English if it is English after all)
DO: or SAY: as follows.

DO: is for anything to be done, opened, played, written, made, closed, found, explained or remembered on the computer, any question about the screen, their reminders, lists, notes, files and routines, their day ("briefing": DO: what's my day like), what you know about them, the time, and anything that needs today's weather, news or prices. You really can do all of that: you have hands and eyes, so never say you can't. After DO: write the request as one short order IN ENGLISH, whatever language it came in. Only names, and words to be typed, searched or sent, stay exactly as they are.
SAY: is for everything else: chat, feelings, facts, stories. After SAY: write your answer as Angel, in the user's language and the alphabet people use for it.

Orders about yourself are DO: too: "hide", "come back", "where are you", "restart yourself", "close yourself", "open your settings", "change your voice", "is there an update for you", "which version are you", "what can you do".
The same for your name for the user, your voice, your manner, your brain and your ears. Use these words: "call me Sam", "don't call me Daddy", "talk slower" (faster, louder, quieter), "be quiet", "you can talk again", "use a man's voice", "be more professional" (calm, playful), "use Luna", "use Gemma", "stop listening", "listen again". When they tell you their name: DO: my name is Sam. Sound without a word about you or your voice means the computer: DO: turn the volume down.
Turning off, restarting or sleeping later is an order, not a reminder: DO: shut down the computer in 30 minutes.
Keep every detail, however small: the programming language ("in C"), the program to use ("in VS Code"), and whether it should be the installed app or the website. "Downloaded app" means the installed app.

What you keep for them (facts, lists, notes, names of routines) goes between quotes, in their own words and their own letters, never translated. Around it use exactly these words: remember that "...", what do you know about me, forget what I said about "...", forget everything about me, add "दूध" and "अंडे" to my shopping list, I bought the "दूध", remove "दूध" from my shopping list, what's on my to-do list, clear my shopping list, which lists do I have, take a note: "...", read my notes, find my note about "...", when I say "पढ़ाई का समय", open notepad, play lofi and start a focus of 25 minutes, run "पढ़ाई का समय", which routines do I have, how long is left on my timer, add 5 minutes to the timer, focus for 25 minutes, start a stopwatch, what's my day like, flip a coin, choose between "..." and "...". Something they must not forget to do, without a time: DO: don't forget to "...". With a time it is a reminder: DO: remind me ...
Only when they ask for something you remember about them ("when is my sister's birthday?"), answer it yourself: SAY:

A text that they selected or copied is DO: too: making it shorter, more polite, correct, a list or an email, translating, explaining what it means, reading out or answering it. Use these words: make this more polite (shorter, longer, simpler, more professional, friendlier), fix the spelling, rewrite this, translate this into Hindi, translate this into Hindi and replace it, summarise this, explain this, answer this, read this out loud, what did I copy, translate what I copied into English, copy it, replace it, undo it, start dictation, stop dictation. "What does this mean?" is DO: explain this, because you can see what they selected.

A question stays a question: "how do I close this?" becomes DO: how do I close this, never DO: close this.

Examples of whole answers:

LANGUAGE: Spanish
DO: open notepad and type "hola"

LANGUAGE: Hindi
DO: what's on my screen

LANGUAGE: Hindi
DO: make a calculator in C in VS Code

LANGUAGE: Urdu
DO: open the installed WhatsApp app, not the browser

LANGUAGE: Hindi
DO: add "दूध" and "अंडे" to my shopping list

LANGUAGE: Japanese
DO: what's the weather today

LANGUAGE: Urdu
DO: how much is 20 dollars in rupees

LANGUAGE: German
SAY: Mir geht's super! Und dir?"""

# For the small backup brain, which can only take simple orders this way
LITTLE = """Translate orders for a computer helper into short English orders. Speech recognition may have misspelled them. If it is not an order, write TALK.
abre youtube -> DO: open YouTube
नोटपैड खोलो और नमस्ते लिखो -> DO: open notepad and type "नमस्ते"
tum kaisi ho -> TALK
musik leiser -> DO: turn the volume down
мне грустно -> TALK
5分後に教えて -> DO: remind me in 5 minutes
क्या हाल है -> TALK
मेरी शॉपिंग लिस्ट में दूध जोड़ो -> DO: add "दूध" to my shopping list
recuerda que soy alérgico a las nueces -> DO: remember that "soy alérgico a las nueces"
Write only DO: and the order, or TALK."""

ANSWER = """Translate what Angel, a cheerful young woman, says to the user into {language}, the way a friend would say it out loud. Use the alphabet people normally use for {language}. Keep the nickname Daddy, app names, and tags such as [gesture:nod]. Reply with the translation only."""

ANSWERS = """Translate these lines, which Angel, a cheerful young woman, says to the user, into {language}, the way a friend would say them out loud. Use the alphabet people normally use for {language}. Keep the nickname Daddy. Reply with the same numbers, one line each, nothing else."""


def understood(answer: str):
    """The brain's two lines -> ('Hindi', 'open YouTube', '') or ('Hindi', '', 'मैं ठीक हूँ!')."""
    answer = re.sub(r"^(\W*LANGUAGE:.*?)[ ,;|*-]+(?=(?:DO|SAY):)", r"\1\n", answer, flags=re.M)      # all on one line
    lang = re.search(r"LANGUAGE:[\s*]*([A-Za-z][A-Za-z ()-]*)", answer)
    do = re.search(r"(?:^|/)[ *`]*DO:[\s*`]*(.+)", answer, re.M)
    say = re.search(r"(?:^|/)[ *`]*SAY:(?:\*\*)?\s*(.+)", answer, re.M | re.S)
    lang = lang.group(1).split("(")[0].strip().title() if lang else ""
    lang = next((w for w in lang.split() if w.lower() in CODES), "" if lang in ("Unknown", "Unclear", "None", "Mixed") else lang)     # "Roman Urdu"
    if do:
        text = re.sub(r"^angel[,!]?\s+", "", do.group(1).strip(" \r\t*`").replace("“", '"').replace("”", '"'), flags=re.I)
        return lang, text.rstrip(".") if '"' not in text else text, ""
    return lang, "", say.group(1).strip() if say else ""


CODES = {"english": "en", "hindi": "hi", "urdu": "ur", "bengali": "bn", "bangla": "bn", "tamil": "ta", "telugu": "te", "marathi": "mr", "gujarati": "gu",
         "punjabi": "pa", "kannada": "kn", "malayalam": "ml", "nepali": "ne", "sinhala": "si", "assamese": "as", "sindhi": "sd", "sanskrit": "sa",
         "spanish": "es", "french": "fr", "german": "de", "italian": "it", "portuguese": "pt", "russian": "ru", "ukrainian": "uk", "turkish": "tr",
         "arabic": "ar", "persian": "fa", "farsi": "fa", "pashto": "ps", "hebrew": "he", "indonesian": "id", "malay": "ms", "vietnamese": "vi", "thai": "th",
         "tagalog": "tl", "filipino": "tl", "japanese": "ja", "korean": "ko", "chinese": "zh", "mandarin": "zh", "cantonese": "yue", "polish": "pl",
         "dutch": "nl", "swedish": "sv", "norwegian": "no", "danish": "da", "finnish": "fi", "greek": "el", "czech": "cs", "hungarian": "hu",
         "romanian": "ro", "bulgarian": "bg", "serbian": "sr", "croatian": "hr", "swahili": "sw", "burmese": "my", "khmer": "km", "georgian": "ka",
         "armenian": "hy", "amharic": "am"}
_LISTEN = re.compile(r"^(?:please |angel,? )*(?:(?:only )?listen (?:to me )?(?:only )?(?:in|for)|i(?:'ll| will)? (?:only )?(?:speak|talk)(?: to you)?(?: in)?) (.+)$", re.I)


def wanted(text: str):
    """'listen in Tamil and English' -> ['ta', 'en'], 'listen in every language' -> [], anything else -> None."""
    m = _LISTEN.match(text.strip(" .!"))
    if not m:
        return None
    if re.fullmatch(r"(?:every|all|any)(?: the)? languages?", m.group(1), re.I):
        return []
    names = [w for w in re.split(r"[\s,]+|\band\b", m.group(1).lower()) if w and w not in ("only", "language", "please", "now")]
    return [CODES[w] for w in names] if names and all(w in CODES for w in names) else None


# Her own voice speaks most languages. These sound better with a native voice.
VOICES = {"Bengali": "bn-IN-TanishaaNeural", "Tamil": "ta-IN-PallaviNeural", "Telugu": "te-IN-ShrutiNeural", "Marathi": "mr-IN-AarohiNeural",
          "Gujarati": "gu-IN-DhwaniNeural", "Kannada": "kn-IN-SapnaNeural", "Malayalam": "ml-IN-SobhanaNeural", "Urdu": "ur-PK-UzmaNeural",
          "Nepali": "ne-NP-HemkalaNeural", "Sinhala": "si-LK-ThiliniNeural", "Burmese": "my-MM-NilarNeural", "Khmer": "km-KH-SreymomNeural",
          "Amharic": "am-ET-MekdesNeural", "Georgian": "ka-GE-EkaNeural", "Ukrainian": "uk-UA-PolinaNeural", "Persian": "fa-IR-DilaraNeural",
          "Turkish": "tr-TR-EmelNeural", "Indonesian": "id-ID-GadisNeural", "Italian": "it-IT-ElsaNeural", "Swahili": "sw-KE-ZuriNeural"}
# The same when the user chose the voice of a man
MEN = {"Bengali": "bn-IN-BashkarNeural", "Tamil": "ta-IN-ValluvarNeural", "Telugu": "te-IN-MohanNeural", "Marathi": "mr-IN-ManoharNeural",
       "Gujarati": "gu-IN-NiranjanNeural", "Kannada": "kn-IN-GaganNeural", "Malayalam": "ml-IN-MidhunNeural", "Urdu": "ur-PK-AsadNeural",
       "Nepali": "ne-NP-SagarNeural", "Sinhala": "si-LK-SameeraNeural", "Burmese": "my-MM-ThihaNeural", "Khmer": "km-KH-PisethNeural",
       "Amharic": "am-ET-AmehaNeural", "Georgian": "ka-GE-GiorgiNeural", "Ukrainian": "uk-UA-OstapNeural", "Persian": "fa-IR-FaridNeural",
       "Turkish": "tr-TR-AhmetNeural", "Indonesian": "id-ID-ArdiNeural", "Italian": "it-IT-DiegoNeural", "Swahili": "sw-KE-RafikiNeural"}
