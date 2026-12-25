"""Finding files by their name, kind and date: "find my resume", "open the photo from yesterday". It only reads names, never what is in a file, and changes nothing."""

import collections
import contextlib
import datetime
import difflib
import os
import re
import stat
import time
import unicodedata
from dataclasses import dataclass, field

import clock
import machine
import units

LIMIT = 1.5             # seconds for a search
PATIENCE = 4.0          # when nothing was found in that time, she looks a little longer
MOST = 6                # files shown to choose from

_IMAGE = ".jpg .jpeg .png .heic .heif .gif .webp .bmp .tif .tiff .svg .raw .cr2 .nef .dng"
_VIDEO = ".mp4 .mkv .mov .avi .webm .wmv .m4v .mpg .mpeg .3gp .flv"
_SOUND = ".mp3 .wav .flac .m4a .ogg .aac .wma .opus .aiff"
_TEXTS = ".pdf .doc .docx .docm .odt .rtf .txt .md .pages .tex .epub"
_TABLE = ".xls .xlsx .xlsm .xlsb .csv .ods .numbers"
_SHOW = ".ppt .pptx .pps .ppsx .key .odp"
_PACK = ".zip .rar .7z .tar .gz .tgz .bz2 .xz"
_CODE = ".py .js .ts .html .htm .css .c .cpp .h .cs .java .json .xml .php .rb .go .rs .sql .ipynb .kt .swift .yml .yaml .ini .log .srt .psd .ai .fig .blend .stl .ics .vcf .eml .msg .iso .torrent"
# Opening one of these starts a program: she asks first
RISKY = frozenset((".exe .msi .msix .msixbundle .appx .appxbundle .appinstaller .application .bat .cmd .com .scr .pif .ps1 .psm1 .vbs .vbe .js .jse .ws .wsf .wsh .hta .cpl .msc .reg .lnk .url .inf .scf .jar .chm .gadget "
                   ".py .pyw .pyz .sh .bash .zsh .command .tool .workflow .app .pkg .mpkg .dmg .scpt .applescript .action .desktop .deb .rpm .run .appimage .flatpakref .snap .bin .rb .pl .php .xll .xlam .docm .xlsm .pptm .xlsb .ppam "
                   ".website .webloc .library-ms .search-ms .settingcontent-ms .terminal .kts .ahk").split())
_PROGRAMS = frozenset(".exe .msi .msix .appx .dmg .pkg .deb .rpm .appimage .run".split())
_NEVER = frozenset(".tmp .crdownload .part .partial .download .ini .dll .sys .lnk .url .db .lock .bak .desktop .localized".split())

# word: (endings, what she calls one, what she calls many)
KINDS = [(re.compile(rf"\b(?:{names})\b"), frozenset(ends.split()), one, many) for names, ends, one, many in (
    (r"screen ?shots?|screen ?captures?|snips?", _IMAGE, "screenshot", "screenshots"),
    (r"pdfs?(?: (?:files?|documents?))?", ".pdf", "PDF", "PDFs"),
    (r"(?:ms |microsoft )?word (?:files?|documents?|docs?)|docx?(?: files?)?|docs", ".doc .docx .odt .pages .rtf", "document", "documents"),
    (r"text files?|txt files?", ".txt .md", "text file", "text files"),
    (r"(?:ms |microsoft )?excel (?:files?|sheets?|spreadsheets?)|spread ?sheets?|excels?|sheets?", _TABLE, "spreadsheet", "spreadsheets"),
    (r"(?:ms |microsoft )?power ?points?(?: (?:files?|presentations?|slides?))?|presentations?|ppts?|slides|slide shows?", _SHOW, "presentation", "presentations"),
    (r"photos?|pictures?|pics?|images?|selfies?|photographs?", _IMAGE, "picture", "pictures"),
    (r"videos?|movies?|clips?|recordings?|films?", _VIDEO, "video", "videos"),
    (r"songs?|mp3s?|music files?|audio(?: files?)?|tracks?|voice (?:notes?|memos?)", _SOUND, "sound file", "sound files"),
    (r"zips?(?: files?)?|archives?", _PACK, "zip file", "zip files"),
    (r"e-?books?", ".epub .pdf .mobi .azw3", "book", "books"),
    (r"installers?|setup files?|exe files?", " ".join(_PROGRAMS), "installer", "installers"),
    (r"documents?", f"{_TEXTS} {_TABLE} {_SHOW}", "document", "documents"),
    (r"folders?|directory|directories", "", "folder", "folders"),
    (r"downloads?|downloaded files?", "", "download", "downloads"),
    (r"files?", "", "file", "files"))]
