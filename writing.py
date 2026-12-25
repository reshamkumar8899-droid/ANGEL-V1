"""Angel writes for the user: she types what they say, and improves, explains, translates or reads out the text they selected."""
import itertools
import re
import threading
import time
from dataclasses import dataclass, field

import languages
import reader
import settings

LONGEST = 12000         # letters she changes in one go
FRESH = 600             # seconds in which "a bit shorter still" means the text from before
_HEAD = r"(?:(?:hey|ok|okay|so|now|and|then|also|oh|yes|no|just|please|kindly|angel|quickly|(?:can|could|will|would) you(?: please)?|(?:can|could) i|i(?:'d like| want| need| would like) you to|help me(?: to)?|go ahead and)[ ,.!]+)*"
_TAIL = r"(?:[ ,.!?]+(?:please|now|for me|angel|daddy|thanks|thank you|quickly|if you can|real quick))*[ .!?]*"

# ── What is meant ─────────────────────────────────────────
_KIND_OF_TEXT = (r"(?:texts?|sentences?|paragraphs?|words?|lines?|phrases?|messages?|e-?mails?|mails?|letters?|notes?|parts?|passages?|sections?|repl(?:y|ies)|answers?|comments?|posts?|bits?|essays?|stor(?:y|ies)|selections?|questions?|quotes?|"
                 r"terms?|errors?|error messages?|titles?|headlines?|captions?|poems?|drafts?|paragraph|review|summary|chapter|code|formula|name|abbreviation|expression|word or phrase)")
_COPIED = (r"(?:(?:the |that |my |this )?(?:text|thing|stuff|words?|sentence|message|part|bit|one)? ?(?:that |which )?(?:i|i've|i have|i just|i've just|i have just) (?:just )?copied(?: just now)?|what(?:ever)? (?:i|i've|i have|i just|i've just|i have just) (?:just )?copied|the copied (?:text|part|words?|message|sentence)"
           r"|(?:the |my )?clip ?board(?: text| contents?)?|(?:the |my )?(?:contents?|text|words?|stuff) (?:of|on|in|from) (?:the |my )?clip ?board|what(?:'s| is) (?:on|in) (?:the |my )?clip ?board)")
