"""Dictation: every sentence the user says is typed where the keyboard is, exactly as it was said. No AI, and nothing is kept."""
import queue
import re
import threading
import time
import unicodedata

import languages

QUIET = 120             # seconds of silence after which she stops by herself
WAITING = 2000          # so many letters are kept while nothing takes text
_MARKS = ".,!?;:…।۔؟،؛。！？、"
_ENDS = ".!?…।۔؟。！？"


def _words(text: str) -> frozenset:
    return frozenset(w for part in unicodedata.normalize("NFC", text).strip().splitlines() for w in part.strip().split("|") if w)


# ── Words that are orders when they are said alone ────────
# English, Hindi (both alphabets), Urdu, Spanish, French, German, Portuguese, Italian. Latin ones without accents: see _plain
_ORDERS = {
    "stop": _words("""stop dictation|stop the dictation|stop dictating|stop typing|stop writing|stop taking dictation|stop writing down what i say|end dictation|end the dictation|finish dictation|dictation off|turn off dictation|dictation stop|that's the end of the dictation|i'm done dictating|stop
                      लिखना बंद करो|लिखना बंद कर दो|लिखना बंद करें|लिखना बंद|डिक्टेशन बंद करो|डिक्टेशन बंद कर दो|डिक्टेशन बंद|डिक्टेशन रोको|टाइपिंग बंद करो|टाइप करना बंद करो|स्टॉप डिक्टेशन|स्टॉप टाइपिंग|likhna band karo|likhna band kar do|typing band karo|type karna band karo|dictation band karo
                      لکھنا بند کرو|لکھنا بند کر دو|لکھنا بند کریں|لکھنا بند|ڈکٹیشن بند کرو|ڈکٹیشن بند کر دو|ڈکٹیشن بند|ٹائپنگ بند کرو|ٹائپ کرنا بند کرو|سٹاپ ڈکٹیشن|اسٹاپ ڈکٹیشن|املا بند کرو
                      deja de escribir|para de escribir|para el dictado|parar dictado|parar el dictado|deten el dictado|detener dictado|detener el dictado|termina el dictado|terminar dictado|fin del dictado|deja de dictar
                      arrete la dictee|arreter la dictee|arrete de dicter|arrete d'ecrire|arrete de taper|fin de la dictee|stop la dictee|termine la dictee
                      diktat beenden|diktat stoppen|diktat stopp|diktat ende|ende des diktats|beende das diktat|stopp das diktat|stoppe das diktat|hor auf zu schreiben|hor auf zu tippen
                      parar ditado|parar o ditado|pare o ditado|para o ditado|pare de escrever|parar de escrever|para de escrever|fim do ditado|encerrar ditado|encerrar o ditado
                      ferma la dettatura|fine dettatura|fine della dettatura|smetti di scrivere"""),
    "line": _words("""new line|newline|next line|line break|start a new line|go to the next line|go to a new line
                      नई लाइन|नयी लाइन|नया लाइन|नई पंक्ति|नयी पंक्ति|अगली लाइन|अगली पंक्ति|न्यू लाइन|नेक्स्ट लाइन|nayi line|nai line|naya line|agli line
                      نئی لائن|نئی سطر|اگلی لائن|اگلی سطر|نیو لائن|نیا لائن
                      nueva linea|linea nueva|siguiente linea|salto de linea|nouvelle ligne|a la ligne|ligne suivante|retour a la ligne|neue zeile|nachste zeile|zeilenumbruch|nova linha|proxima linha|quebra de linha|nuova riga|a capo"""),
    "paragraph": _words("""new paragraph|next paragraph|start a new paragraph|new para
                      नया पैराग्राफ|नया पैरा|नया अनुच्छेद|अगला पैराग्राफ|न्यू पैराग्राफ|naya paragraph|naya para|agla paragraph
                      نیا پیراگراف|نیا پیرا|اگلا پیراگراف|نیو پیراگراف
                      nuevo parrafo|parrafo nuevo|punto y aparte|nouveau paragraphe|neuer absatz|nachster absatz|novo paragrafo|paragrafo novo|nuovo paragrafo"""),
    "scratch": _words("""scratch that|scratch it|scratch this|delete that|delete it|delete the last sentence|delete the last part|delete the last bit|delete what you just wrote|erase that|remove that|take that out|strike that
                      इसे मिटाओ|इसे मिटा दो|यह मिटा दो|ये मिटा दो|वो मिटा दो|मिटा दो|मिटाओ|इसे हटाओ|इसे हटा दो|यह हटा दो|वो हटा दो|हटा दो|ise mitao|ise mita do|mita do|ye mita do|ise hatao|ise hata do|hata do
                      اسے مٹاؤ|اسے مٹا دو|یہ مٹا دو|وہ مٹا دو|مٹا دو|مٹاؤ|اسے ہٹاؤ|اسے ہٹا دو|یہ ہٹا دو|ہٹا دو
                      borra eso|borra esto|borralo|borrar eso|elimina eso|quita eso|efface ca|efface cela|supprime ca|supprime cela|efface-le|losch das|losche das|losch das wieder|das loschen|streich das|streiche das|apaga isso|apague isso|apaga isto|remove isso|cancella questo|cancellalo"""),
    "undo": _words("""undo that|undo it|undo|undo this|bring it back|bring that back
                      वापस लो|अनडू|अनडू करो|अंडू करो|अनडू कर दो|undo karo|undo kar do|واپس لو|ان ڈو|ان ڈو کرو|انڈو کرو
                      deshaz eso|deshacer|deshazlo|annule ca|annuler|annule|ruckgangig|ruckgangig machen|mach das ruckgangig|desfaz isso|desfazer|desfaca|annulla"""),
    "enter": _words("""press enter|hit enter|press return|hit return|press the enter key|send it|send that|send this|send the message|send this message|press send
                      भेज दो|इसे भेजो|इसे भेज दो|मैसेज भेजो|मैसेज भेज दो|एंटर दबाओ|एंटर दबा दो|एंटर करो|एंटर|bhej do|ise bhejo|ise bhej do|enter dabao|enter daba do|enter karo
                      بھیج دو|اسے بھیجو|اسے بھیج دو|میسج بھیجو|میسج بھیج دو|اینٹر دباؤ|اینٹر دبا دو|انٹر دباؤ|اینٹر کرو
                      envialo|enviar|envia el mensaje|mandalo|pulsa intro|pulsa enter|presiona enter|envoie-le|envoie ca|envoie le message|envoyer|appuie sur entree|abschicken|schick es ab|schicke es ab|nachricht senden|druck enter|drucke enter|enter drucken
                      envia isso|envie isso|envia a mensagem|aperta enter|pressiona enter|premi invio|invialo"""),
}
_LINES = {"line": "\n", "paragraph": "\n\n"}
# These also count between other sentences. "Send it." in the middle of a letter is only a sentence.
_CLEAR = _words("scratch that|scratch it|strike that|press enter|hit enter|एंटर दबाओ|اینٹر دباؤ|enter dabao|pulsa enter|appuie sur entree|druck enter|aperta enter")
# Marks. Those in the second column are ordinary words too: they only count when they stand alone
_SIGNS = {
    "?": ("question mark|प्रश्न चिह्न|प्रश्नचिह्न|प्रश्न चिन्ह|प्रश्नवाचक चिह्न|क्वेश्चन मार्क|सवालिया निशान|سوالیہ نشان|کوئسچن مارک|signo de interrogacion|cierra interrogacion|cerrar interrogacion|point d'interrogation|fragezeichen|ponto de interrogacao|punto interrogativo", "interrogacion|interrogacao"),
    "!": ("exclamation mark|exclamation point|विस्मयादिबोधक चिह्न|एक्सक्लेमेशन मार्क|एक्सक्लमेशन मार्क|فجائیہ نشان|ایکسکلیمیشن مارک|signo de exclamacion|signo de admiracion|point d'exclamation|ausrufezeichen|ponto de exclamacao|punto esclamativo", ""),
    ",": ("comma|कॉमा|कोमा|कामा|अल्पविराम|अल्प विराम|کوما|سکتہ|virgule|komma|virgula|virgola", "coma"),
    ".": ("full stop|फुल स्टॉप|पूर्ण विराम|पूर्णविराम|فل اسٹاپ|فل سٹاپ|ختمہ|punto final|point final|ponto final", "period|punto|point|punkt|ponto|punto y seguido"),
    ";": ("semicolon|semi colon|semikolon|strichpunkt|punto y coma|point-virgule|point virgule|ponto e virgula|सेमीकोलन|سیمی کولن|punto e virgola", ""),
    ":": ("doppelpunkt|dos puntos|deux points|deux-points|dois pontos|कोलन|کولن|due punti", "colon"),
}
_QUOTES = {'"o': _words("open quote|open quotes|open quotation marks|open quotation mark|begin quote|start quote|उद्धरण शुरू|कोट शुरू|ओपन कोट|اوپن کوٹ|abre comillas|abrir comillas|ouvre les guillemets|ouvrir les guillemets|anfuhrungszeichen auf|abre aspas|abrir aspas"),
           '"c': _words("close quote|close quotes|close quotation marks|close quotation mark|end quote|unquote|उद्धरण बंद|कोट बंद|क्लोज कोट|کلوز کوٹ|cierra comillas|cerrar comillas|ferme les guillemets|fermer les guillemets|anfuhrungszeichen zu|fecha aspas|fechar aspas")}