_ENDINGS = "|".join(sorted({e[1:] for e in f"{_IMAGE} {_VIDEO} {_SOUND} {_TEXTS} {_TABLE} {_SHOW} {_PACK} {_CODE}".split()} | {e[1:] for e in RISKY} - {"com", "ai", "app", "run", "action", "tool", "website", "gadget", "library-ms", "command", "application"}, key=len, reverse=True))
_FILE = re.compile(rf"(?:^|\s)([\w(][\w .()&+'-]*\.(?:{_ENDINGS}))(?=\s|$)", re.I)
_SAME = ({"resume", "cv", "resumee", "curriculum", "lebenslauf"}, {"tax", "taxes", "steuer"}, {"invoice", "bill", "rechnung"}, {"id", "identity"}, {"maths", "math", "mathematics"})
_SKIP = frozenset("node_modules __pycache__ venv env .venv site-packages dist-packages appdata application support $recycle.bin system volume information bower_components vendor".split(" ")
                  ) - {"application", "support", "system", "volume", "information", "env", "vendor"}


@dataclass
class Want:
    """What the user looks for"""
    words: list = field(default_factory=list)
    ends: frozenset = frozenset()
    one: str = "file"
    many: str = "files"
    exact: str = ""                     # "budget.xlsx"
    since: object = None                # changed between these two moments
    until: object = None
    newest: bool = False
    folder: str = ""                    # only there: "downloads"
    open: bool = False                  # the user said open, not find
    sure: bool = True                   # it is about a file. False: "find my resume" may also mean something else
    public: bool = False                # videos, songs and pictures are also things of the internet

    @property
    def folders(self) -> bool:
        return self.one == "folder"

    def named(self) -> str:
        """'taxes', 'budget.xlsx'"""
        return self.exact or " ".join(self.words)


@dataclass
class Hit:
    path: str
    changed: float
    score: float

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def risky(self) -> bool:
        return risky(self.path)


def risky(path: str) -> bool:
    ending = os.path.splitext(path.rstrip(". "))[1].lower()
    return ending in RISKY and not (os.path.isdir(path) and ending != ".app")


# ── Understanding the sentence ────────────────────────────
_FIND = r"(?:find|look for|search for|locate|get|bring up|pull up|where(?:'s| is| are)|where (?:did|have) i (?:save|saved|put|store|stored|keep|kept|leave|left)|do i have)"
_OPEN = r"(?:open(?: up)?|show(?: me)?|view|let me see|launch)"
_LEAD = re.compile(rf"(?:({_FIND})(?: me)?|({_OPEN}))\s+", re.I)
_NOT_HERE = re.compile(r"\b(?:on|in|from|at|to) (?:the |my |a )?(?:google(?: drive)?|youtube|internet|web|website|online|page|screen|spotify|whatsapp|discord|telegram|instagram|gmail|e-?mails?|inbox|chat|cloud|browser|chrome|edge|phone|iphone|mobile|"
                       r"tv|vs ?code|notepad|paint|word|excel|photoshop|vlc|editor|minecraft|game|gallery|this|settings|store|amazon|netflix)\b|\bonline\b|\btab\b|\bwindow\b", re.I)