_SELECTED = r"(?:(?:the|my|this) (?:selected|highlighted|marked) (?:%s|area)|(?:the |my |this )selection|what (?:i|i've|i have) (?:selected|highlighted|marked)|(?:the|this|that) (?:%s) (?:that )?(?:i|i've|i have) (?:just )?(?:selected|highlighted|marked))" % (_KIND_OF_TEXT, _KIND_OF_TEXT)
_THIS = rf"(?:(?:this|these|that|those)(?: (?:whole |entire |long |short |last |first )?{_KIND_OF_TEXT})?|the (?:text|sentence|paragraph|wording|phrase|passage)|my (?:text|sentence|paragraph|message|e-?mail|mail|letter|essay|draft|wording|reply|comment|post|caption)|(?:all )?of this)"
_IT = r"(?:it(?: all)?|them)"
_WHAT = rf"(?P<clip>{_COPIED})|(?P<chosen>{_SELECTED})|(?P<this>{_THIS})|(?P<it>{_IT})"
_A_BIT = r"(?:(?:a (?:bit|little|tiny bit|lot|touch)|much|way|even|slightly|far|somewhat|some|sound|read|look|so it sounds|be) )*"
_HOW = {
    "polite": r"(?:more )?(?:polite|politer|respectful|courteous|considerate|diplomatic|tactful)|nicer|kinder|softer|less (?:rude|harsh|angry|aggressive|direct)|not so rude",
    "shorter": r"shorter|briefer|more (?:brief|concise|compact|to the point)|less (?:long|wordy)|more short|short|concise|brief|half as long|half the length",
    "longer": r"longer|more (?:detailed|elaborate|long)|(?:twice as|more) long|detailed",
    "simpler": r"simpler|easier(?: to (?:read|understand))?|more simple|clearer|more (?:clear|readable|understandable)|simple|less complicated|easy to (?:read|understand)|clear",
    "professional": r"(?:more )?(?:professional|formal|serious|businesslike|official|academic)|less (?:casual|informal)|formal",
    "friendlier": r"friendlier|warmer|(?:more )?(?:friendly|casual|informal|relaxed|warm|personal|cheerful)|less (?:formal|stiff|cold)",
    "style": r"(?:more )?(?:confident|persuasive|convincing|exciting|interesting|funny|playful|natural|positive|enthusiastic|poetic|human|creative|engaging|assertive|neutral|romantic|dramatic|humble|empathetic|apologetic|fluent)|funnier|stronger|better|less (?:boring|emotional|negative|robotic)|sound (?:better|natural)",
}
_ANY_HOW = "|".join(f"(?P<{name}>{words})" for name, words in _HOW.items())
_LANG = r"(?:(?:simple|plain|proper|good|correct|easy|modern) )?[\"“']?(?P<lang>" + "|".join(sorted(languages.CODES, key=len, reverse=True)) + r")[\"”']?(?: language)?"
_CASE = r"(?P<case>(?:(?:all )?(?:in )?(?:upper ?case|caps|capitals?|capital letters|big letters)|(?:all )?(?:in )?(?:lower ?case|small letters)|(?:in )?title ?case|(?:in )?sentence ?case))"
_PUT = r"(?:(?:,? (?:and )?(?:then )?(?P<put>replace (?:it|the (?:text|original|selection|old one))|put it (?:back|there|in(?: place)?)|write it (?:back|there)|in place|right there)))?"
_OUT = r"(?:out loud|aloud|loudly|to me|out|for me|back(?: to me)?)"
_SHAPE = r"(?P<shape>(?:a |an |some |one |two |three |four |five |short |single |proper |nice |numbered |bulleted |bullet |to-?do |polite |formal |friendly )*(?:lists?|bullet ?points?|bullets|points|list of (?:points|tasks|steps)|steps|e-?mail|mail|letter|paragraphs?|sentences?|poem|message|text message|tweet|post|invitation|summary|speech|question|questions|headline|title|caption|dialogue|haiku|story|rhyme))"

_VERB = r"(?:make|turn|write|get|put|change|rewrite|rephrase|reword|say|let)"


def _whole(pattern: str):
    """The same name can stand in it more than once: every group gets a number, and _found() takes it away again."""
    count = itertools.count()
    return re.compile(re.sub(r"\(\?P<(\w+)>", lambda m: f"(?P<{m[1]}__{next(count)}>", pattern), re.I)


def _found(m) -> dict:
    return {name.split("__")[0]: words for name, words in m.groupdict().items() if words}