# "Don't forget the comma" and "a new line of shoes" are only words
_ONLY_WORDS = _words("""a|an|the|this|that|these|those|my|your|his|her|its|our|their|no|every|each|any|another|one|two|which|what|with|without|of|and|or|is|was|called|use|used|add|put|need|needs|missing|word|sign|big|extra|first|last|next|same|for|to|in|on|by|whole|brand|forgot|forget
                        el|la|un|una|los|las|de|del|le|les|une|du|des|der|die|das|ein|eine|einen|kein|dem|den|o|os|as|um|uma|do|da|il|lo|एक|यह|वह|का|की|के|को|और|में|ek|ye|yeh|woh|ka|ki|ke|ko|ایک|یہ|وہ|کا|کی|کے|کو|اور|میں""")
# Small words at the start of a sentence in other languages (for English see languages._COMMON)
_SMALL = _words("""el|la|los|las|un|una|y|pero|que|en|con|para|por|si|se|me|mi|tu|su|es|como|cuando|porque|le|les|des|et|ou|mais|qui|du|dans|avec|pour|pas|je|il|elle|nous|vous|ils|sur|ce|cette|parce|quand|der|die|das|und|oder|aber|dass|weil|mit|von|zu|ist|nicht|ein|eine|ich|er|wir|wenn|auf|im|am|e|mas|com|uma|os|as|do|da|em|eu|ele|ela|quando|che|di|per|non|sono|ma|de|to|or|from|that|which|because|with|without|until|while|although|however|therefore|they|she|we""")