_PLACES = {"desktop": "desktop", "documents": "documents", "document": "documents", "downloads": "downloads", "download": "downloads", "pictures": "pictures", "photos": "pictures", "picture": "pictures", "videos": "videos", "movies": "videos", "music": "music"}
_IN_FOLDER = re.compile(rf"\b(?:in|from|on|inside) (?:my |the )?({'|'.join(_PLACES)})(?: folder)?\b(?! (?:about|called|named))", re.I)
_HERE = re.compile(r",? ?\b(?:on|in) (?:my|the|this) (?:computer|pc|laptop|mac|machine|hard drive|files|disk)\b", re.I)
_DID = r"(?:(?:that |which )?(?:i|we) (?:just )?(?:have )?(?:downloaded|saved|made|took|got|received|edited|created|wrote|changed|scanned|opened|used|worked on)|(?:downloaded|saved|made|taken|created|edited|changed|modified|scanned))"
_WHEN = re.compile(rf"\b(?:(?:{_DID} )?(?:from |of |on )?(?:(today|yesterday|this morning|last night)|(?:the )?(this|last|past) (week|month|year|weekend)|(?:last |on |this )?({'|'.join(clock._WEEK)})|"
                   rf"((?:\d{{1,2}}(?:st|nd|rd|th)?(?: of)? (?:{clock._MONTH})|(?:{clock._MONTH}) \d{{1,2}}(?:st|nd|rd|th)?)(?:,? \d{{4}})?)|(?:in )?((?:{clock._MONTH})(?= \d{{4}}|\b)(?: \d{{4}})?|(?:19|20)\d\d))|{_DID}$)", re.I)
_NEWEST = re.compile(r"\b(?:latest|newest|most recent(?:ly)?|recent(?:ly)?|last)\b", re.I)
_FILL = frozenset("the my a an that this those these of for about called named titled with in on its it name i we saved downloaded made took got has have is was which from and or to file files document documents please me some all just new "
                  "where what did put store".split())
# "Find my ..." things that are no files
_NO_FILE = re.compile(r"\b(?:phone|iphone|mobile|keys?|way|friends?|wallet|glasses|mouse|cursor|pointer|keyboard|love|soul|self|purpose|car|dog|cat|location|ip|address|airpods|headphones|earbuds|remote|watch|passion|voice|name|age|girlfriend|boyfriend|wife|"
                      r"husband|mom|mum|dad|brother|sister|family|house|home|school|teacher|order|package|parcel|bag|shoes|socks|charger|settings?|apps?|application|program|game|browser|email|e-mail|mail|messages?|inbox|camera|calendar|calculator|playlist|"
                      r"account|profile|notifications?|homepage|youtube|spotify|heart|mind|eyes|mouth|door|window|tab|page|website|channel|button|icon|menu|terminal|console|recycle bin|trash|list|^notes?(?:$| (?:about|on|from))|reminders?|routines?|bluetooth|wi-?fi|password|"
                      r"passwords|tabs|windows|team|server|world|hand|hands|arms|book|computer|pc|laptop|screen|music|library|lost)\b", re.I)


def _days(day, days=1) -> tuple:
    start = datetime.datetime.combine(day, datetime.time())
    return start.timestamp(), (start + datetime.timedelta(days=days)).timestamp()


def _period(m) -> tuple:
    """(from, until) in seconds for what _WHEN found, or ()"""
    word, which, unit, week_day, day, month = m.groups()
    today = clock.now().date()
    if word:
        return _days(today - datetime.timedelta(days=word.lower() in ("yesterday", "last night")))
    if unit:
        unit, now = unit.lower(), which.lower() == "this"
        if unit == "weekend":
            saturday = today - datetime.timedelta(days=(today.weekday() - 5) % 7)
            return _days(saturday, 2)
        if unit == "week":                      # "last week" said on a Tuesday means the days before, too
            monday = today - datetime.timedelta(days=today.weekday())
            return _days(monday, 7) if now else _days(monday - datetime.timedelta(days=7), 7 + today.weekday() + 1 if which.lower() == "past" else 7)
        if unit == "month":
            first = today.replace(day=1)
            return _days(first, 31) if now else _days((first - datetime.timedelta(days=1)).replace(day=1), (first - datetime.timedelta(days=1)).day)
        return _days(datetime.date(today.year - (not now), 1, 1), 366)
    if week_day:
        return _days(today - datetime.timedelta(days=(today.weekday() - clock._WEEK.index(week_day.lower()) - 1) % 7 + 1))
    if day:
        found = clock.day(day.lower())
        if not found:
            return ()
        return _days(found.replace(year=found.year - 1) if found > today and not re.search(r"\d{4}", day) else found)
    if month:
        year = re.search(r"\d{4}", month)
        number = next((i for i, name in enumerate(clock._MONTHS, 1) if month.lower().startswith(name[:3])), 0)
        y = int(year[0]) if year else today.year - (number > today.month)
        return _days(datetime.date(y, number or 1, 1), 31 if number else 366)
    return ()