_BARE = rf"(?P<this>this|these|that)(?: {_KIND_OF_TEXT})?"
_SPELLING = r"(?:spelling mistakes?|grammar mistakes?|spelling|grammar|punctuation|typos?|mistakes|errors|wording)"
_INTO = r"(?: (?:in|into|to|on) (?:the |my )?(?P<into>.{2,40}?))?"
PATTERNS = [(kind, _whole(pattern)) for kind, pattern in (
    # changes
    ("how", rf"(?:make|get|let|rewrite|rephrase|reword|change|turn|write|say) (?:{_WHAT})(?: (?:to (?:be|sound)|so (?:it|that it)(?:'s| is| sounds)|into something|in a|as))? {_A_BIT}(?:{_ANY_HOW})(?: (?:way|tone|manner|style|version|words|one))?{_PUT}"),
    ("how", rf"(?:(?P<shorter>shorten|tighten(?: up)?|trim|condense|cut down)|(?P<longer>lengthen|expand(?: on)?|elaborate on)|(?P<simpler>simplify)|(?P<professional>formali[sz]e)) (?:{_WHAT})(?: {_A_BIT.strip()})?{_PUT}"),
    ("case", rf"(?:make|put|write|turn|convert|change|set) (?:{_WHAT}) (?:to |into |in |all )*{_CASE}{_PUT}|capitali[sz]e (?:every word (?:in|of) )?(?:{_WHAT}){_PUT}"),
    ("fix", rf"(?:fix|correct|check|repair|clean up|improve|proofread) (?:up )?(?:all )?(?:the |my |its |any |every )?{_SPELLING}(?:,? (?:and|&) (?:the |my )?{_SPELLING})*(?: (?:in|of|on|for) (?:{_WHAT}))?{_PUT}"),
    ("fix", rf"(?:proof ?read|correct|spell ?check|fix|check) (?:{_WHAT})(?: for {_SPELLING}(?: (?:and|or) {_SPELLING})*)?{_PUT}|(?:fix|correct|check) (?P<this>this)(?:'s| text'?s) {_SPELLING}(?: and {_SPELLING})?{_PUT}"),
    ("improve", rf"(?:improve|polish|clean up|tidy up) (?:{_WHAT}){_PUT}"),
    ("rewrite", rf"(?:rewrite|rephrase|reword|paraphrase|re-write|word) (?:{_WHAT})(?: (?P<free>(?:differently|again|in other words|another way|in a different way|as|like|for|so|with|without|to|in|using|from)\b.*?))?{_PUT}|(?:say|write) (?P<this>this) (?:differently|in other words|another way|in a different way)"),
    ("shape", rf"(?:make|turn|change|convert|rewrite|write|put|format) (?:{_WHAT}) (?:into |as |to |in |like )?{_SHAPE}(?: (?P<free>(?:to|for|about|with) .+?))?{_PUT}|(?:make|write|create) {_SHAPE} (?:out of|from|of) (?:{_WHAT}){_PUT}"),
    ("translate", rf"(?:translate|put|say|write|convert|turn|change|give me) (?:and (?P<put>replace) )?(?:{_WHAT}) (?:back )?(?:in ?to|to|in) {_LANG}{_PUT}|what(?:'s| is) (?P<this>this)(?: {_KIND_OF_TEXT})? in {_LANG}"),
    ("translate", rf"translate (?:and (?P<put>replace) )?(?:{_WHAT}){_PUT}"),
    # about the text
    ("summary", rf"(?:summari[sz]e|sum up|(?:give me|write|write me|make|make me) (?:a |the )?(?:short |quick |brief )?summary of|tl;?dr) (?:{_WHAT})(?: (?P<free>(?:in|as|for|with) .+?))?{_PUT}|sum (?P<this>this) up|what are the (?:main|key|most important) (?:points|ideas|things) (?:of|in) (?:{_BARE}|(?P<this>the text))"),
    ("define", r"(?:what (?:does|do|is)|what's|define|look up|explain) (?:the meaning of )?(?:(?P<this>this|that|these)|the|(?P<chosen>the selected)) (?:word|term|phrase|expression|abbreviation|words)(?: (?:means?|meaning|stands? for|even mean))?"),
    ("explain", rf"(?:explain|help me (?:to )?understand|break down) (?:to me )?(?:{_WHAT})(?: to me)?(?: (?P<free>(?:like|as if|in|to|for|so|step) .+?))?|tell me what {_BARE} means?|what (?:does|do|is) {_BARE} (?:mean|meaning|about|trying to say)|what(?:'s| is) the meaning of {_BARE}|i don'?t (?:get|understand) {_BARE}"),
    ("reply", rf"(?:answer|reply to|respond to|(?:write|draft|make|give me|suggest|think of) (?:me )?(?:a |an |some )?(?P<tone>(?:(?:polite|friendly|short|quick|nice|formal|professional|kind|funny|good) )*)(?:reply|answer|response|replies|answers) (?:to|for)) (?:{_WHAT})(?:,? (?P<free>(?:and |by |but )?(?:say|saying|tell|telling|that|with|in|politely|nicely|as|decline|accept|refuse|thank|ask|asking)\b.*?))?"),
    ("read", rf"(?:read|speak) (?:{_WHAT})(?: {_OUT})*|read (?:me|out|aloud|out loud) (?:{_WHAT})(?: {_OUT})*|say {_BARE} (?:out loud|aloud)"),
    ("count", rf"(?:how many|count(?: up)?(?: all)?(?: the)?) (?P<unit>words?|letters?|characters?|sentences?|lines?)(?: (?:is|are|does|do|has|have|in|of|there|it)\b)*(?: (?:{_WHAT}))?(?: (?:have|has|contain|got))?|how long is (?P<this>(?:this|my) {_KIND_OF_TEXT})|(?:what(?:'s| is) the )?word count(?: (?:of|for|in) (?:{_WHAT}))?"),
    # the clipboard
    ("copied", r"what (?:did i|have i|did i just|have i just)(?: just)? (?:copy|copied)(?: last| just now)?|what(?:'s| is| do i have) (?:on|in) (?:the |my )?clip ?board|show me (?:the |my )?clip ?board|(?:show me |tell me )?what i (?:just )?copied|is there (?:anything|something) (?:on|in) (?:the |my )?clip ?board"),
    ("empty", r"(?:clear|empty|delete|wipe|clean|erase)(?: out)? (?:the |my )?clip ?board|(?:clear|delete|forget|remove) what i (?:just )?copied|(?:remove|delete|clear) (?:everything|it all|all|the text) (?:from|on|in) (?:the |my )?clip ?board"),
    # dictation
    ("dictate", rf"(?:start|begin|open|turn on|switch on|activate|enable|go into|take)(?: a| the| my| some)? (?:dictation|dictating|dictate)(?: mode)?{_INTO}|dictation(?: mode)?(?: on)?|(?:let me )?dictate{_INTO}|i (?:want|would like|'d like) to dictate(?: (?:something|a (?:letter|text|message|note)))?"
                rf"|(?:write|type)(?: down)? (?:everything |all |exactly )?(?:what|that) (?:i say|i'm saying|i am saying|i speak|i tell you|i'm telling you|i dictate){_INTO}|(?:write|type)(?: down)? (?:everything|all) i say{_INTO}|(?:write|type)(?: for me)? while i (?:talk|speak)"),
    ("undictate", r"(?:stop|end|finish|turn off|switch off|quit|cancel|exit|leave)(?: the| my)? (?:dictation|dictating|dictate)(?: mode)?|stop (?:typing|writing(?: down)?)(?: what i say| everything)?|dictation off"),
)]