def _plain(text: str) -> str:
    """How an order is compared: small letters, no marks, no accents on Latin letters"""
    text = "".join(languages.flat(c) if ord(c) < 0x250 else c for c in unicodedata.normalize("NFC", text).lower().replace("’", "'"))
    return " ".join(re.sub(rf"[{re.escape(_MARKS)}¡¿\"“”«»„]+", " ", text).split())


_ALL = {words: kind for kind, some in _ORDERS.items() for words in some}
_SURE = {words: sign for sign, (sure, _) in _SIGNS.items() for words in _words(sure)} | {words: sign for sign, some in _QUOTES.items() for words in some}
_ALONE = _SURE | {words: sign for sign, (_, maybe) in _SIGNS.items() for words in _words(maybe)}
_LONG = max(len(w.split()) for w in (*_ALL, *_ALONE))
_BY_NAME = re.compile(r"^\W*(?:(?:hey|ok|okay)[ ,]+)?(?:angel|एंजल|एंजेल|एन्जल|اینجل|انجل)[ ,.!]+", re.I)
_PLEASE = re.compile(r" (?:please|now|bitte|por favor|s'il te plait|s'il vous plait|प्लीज|پلیز)$")


def order(text: str) -> str:
    """'stop', 'line', 'scratch' ... when the whole sentence is only that"""
    plain = _plain(_BY_NAME.sub("", text))
    return _ALL.get(plain) or _ALL.get(_PLEASE.sub("", plain), "")


def _split(text: str) -> list:
    """Sentences and parts of sentences, each with the marks behind it"""
    m = re.escape(_MARKS)
    return re.findall(rf"[^{m}\n]+(?:(?<=\d)[.,:](?=\d)[^{m}\n]*)*[{m}]*[\"”»]?\s*|[{m}]+\s*", text)


def _tail(words: list) -> tuple:
    """(the order at the end of these words, how many words it has), or ('', 0)"""
    for n in range(min(_LONG, len(words) - 1), 0, -1):
        plain, before = _plain(" ".join(words[-n:])), _plain(words[-n - 1])
        found = _SURE.get(plain) or (_ALL[plain] if _ALL.get(plain) in _LINES else "")
        if found and before not in _ONLY_WORDS:
            return found, n
    return "", 0