def parse(message: str):
    """A Want for "find the pdf about taxes" and the like, or None. message: a clean sentence in its own letters (names keep their capitals)."""
    text = re.sub(r"\s+", " ", message.strip(" .!?,"))
    text, then = re.subn(r",? and (?:then )?open (?:it|that)(?: for me| up)?$", "", text, flags=re.I)
    text = re.sub(r"^search (?:in |through )?(?:my |the )?(?:computer|pc|laptop|mac|files|folders|documents|disk) for (?:the |a )?(?:file |document )?(?:called |named )?(.+)$", r"find the file called \1", text, flags=re.I)
    lead = _LEAD.match(text)
    if not lead:
        return None
    want, rest = Want(open=bool(lead[2] or then)), text[lead.end():]
    asks_have = lead[0].lower().startswith("do i have")
    if want.open and re.match(r"show", lead[0], re.I) and re.search(r"\bin (?:the|its|a) folder\b|\bfolder of\b", rest, re.I):
        return None
    rest, here = _HERE.subn("", rest)
    rest = re.sub(rf"^((?:my|the|all) )?((?:today|yesterday|last (?:week|month|year|night)|this (?:week|month|year)|{'|'.join(clock._WEEK)}))'s (.+)$", r"\1\3 from \2", rest, flags=re.I)
    if re.search(r"\byoutube\b|\bgoogle\b", rest, re.I) or _NOT_HERE.search(_IN_FOLDER.sub("", rest)) and not _FILE.search(rest) or re.search(
            r"\b(?:who|how|why|out|if|whether|when|what|installed)\b|\b(?:and|then) (?:then )?(?:send|e?-?mail|open|copy|move|delete|print|share|upload|read|play|put|attach|rename|summari[sz]e|tell|show|edit|close|write|make|remind|text)\b", rest, re.I):
        return None
    rest = re.sub(r"^(?:the |my |that |this )?(?:exact )?(?:file|document) (?=\S+\.\w{2,5}$)", "", rest, flags=re.I)
    rest = re.sub(r" ?\bdot (?=(?:pdf|docx?|xlsx?|pptx?|txt|jpe?g|png|mp[34]|zip|exe|py|csv|html?)\b)", ".", rest, flags=re.I)
    rest = re.sub(r"\b(?:with|that has|having) (.+?) in (?:the|its) (?:name|title)\b", r"called \1", rest, flags=re.I)
    folder = _IN_FOLDER.search(rest)
    if folder and rest[:folder.start()].strip():
        want.folder, rest = _PLACES[folder[1].lower()], rest[:folder.start()] + rest[folder.end():]
    exact = _FILE.search(rest)
    if exact:
        name = re.sub(r"^(?:(?:the|my|that|this|a|file|document|called|named)\s+)+", "", exact[1].strip(), flags=re.I)
        if rest[exact.end():].strip() or re.match(r"(?:https?|www\.)", name, re.I):
            return None
        want.exact, want.ends = name, frozenset([os.path.splitext(name)[1].lower()])
        return want
    first = re.match(r"(my|the|that|those|these|an?|some|any|all(?: of)?(?: my| the)?|this|your|our)\b ?", rest, re.I)
    how = (first[1].lower() if first else "").split(" ")[-1]
    if how in ("your", "this") or how in ("a", "an", "some", "any") and not (here or asks_have or want.folder or re.search(r"(?<!song )(?<!video )(?<!picture )(?<!movie )\b(?:called|named)\b", rest)):
        return None                             # "find a picture of a cat" is for the internet
    rest = rest[first.end():] if first else rest
    period = _WHEN.search(rest)
    if period:
        span = _period(period) if any(period.groups()) else ()
        if any(period.groups()) and not span:
            return None
        want.since, want.until = span or (None, None)
        rest = (rest[:period.start()] + " " + rest[period.end():]).strip()
        if not span:                            # "the installer I downloaded": the newest one
            want.newest, want.folder = True, want.folder or ("downloads" if "download" in period[0].lower() else "")
    got = re.search(r"\bdownloaded\b", rest, re.I)
    rest = re.sub(rf"\b{_DID}\b", " ", rest, flags=re.I)
    newest = _NEWEST.search(rest)
    if newest and got:
        want.folder = want.folder or "downloads"
    if newest and not re.search(r"\blast name\b", rest, re.I):
        want.newest, rest = True, (rest[:newest.start()] + " " + rest[newest.end():]).strip()
    kind = None
    for names, ends, one, many in KINDS:
        m = next((m for m in names.finditer(rest.lower()) if re.match(r"\s*$|\s+(?:about|called|named|titled|of|for|on|with|from|where|to)\b", rest[m.end():], re.I) or one == "file" and not rest[:m.start()].strip() and re.match(r"\s+[\w-]+(?:\s+[\w-]+)?$", rest[m.end():])), None)
        if m:
            kind, want.ends, want.one, want.many = m, ends, one, many
            rest = rest[:m.start()] + " " + rest[m.end():]
            break
    if kind and want.one == "download":
        want.folder = "downloads"
    if want.one == "screenshot":
        want.folder = ""
    want.public = want.one in ("picture", "video", "sound file", "book")
    want.words = [w for w in re.findall(r"[^\W_]+(?:['’][^\W_]+)?", rest) if w.lower() not in _FILL]
    if len(want.words) > 6 or sum(map(len, want.words)) > 60 or re.fullmatch(r"(?:(?:the|my|\d+|ten|five|three) )*(?:big|larg|small|heavi|long|old)(?:g?est|est|iest)", " ".join(want.words), re.I):
        return None                             # "the largest file": that is not its name
    if kind or here:
        if not want.words and not want.newest and want.since is None and not (want.folder and want.one not in ("file", "download")):
            return None                         # "open the file": which one?
        if re.search(r" in | using ", f" {rest.lower()} "):
            return None                         # "open the picture in paint"
        if how == "" and not here and not want.newest and want.since is None and not lead[1]:
            return None                         # "open file explorer", "show folders"
        return want
    if want.newest or want.since is not None or want.folder and not want.words or " and " in rest:
        return None                             # "open the last tab"
    if how == "my" and 1 <= len(want.words) <= 4 and not _NO_FILE.search(rest) or want.folder and want.words:
        want.sure = bool(want.folder)
        return want
    return None