# The most useful ones in other languages, so that they work at once and without any AI. The rest is turned into English by the brain.
_ELSEWHERE = {words: order for order, some in {
    "start dictation": """डिक्टेशन शुरू करो|डिक्टेशन शुरू कर दो|डिक्टेशन चालू करो|मैं जो बोलूं वो लिखो|मैं जो बोलूँ वो लिखो|जो मैं बोलूं वो लिखो|जो मैं बोलूँ वो लिखो|जो मैं बोलूं लिखो|जो मैं बोलता हूं वो लिखो|जो मैं बोलता हूँ वो लिखो|जो मैं बोल रहा हूं वो लिखो|जो मैं कहूं वो लिखो|dictation shuru karo|dictation chalu karo|jo main bolu wo likho|jo main bolun woh likho|main jo bolu wo likho
                          |ڈکٹیشن شروع کرو|ڈکٹیشن شروع کر دو|جو میں بولوں وہ لکھو|میں جو بولوں وہ لکھو|جو میں کہوں وہ لکھو|املا شروع کرو
                          |empieza el dictado|empezar dictado|iniciar dictado|inicia el dictado|escribe lo que digo|escribe lo que diga|toma dictado
                          |commence la dictée|lance la dictée|démarre la dictée|écris ce que je dis|prends en dictée
                          |diktat starten|starte das diktat|starte diktat|diktat beginnen|schreib auf was ich sage|schreibe auf was ich sage|schreib was ich sage|schreib mit was ich sage
                          |começar ditado|comece o ditado|iniciar ditado|inicia o ditado|escreve o que eu digo|escreva o que eu digo|escreve o que eu disser|inizia la dettatura|scrivi quello che dico""",
    "read this out loud": """इसे पढ़ो|इसे पढ़कर सुनाओ|इसे पढ़ के सुनाओ|यह पढ़कर सुनाओ|इसे जोर से पढ़ो|ise padho|ise padhkar sunao|ise padh ke sunao|اسے پڑھو|اسے پڑھ کر سناؤ|یہ پڑھ کر سناؤ|lee esto en voz alta|léeme esto|léelo en voz alta|lis ceci à voix haute|lis ça à voix haute|lis-moi ça|lies das vor|lies mir das vor|lies das laut vor|lê isto em voz alta|lê isso em voz alta|leia isso em voz alta""",
    "translate this into English": """इसका अंग्रेजी में अनुवाद करो|इसे अंग्रेजी में बदलो|इसे इंग्लिश में ट्रांसलेट करो|इसे अंग्रेजी में ट्रांसलेट करो|ise english mein translate karo|اس کا انگریزی میں ترجمہ کرو|اسے انگریزی میں ترجمہ کرو|traduce esto al inglés|traduis ceci en anglais|traduis ça en anglais|übersetze das ins englische|übersetz das ins englische|traduz isto para inglês|traduza isso para inglês""",
    "translate this into Hindi": """इसका हिंदी में अनुवाद करो|इसका हिन्दी में अनुवाद करो|इसे हिंदी में बदलो|इसे हिंदी में ट्रांसलेट करो|ise hindi mein translate karo|اس کا ہندی میں ترجمہ کرو""",
    "translate this into Urdu": """इसका उर्दू में अनुवाद करो|इसे उर्दू में ट्रांसलेट करो|ise urdu mein translate karo|اس کا اردو میں ترجمہ کرو|اسے اردو میں ترجمہ کرو""",
}.items() for words in re.split(r"\s*\|\s*", some.strip())}