def understand(text: str) -> list:
    """What was said -> [("type", words), ("sign", "?"), ("line", ""), ("scratch", "") ...] in the order of saying."""
    rest = _BY_NAME.sub("", text)
    if order(text) or rest != text and languages.is_one(rest, languages.STOP):
        return [(order(text) or "stop", "")]
    out = []

    def say(words):
        if out and out[-1][0] == "type":
            out[-1] = "type", out[-1][1] + words
        elif words.strip():
            out.append(("type", words))
    for piece in _split(text):
        plain = _plain(piece)
        kind = _ALL.get(plain, "")
        if plain in _CLEAR or kind in ("stop", "line", "paragraph") and plain != "stop":
            if kind == "scratch" and out and out[-1][0] == "type":              # the sentence before it, in the same breath
                ends = re.escape(_ENDS)
                kept = "".join(re.findall(rf"[^{ends}]+[{ends}]*\s*", out[-1][1])[:-1])
                out[-1:] = [("type", kept)] if kept.strip() else []
            else:
                out.append((kind, ""))
            continue
        if plain in _ALONE:
            out.append(("sign", _ALONE[plain]))
            continue
        words, behind = piece.split(), []           # "... how are you question mark"
        while len(words) > 1:
            found, n = _tail(words)
            if not n:
                break
            behind.insert(0, (found, "") if found in _LINES else ("sign", found))
            words = words[:-n]
        say(" ".join(words) if behind else piece)
        out += behind
    out = [one for kind, words in out for one in (_inside(words) if kind == "type" else [(kind, words)])]
    for i, (kind, sign) in enumerate(out[1:]):      # the full stop that the ears put behind "How are you" was only a guess
        if kind == "sign" and sign[0] != '"' and out[i][0] == "type":
            out[i] = "type", out[i][1].rstrip(_MARKS + " ")
    return out


_INSIDE = re.compile(r"(?<![\w'])(?P<w>" + "|".join(sorted(map(re.escape, {*_QUOTES['"o'], *_QUOTES['"c'], "comma", "komma", "virgule", "कॉमा", "کوما"}), key=len, reverse=True)) + r")(?![\w'])[,.]?", re.I)
_NOT_BEFORE = re.compile(r"\s*(?:is|was|are|goes|key|after|before|between|separated|splices?|here|there|in the|and an?|or an?|or the)\b", re.I)


def _inside(text: str) -> list:
    """Marks inside of a sentence: "apples comma pears comma and nuts", "he said open quote hello close quote and left" """
    out, at = [], 0
    for m in _INSIDE.finditer(text):
        before, word = text[at:m.start()], _plain(m["w"])
        last = _plain(before.split()[-1]) if before.split() else ""
        if _SURE[word] == "," and (last in _ONLY_WORDS or not last or _NOT_BEFORE.match(text, m.end()) or not text[m.end():].strip()):
            continue
        if before.strip():
            out.append(("type", before))
        out.append(("sign", _SURE[word]))
        at = m.end()
    if text[at:].strip():
        out.append(("type", text[at:]))
    return out


# ── How a piece fits behind what is there ─────────────────
_WIDE = re.compile("[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]")      # written without spaces


def fit(piece: str, before, after="") -> str:
    """The piece with the space and the capital letter it needs. before: what stands left of the cursor, None when nobody knows."""
    piece = " ".join(piece.split())
    if not piece or before is None:
        return piece
    left, first = before[-1:], piece.split()[0]
    start = left == "\n" or before.rstrip(" \t\"'”’»)“„«")[-1:] in ("", "\n", *_ENDS)
    if first[0].isalpha() and ord(first[0]) < 0x250:
        if start and first.islower() and not re.search(r"[.@/_\d]", first.rstrip(_MARKS)):
            piece = piece[0].upper() + piece[1:]
        elif not start and first[0].isupper() and first[1:] == first[1:].lower() and _is_small(first):
            piece = piece[0].lower() + piece[1:]
    if left and not left.isspace() and piece[0] not in _MARKS + ")]}”»" and not (_WIDE.match(left) and _WIDE.match(piece[0])):
        if left not in "([{“«„¿¡/\u200b\"'" or left in "\"'" and _closed(before):
            piece = " " + piece
    if after and after[0].isalnum() and not _WIDE.match(after[0]):
        piece += " "
    return piece