# ── Searching ─────────────────────────────────────────────
def plain(name: str) -> str:
    """'Résumé_Final2024.PDF' -> 'resume final 2024 pdf'"""
    name = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", name)
    name = "".join(c for c in unicodedata.normalize("NFKD", name) if unicodedata.category(c) != "Mn" or ord(c) > 0x36F)
    return " ".join(re.findall(r"[^\W_]+", name.lower()))


def _stem(word: str) -> str:
    return word[:-3] + "y" if word.endswith("ies") and len(word) > 4 else word[:-2] if word.endswith("xes") else word[:-1] if word.endswith("s") and len(word) > 3 and not word.endswith("ss") else word


_GAPS = str.maketrans("", "", " _-.,()[]'&+")


def _far(words: list, name: str, strict=False) -> bool:
    """Most names have nothing in common with the wish: this sees it quickly."""
    if not name.isascii():
        return False
    flat, missed = name.lower().translate(_GAPS), 0
    for choices in words:
        for w in choices:
            if w[:max(3, len(w) - 1)] in flat:
                break
        else:
            missed += 1
    return missed > (len(words) > 2 and not strict)


def _score(words: list, name: str, strict=False) -> float:
    """How well a file name fits: 0 for not at all"""
    if _far(words, name, strict):
        return 0
    parts, total, missed = plain(os.path.splitext(name)[0]).split(), 0.0, 0
    joined = "".join(parts)
    for choices in words:
        best = 0
        for w in choices:
            best = max(best, 3 if w in parts or any(_stem(p) == w for p in parts) else 2 if len(w) > 2 and any(p.startswith(w) for p in parts) else 1 if len(w) > 3 and w in joined else 0)
        missed += not best
        total += best
    if missed > (len(words) > 2 and not strict) or not total:
        return 0
    used = sum(len(max(c, key=len)) for c in words)
    return total / len(words) - missed + (3 if not missed and joined in {"".join(c[0] for c in words), "".join(c[-1] for c in words)} else min(1.0, used / max(1, len(joined))))