# Right after a text: "again", "a bit shorter still", "in Urdu"
_STILL = r"(?:[ ,]+(?:still|again|then|too|as well|this time|now))*"
FOLLOW = [(kind, _whole(pattern)) for kind, pattern in (
    ("again", r"(?:(?:try|do|write|say)(?: (?:it|that|this))? )?(?:once )?(?:again|once more|one more time)|another (?:one|version|try|way)|(?:give me |show me |try )?(?:a |another )different (?:one|version|way)|something else|differently|i don'?t like (?:it|that)"),
    ("how", rf"(?:(?:make|and|now|but|maybe) (?:it )?)*{_A_BIT}(?:{_ANY_HOW}){_STILL}"),
    ("translate", rf"(?:(?:and|now|then) )*(?:translate (?:it|that|this) |(?:put|say|write|show me|give me) (?:it|that|this) )?(?:in ?to|to|in|auf|en|em) {_LANG}{_STILL}{_PUT}|(?:and |now )?{_LANG} (?:too|as well|version|please)"),
    ("copy", r"copy (?:it|that|this|the (?:text|result|new (?:one|text)))(?: (?:to|on|onto) (?:the |my )?clip ?board)?|copy"),
    ("replace", r"(?:and |then |now |yes,? )*(?:replace (?:it|that|the (?:text|original|old (?:one|text)|selection))|put it (?:there|in(?: place)?|back|in there)|use (?:it|that|this(?: one)?)|insert (?:it|that)|paste (?:it|that)|take (?:it|that|this) one|take it|replace)"),
    ("read", rf"(?:and |now )?read (?:it|that|this)(?: {_OUT})*|read (?:out )?(?:the result|the new (?:one|text))(?: {_OUT})*"),
    ("undo", r"undo(?: (?:it|that|this|the change|your change|the last change))?|(?:no,? )?(?:change|put|take|turn) it back|(?:bring|get|give me) (?:back )?(?:the|my) (?:old|original|first) (?:text|one|version)(?: back)?|go back to the (?:old|original|first)(?: (?:text|one|version))?|revert(?: it| that)?|(?:no,? )?(?:the )?old (?:one|text) was better"),
    ("case", rf"(?:(?:make|put|write) it )?(?:in |all |to )*{_CASE}"),
    ("shape", rf"(?:(?:now|and) )?(?:as|make it|turn it into|into) {_SHAPE}"),
    ("fix", r"(?:and |now )?(?:fix|correct) (?:it|that|the (?:spelling|grammar|mistakes)(?: and (?:the )?(?:spelling|grammar))?)"),
    ("summary", r"(?:and |now )?(?:summari[sz]e it|sum it up)"),
    ("explain", r"(?:and |now )?(?:explain it(?: to me)?|what does it mean)"),
    ("reply", r"(?:and |now )?(?:answer it|reply to it)"),
    ("count", r"(?:and )?how many (?P<unit>words|letters|characters|sentences|lines)(?: is (?:it|that)| are (?:there|that)| does it have)?(?: now)?|how long is it(?: now)?"),
)]