def _closed(before: str) -> bool:
    """Is the last straight quote the end of a quotation?"""
    return before.count(before[-1]) % 2 == 0 or before[-1] == "'" and before[-2:-1].isalnum()


def _is_small(word: str) -> bool:
    """A capital that only came from the start of a sentence: 'And', but not 'Sam' or 'I'."""
    low = languages.flat(word.lower().replace("’", "'")).rstrip(_MARKS)
    return low in _SMALL or low in languages._COMMON and low not in ("i", "i'm", "i'll", "i've", "i'd", "angel", "daddy", "youtube", "notepad", "chrome", "google", "spotify", "discord")


def mark(sign: str, text: str) -> str:
    """The mark as this language writes it"""
    script = languages.alphabet(text[-60:]) if text else "LATIN"
    if script == "ARABIC":
        return {"?": "؟", ",": "،", ".": "۔", ";": "؛"}.get(sign, sign)
    return "।" if script == "DEVANAGARI" and sign == "." else sign


# ── Writing it down ───────────────────────────────────────
_MANAGERS = re.compile(r"1password|bitwarden|keepass|lastpass|dashlane|authenticator|nordpass|enpass|proton ?pass|roboform|keychain access|^passwords$|\bseahorse\b", re.I)
_CHATS = {"discord", "slack", "whatsapp", "whatsapp.root", "teams", "ms-teams", "telegram", "telegram-desktop", "signal", "skype", "messenger", "messages", "element", "viber", "wechat", "line", "zoom", "zoom.us", "claude", "cursor", "chatgpt"}


def password_manager(w) -> bool:
    """Is this window one of the programs that keep passwords?"""
    from hands import _BROWSERS
    return bool(w and (_MANAGERS.search(w.program) or _MANAGERS.search(w.app) or w.program not in _BROWSERS and _MANAGERS.search(w.title)))