def _choices(want: Want) -> list:
    found = []
    for w in want.words:
        w = plain(w).replace(" ", "")
        some = [_stem(w), w]
        some += [x for group in _SAME if some[0] in group or w in group for x in group]
        found.append(list(dict.fromkeys(some)))
    return [c for c in found if c[0]]


def _hidden(entry) -> bool:
    if entry.name.startswith((".", "~$", "$")):
        return True
    if os.name != "nt":
        return False
    with contextlib.suppress(OSError):
        return bool(entry.stat(follow_symlinks=False).st_file_attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))
    return True


def _roots(folder="") -> list:
    known = machine.folders()
    some = [known[folder]] if folder in known else [known[n] for n in ("desktop", "downloads", "documents", "pictures", "videos", "music") if n in known] + machine.clouds()
    return list(dict.fromkeys(some))


def walk(roots: list, limit: float):
    """Everything in these folders, the ones near the top first: (entry, is it a folder?). A None now and then when the time is over. Folders that may not be read are listed in walk.closed."""
    until, waiting, seen, n = time.monotonic() + limit, collections.deque(roots), set(), 0
    walk.closed = []
    while waiting:
        folder = waiting.popleft()
        key = os.path.normcase(os.path.realpath(folder)) if folder in roots else os.path.normcase(folder)
        if key in seen:
            continue
        seen.add(key)
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    n += 1
                    if not n % 200 and time.monotonic() > until:
                        yield None              # go on only when nobody minds
                        until = time.monotonic() + 0.2
                    try:
                        inside = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    low = entry.name.lower()
                    if inside:
                        if low in _SKIP or low.startswith((".", "$")) or getattr(entry, "is_junction", lambda: False)() or _hidden(entry):
                            continue
                        if low.endswith((".app", ".photoslibrary", ".musiclibrary", ".tvlibrary", ".bundle", ".framework")):
                            yield entry, False
                            continue
                        waiting.append(entry.path)
                    yield entry, inside
        except PermissionError:
            walk.closed.append(folder)
        except OSError:
            continue


walk.closed = []


def search(want: Want, limit=LIMIT) -> tuple:
    """([Hit, ...] the best first, was the time too short for everything?)"""
    words, hits, inside, cut, names = _choices(want), [], [], False, {}
    began, exact = time.monotonic(), plain(want.exact)
    shots = want.one == "screenshot"
    for found in walk(_roots(want.folder), limit):
        if found is None:
            if hits or inside or time.monotonic() - began > max(limit, PATIENCE):
                cut = True
                break
            continue
        entry, is_folder = found
        if len(names) >= 20_000 and words and _far(words, entry.name):
            continue
        ending = os.path.splitext(entry.name)[1].lower()
        if is_folder and want.one == "file" and words and _score(words, entry.name, True):       # "find my homework" can be a folder
            with contextlib.suppress(OSError):
                inside.append(Hit(entry.path, entry.stat().st_mtime, _score(words, entry.name, True)))
        if is_folder != want.folders and not (is_folder and want.one == "download" and want.newest):
            continue
        if not is_folder and (want.ends and ending not in want.ends or ending in _NEVER and ending not in want.ends or ending in _PROGRAMS and not want.ends and want.one != "download" or _hidden(entry)):
            continue
        if want.exact:
            score = 5 if plain(entry.name) == exact else _score([[w] for w in exact.split()[:-1]], entry.name) if len(exact.split()) > 1 else 0
        elif words:
            score = _score(words, entry.name, not want.sure)
            if not score and len(names) < 20_000:
                names[entry.path] = entry
        else:
            score = 1
        if shots and score and not re.search(r"screen ?shot|screen ?capture|bildschirmfoto|capture d|captura|angel screenshot|snip", plain(entry.name)) and "screenshot" not in os.path.dirname(entry.path).lower():
            continue
        if not score:
            continue
        with contextlib.suppress(OSError):
            about = entry.stat()
            changed = max(about.st_mtime, getattr(about, "st_birthtime", 0)) if want.folder == "downloads" else about.st_mtime       # a download keeps the date of its maker
            if want.since is None or want.since <= changed < want.until:
                hits.append(Hit(entry.path, changed, score))
    hits = hits or [h for h in inside if want.since is None]
    if not hits and words and not want.exact and names and want.since is None:              # heard or typed a little wrong: "find my resumay"
        hits = _alike(words, names)
    hits.sort(key=lambda h: (-round(h.score * 2) if not want.newest else 0, -h.changed))
    return hits, cut