@dataclass
class Order:
    kind: str                   # polite, shorter, fix, translate, read, copied, dictate ...
    detail: str = ""            # the language, the wish in the user's words, "upper", the program to dictate into
    target: str = "this"        # this, chosen ("the selected text"), clip, it
    put: bool = False           # "... and replace it"
    much: str = ""              # "a bit", "much"
    that: bool = False          # only "that": maybe her own words are meant


def clean(message: str) -> str:
    text = re.sub(r"\s+", " ", message.replace("’", "'")).strip()
    text = re.sub(rf"^{_HEAD}", "", text, flags=re.I)
    return re.sub(rf"{_TAIL}$", "", text, flags=re.I).strip()


def _order(kind: str, m) -> Order:
    got = _found(m)
    target = next((t for t in ("clip", "chosen", "it") if t in got), "this")
    out = Order(kind, got.get("free", "").strip(" ,"), target, "put" in got, that=got.get("this", "").lower() in ("that", "those"))
    if kind == "how":
        out.kind = next(name for name in _HOW if name in got)
        out.detail = got[out.kind].lower() if out.kind in ("style", "professional", "friendlier", "polite") else ""
        found = re.search(r"\b(a (?:tiny )?(?:bit|little|lot|touch)|much|way|slightly|far|somewhat|even)\b", m[0], re.I)
        out.much = found[1].lower() if found else ""
    elif kind == "case":
        said = got.get("case", "title").lower()
        out.detail = "title" if "title" in said else "sentence" if "sentence" in said else "lower" if re.search("lower|small", said) else "upper"
    elif kind == "improve":
        out.kind, out.detail = "style", "better"
    elif kind == "shape":
        shape = got.get("shape", "").lower()
        out.kind = "email" if "mail" in shape else "summary" if "summary" in shape else "list" if re.search(r"list|bullet|points|steps", shape) else "shape"
        out.detail = " ".join(filter(None, (shape, out.detail)))
    elif kind == "translate":
        out.detail = got.get("lang", "").title()
    elif kind == "count":
        out.detail = got.get("unit", "words").lower().rstrip("s")
    elif kind == "reply" and got.get("tone", "").strip():
        out.detail = f"{got['tone'].strip()}, {out.detail}".strip(", ")
    elif kind == "dictate":
        out.detail = got.get("into", "").strip()
    return out


_NOT_ABOUT_TEXT = re.compile(r"\b(?:bugs?|program|script|function|app|game|website|compile\w*|python|java(?:script)?|html|c\+\+)\b", re.I)


def parse(message: str):
    """What the user wants with a text, or None. Nothing is looked at yet."""
    known = _ELSEWHERE.get(languages.flat(message).lower().strip(" .!?।۔,")) or _ELSEWHERE.get(message.lower().strip(" .!?।۔,"))
    text = clean(known or message)
    if not text or len(text) > 220:
        return None
    for kind, pattern in PATTERNS:
        m = pattern.fullmatch(text)
        if m and not (kind in ("fix", "rewrite", "shape", "explain") and _NOT_ABOUT_TEXT.search(text)):
            return _order(kind, m)
    return None


def follow(message: str):
    """Words that only mean something right after a text: Order or None"""
    text = clean(message)
    if not text or len(text) > 80:
        return None
    for kind, pattern in FOLLOW:
        m = pattern.fullmatch(text)
        if m:
            found = _order(kind, m)
            found.target = "it"
            return found
    return None


def meant(message: str) -> bool:
    """Is this surely an order for this part? Then it isn't translated, and not taken for new words in a job on the screen."""
    found = parse(message)
    return bool(found) and not found.that and (found.target != "it" or found.kind == "case")