class Dictation:
    """angel is the AngelEngine. What looks at the screen or presses keys is in the functions under "the computer"."""

    WHY = {"nothing": "Click into the text where I should write, Daddy. I keep your words until then.",
           "password": "That's a password box, Daddy, so I don't write there.",
           "secret": "That's where your passwords are, Daddy, so I don't write there.",
           "terminal": "Okay, I don't write there, Daddy. Click into another window."}
    SHORT = {"nothing": "Click where I should write", "password": "Not in a password box", "secret": "Not where your passwords are", "terminal": "Click into another window"}

    def __init__(self, angel):
        self.angel, self.on, self.busy, self.turn, self.lock = angel, False, False, 0, threading.Lock()
        self.sign = {"on": False, "kind": "dictation"}           # what the page shows about it
        self._clean()

    def _clean(self):
        self.jobs, self.pending, self.now = queue.Queue(), [], ""       # now: what came of the sentence she is busy with
        self.typed, self.undone = [], None  # [(window, words, when)] and what "scratch that" took away last
        self.told, self.allowed, self.refused = set(), set(), set()
        self.last = time.time()             # when something was said or typed

    # ── on and off ──
    def start(self, into="") -> str:
        """Begins, and gives what she says about it."""
        a = self.angel
        if self.on:
            return "I'm already writing down what you say, Daddy."
        problem = a._no_hands()
        if not problem and (not a._ears or not a._ears.ready.is_set()):
            problem = "My ears aren't ready, Daddy. Is a microphone plugged in?"
        problem = problem or into and self._open(into)
        if problem:
            return "[gesture:sad] " + problem
        self._clean()
        import herself
        herself.appear(a)                   # the sign has to be seen
        self.on, self.turn = True, self.turn + 1
        self._hear_all(True)
        self._forget_escape()
        self.show()
        threading.Thread(target=self._work, args=(self.turn,), daemon=True).start()
        return "[gesture:nod] I'm writing down what you say, Daddy!"

    def stop(self, line="[gesture:nod] Okay, Daddy, I stopped writing."):
        """line: what she says about it, "" for nothing"""
        with self.lock:
            if not self.on:
                return
            self.on = False
        self._hear_all(False)
        if line and "".join(self.pending).strip():
            line += " Your last words had no place to go."
        self.sign = {"on": False, "kind": "dictation"}
        self.angel._emit("sign", self.sign)
        self._clean()
        if line:
            threading.Thread(target=self.angel._reply_aside, args=(line,), daemon=True).start()

    def _hear_all(self, on: bool):
        """While she writes, every sentence counts: without her name, and also a "thank you" at the end of a letter."""
        ears = self.angel._ears
        if ears:
            ears.on = on or self.angel._wake_active
            ears.every_word = on

    def show(self, words="", state=""):
        """The sign that she writes everything down, and what she understood"""
        self.sign = {"on": True, "kind": "dictation", "title": "Writing down what you say", "hint": state or "Say “stop dictation”, or press Esc", "waits": bool(state), "words": words[-300:]}
        self.angel._emit("sign", self.sign)

    # ── what is said ──
    def hears(self, text: str, clear=True) -> bool:
        """A sentence from the microphone. True: it was for the dictation."""
        a = self.angel
        if not self.on:
            return False
        a._last_seen = self.last = time.time()
        if a._playing():
            self.show(state="I wait while you play")
            return True
        if understand(text) == [("stop", "")]:
            self.stop()
            return not (languages.is_one(_BY_NAME.sub("", text), languages.STOP) and (a._working or a._busy.locked()))      # it stops her work too
        if _BY_NAME.match(text) and self._is_order(_BY_NAME.sub("", text)):
            return False
        if not clear and not order(text):
            self.show(text, "I'm not sure about this, so I left it out")
            return True
        self.jobs.put(text)
        return True

    def _is_order(self, text: str) -> bool:
        """"Angel, what time is it?" in the middle of a dictation is for her. "Angel, I love you" may be the letter."""
        import angel as home
        text, pc = text.strip(), home.parse_pc_command(text.strip())
        return bool(self.angel._reminders.plan(text) or self.angel._reminders.order(text, act=False) or home.settings.meant(text) or home.skills.known_order(text) or home.controls.mine(text) or home.herself.meant(text) or pc and pc[0] != "reaction" or home.steps_in(text))

    # ── the thread that types ──
    def _work(self, turn: int):
        looked = 0.0
        while self.on and self.turn == turn:
            try:
                text = self.jobs.get(timeout=0.06)
            except queue.Empty:
                text = None
            try:
                while self._goes_on() and text is not None and self.angel._working:       # her hands are busy with something else
                    time.sleep(0.1)
                if not self.on or self.turn != turn:
                    return
                if text is not None:
                    self.last, self.busy = time.time(), True
                    self.carry_out(text)
                elif self.pending and time.time() - looked > 0.6 and not self.angel._working:
                    looked = time.time()
                    self._place_pending()
            except Exception as e:
                if type(e).__name__ in ("Stopped", "Moved"):
                    return self.stop()
                if type(e).__name__ != "Playing":
                    print(f"[Angel] Dictation: {type(e).__name__}: {str(e)[:120]}")
            finally:
                self.busy = False

    def _goes_on(self) -> bool:
        a = self.angel
        if not a._working and a._answer != "waiting" and self._escape():
            self.stop()
        elif getattr(a._ears, "hearing", False) or self.jobs.qsize() or a._working:
            self.last = time.time()
        elif time.time() - self.last > QUIET:
            self.stop("I stopped writing, Daddy. It was quiet for two minutes.")
        elif a._locked():
            self.stop("")
        elif a._hidden:                     # nobody would see the sign any more
            self.stop()
        return self.on

    def carry_out(self, text: str):
        self.now = ""
        for kind, words in understand(text):
            if not self.on:
                return
            if kind == "stop":
                return self.stop()
            if kind == "type":
                self._write(words)
            elif kind == "sign":
                self._sign(words)
            elif kind in _LINES:
                self._new_line(_LINES[kind])
            else:
                {"scratch": self._scratch, "undo": self._undo, "enter": self._enter}[kind]()

    # ── the place ──
    def _place(self) -> tuple:
        """(window, box) to write in, or (None, why not)"""
        w = self._window()
        if not w:
            return None, "nothing"
        if password_manager(w):
            return None, "secret"
        problem = self._cannot_use(w)
        if problem:
            return None, problem
        box = self._box()
        if box.password:
            return None, "password"
        if not w.terminal and (box.writable is False or not box.writable and box.role in ("button", "checkbox", "link", "menu item", "tab", "option", "slider", "dropdown")):
            return None, "nothing"
        if w.terminal and w.hwnd not in self.allowed:
            if w.hwnd in self.refused or not self._ask("write in this terminal"):
                self.refused.add(w.hwnd)            # asked once, not again with every sentence
                return None, "terminal"
            self.allowed.add(w.hwnd)
        return w, box

    def _no_place(self, why: str, words=""):
        """Says it once, and keeps the words. Not next to a password: they could be one, and would end up in another place."""
        if words and why not in ("password", "secret"):
            self.pending.append(words)
            while sum(map(len, self.pending)) > WAITING:
                self.pending.pop(0)
        self.show("".join(self.pending), self.SHORT.get(why, "I can't write there"))
        if why not in self.told:
            self.told.add(why)
            self.angel._reply_aside(self.WHY.get(why, why))

    def _place_pending(self):
        w, box = self._place()
        if not w:
            return box in ("password", "secret") and box not in self.told and self._no_place(box)
        waiting, self.pending = self.pending, []
        for words in waiting:
            if words.strip():
                self._write(words)
            else:
                self._new_line(words)
        self.told -= {"nothing", "password", "secret"}

    # ── typing ──
    def _before(self, w, box):
        """What stands left of the cursor. When the program doesn't tell: what she typed there last, as long as nobody touched it since."""
        if box.before is not None:
            return box.before
        if self.typed and self.typed[-1][0] == w.hwnd:
            mine = "".join(t for hwnd, t, _ in self.typed if hwnd == w.hwnd)[-200:]
            return mine if self._untouched() else None if mine.endswith("\n") else "."      # somewhere else in it: a space is right most of the time
        return None

    def _write(self, words: str, exact=False):
        w, box = self._place()
        if not w or self.pending:
            self._no_place(box, words) if not w else self.pending.append(words)
            return w and self._place_pending()                  # first what still waits
        piece = words if exact else fit(words, self._before(w, box), box.after or "")
        self.now += piece
        self.show(self.now.strip())
        rest = self._type(w, piece)
        done = piece[:len(piece) - len(rest)]
        if done:
            self.typed.append((w.hwnd, done, time.time()))
            del self.typed[:-200]
            self.undone = None
        self.last = time.time()
        if rest.strip():                                        # the user went to another window in the middle of it
            self.pending.append(rest)

    def _sign(self, sign: str):
        w, box = self._place()
        if not w:
            return self._no_place(box)
        before = self._before(w, box) or ""
        if sign[0] == '"':
            opens = sign == '"o'
            return self._write(' "' if opens and before and not before[-1].isspace() and before[-1] not in "([" else '"', exact=True)
        sign, last = mark(sign, before), before[-1:]
        if last and last in _MARKS and self.typed and self.typed[-1][1][-1:] == last and self._untouched():     # the mark from the end of the sentence was only a guess
            if last == sign or not self._back(w, last):
                return
            hwnd, words, when = self.typed[-1]
            self.typed[-1] = hwnd, words[:-1], when
        self._write(sign, exact=True)
        if len(self.typed) > 1 and self.typed[-2][0] == w.hwnd:     # "scratch that" takes back the sentence with its mark
            (_, a, _), (_, b, when) = self.typed[-2:]
            self.typed[-2:] = [(w.hwnd, a + b, when)]

    def _new_line(self, ends: str):
        w, box = self._place()
        if not w:
            return self._no_place(box, ends)
        if w.terminal:
            return self._say_once("line", "A new line would start the command, Daddy. Say press enter when you want that.")
        if box.lines is False:
            return self._say_once("one", "There is only one line in this box, Daddy.")
        from hands import _BROWSERS
        keys = "alt+enter" if w.program == "excel" else "shift+enter" if w.program in _CHATS | _BROWSERS else "enter"
        self.show("New line" if ends == "\n" else "New paragraph")
        for _ in ends:
            self._press(w, keys)
        self.typed.append((w.hwnd, ends, time.time()))
        self.undone = None

    def _enter(self):
        w, box = self._place()
        if not w:
            return self._no_place(box)
        if ("enter", w.hwnd) not in self.allowed:
            if not self._ask("press Enter there"):
                return
            self.allowed.add(("enter", w.hwnd))
        self.show("Enter")
        self._press(w, "enter")
        self.typed, self.undone = [], None                      # it may have been sent: nothing of it is taken back any more

    def _scratch(self):
        if self.pending:                                        # it isn't written yet
            self.pending.pop()
            return self.show("".join(self.pending))
        w, box = self._place()
        if not w:
            return self._no_place(box)
        if not self.typed or self.typed[-1][0] != w.hwnd:
            return self._say("There's nothing of mine to take back here, Daddy.")
        piece = self.typed[-1][1]
        if not _same_end(box.before, piece) if box.before is not None else not self._untouched():
            return self._say("The text has changed since then, Daddy, so I left it alone.")
        if not self._back(w, piece):
            return self._say("I couldn't take all of it back, Daddy. Please have a look.")
        self.typed.pop()
        self.undone = piece
        self.show(state="Taken back")

    def _undo(self):
        """Takes back the last thing: what she typed, or that she took something away"""
        if self.undone is None:
            return self._scratch()
        piece, self.undone = self.undone, None
        self._write(piece, exact=True) if piece.strip() else self._new_line(piece)

    def _back(self, w, piece: str) -> bool:
        """Delete these words, which stand right before the cursor, and nothing else."""
        if len(piece) > 1 and self._select(piece):
            self._press(w, "backspace")
            return True
        if piece.isascii():
            for _ in piece:
                self._press(w, "backspace")
            return True
        from textbox import _clusters
        left, now = _clusters(piece), self._box().before        # one press can take more or less than one sign there, so she looks after some of them
        aim = len(now) - len(piece) if now is not None and len(now) < 200 else None
        for _ in range(6):
            for _ in range(left):
                self._press(w, "backspace")
            now = self._box().before if aim is not None else None
            if now is None:
                return left == len(piece)
            left = len(now) - aim
            if left <= 0:
                return left == 0
        return False

    # ── words to the user ──
    def _say(self, line: str):
        self.angel._reply_aside(line)

    def _say_once(self, what: str, line: str):
        self.show(state=line.replace(", Daddy", ""))
        if what not in self.told:
            self.told.add(what)
            self._say(line)

    def _ask(self, action: str) -> bool:
        yes = self.angel._confirm(action)
        self.last = time.time()
        self.show()
        return yes

    # ── the computer ──
    def _open(self, name: str) -> str:
        from hands import Playing, Stopped
        hands = self.angel.hands()
        hands.begin()
        try:
            problem = hands.do({"do": "switch", "what": name})
            return problem or (f"I couldn't get to {name}, Daddy." if hands.lost else "")
        except Playing:
            return "You're in your game, Daddy. Ask me again when you're out of it."
        except Stopped:
            return "Okay, I stopped, Daddy."

    def _window(self):
        """The window the keyboard is in, when it isn't Angel's own and not the desktop"""
        import hands
        front = hands.in_front()
        return next((w for w in hands.windows(self.angel._own_pids) if w.hwnd == front), None)

    def _box(self):
        import textbox
        return textbox.here()

    def _cannot_use(self, w) -> str:
        return self.angel.hands()._cannot_use(w)

    def _select(self, words: str) -> bool:
        import textbox
        return textbox.select_before(words)

    def _untouched(self) -> bool:
        """Has nobody used the mouse or the keyboard since she typed last?"""
        return bool(self.typed) and self.angel._user_idle() > time.time() - self.typed[-1][2] - 0.4

    def _escape(self) -> bool:
        import hands
        return hands.escape_pressed()

    def _forget_escape(self):
        import hands
        hands.forget_escape()

    def _type(self, w, piece: str) -> str:
        """Gives back what couldn't be typed any more."""
        import hands
        import textbox
        textbox.keys_free()
        done = [0]

        def still():
            if not self.on or self._escape():
                raise hands.Stopped()
            if hands.in_front() != w.hwnd:
                raise hands.Moved()
            done[0] += 1
        try:
            hands.type_text(piece, still)
        except hands.Moved:
            return piece[done[0]:]
        time.sleep(0.05)
        return ""

    def _press(self, w, keys: str):
        import hands
        if hands.in_front() == w.hwnd:
            hands.press(hands.parse_keys(keys))
            time.sleep(0.03)


def _same_end(before: str, piece: str) -> bool:
    """Do these words stand right before the cursor? A program can make its own quotes, dots or capitals of them."""
    def even(text):
        return text.lower().translate(str.maketrans("“”„«»‘’\u00a0", "\"\"\"\"\"'' ")).replace("…", "...")[-180:]
    return before.endswith(piece[-180:]) or even(before).endswith(even(piece))