def _alike(words: list, names: dict) -> list:
    known = collections.defaultdict(list)
    for path, entry in names.items():
        for part in plain(os.path.splitext(entry.name)[0]).split():
            if len(part) > 3:
                known[part].append(path)
    fits = None
    for choices in words:
        near = difflib.get_close_matches(choices[-1], list(known), 4, 0.75) if len(choices[-1]) > 3 else []
        paths = {p for part in near for p in known[part]}
        fits = paths if fits is None else fits & paths
    found = []
    for path in list(fits or ())[:50]:
        with contextlib.suppress(OSError):
            found.append(Hit(path, names[path].stat().st_mtime, 0.5))
    return found


def clear_choice(want: Want, hits: list) -> bool:
    """Is the first one what was meant, without asking?"""
    return bool(hits) and (len(hits) == 1 or want.newest or hits[0].score >= hits[1].score + 0.9 and (want.exact != "" or hits[0].changed >= max(h.changed for h in hits)))


def size(path: str, limit=4.0) -> tuple:
    """(bytes, files, was the time too short?) of a folder"""
    total = count = 0
    until, waiting = time.monotonic() + limit, [path]
    while waiting:
        try:
            with os.scandir(waiting.pop()) as entries:
                for entry in entries:
                    with contextlib.suppress(OSError):
                        if entry.is_dir(follow_symlinks=False):
                            waiting.append(entry.path)
                        else:
                            total, count = total + entry.stat(follow_symlinks=False).st_size, count + 1
                    if not count % 500 and time.monotonic() > until:
                        return total, count, True
        except OSError:
            continue
    return total, count, False


# ── In words ──────────────────────────────────────────────
def amount(size_: float) -> str:
    """'4.2 GB', counted the way the system does"""
    step = 1024 if os.name == "nt" else 1000
    for name in ("bytes", "KB", "MB", "GB", "TB"):
        if size_ < step or name == "TB":
            return f"{size_:.0f} {name}" if name in ("bytes", "KB") or size_ >= 100 else f"{units.show(round(size_, 1))} {name}"
        size_ /= step
    return ""


def place(path: str) -> str:
    """'Documents › Taxes': where a file is, without the long way there"""
    folder = os.path.dirname(path)
    for root in sorted([*machine.folders().values(), *machine.clouds()], key=len, reverse=True):
        if os.path.normcase(folder + os.sep).startswith(os.path.normcase(root.rstrip("/\\") + os.sep)):
            inside = os.path.relpath(folder, root)
            return " › ".join([os.path.basename(root.rstrip("/\\")), *([] if inside == "." else inside.split(os.sep))])
    return os.path.basename(folder) or folder


def age(changed: float) -> str:
    """'from today', 'from 3 March'"""
    day, today = datetime.date.fromtimestamp(changed), clock.now().date()
    if day >= today:
        return "from today"
    if (today - day).days == 1:
        return "from yesterday"
    return "from " + (f"{day:%B} {day.day}" if machine.country() == "US" else f"{day.day} {day:%B}") + (f" {day.year}" if day.year != today.year else "")
