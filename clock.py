"""The time and the date: here and in other places, which day something is, and points in time as people say them."""

import datetime
import functools
import re

import machine
import units

_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTH = "|".join(f"{m[:3]}(?:{m[3:]})?" if len(m) > 3 else m for m in _MONTHS).replace("sep(?:tember)?", "sept?(?:ember)?")
_FEASTS = {"christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new years": (1, 1), "new year's": (1, 1), "new year's day": (1, 1), "new year's eve": (12, 31),
           "valentine's day": (2, 14), "valentines day": (2, 14), "halloween": (10, 31)}


def now() -> datetime.datetime:
    return datetime.datetime.now()


def until(at: datetime.datetime, now_: datetime.datetime) -> float:
    """Seconds, also over the night when the clocks change"""
    return at.timestamp() - now_.timestamp()


def said(t) -> str:
    """'3:42 PM'"""
    return f"{t.hour % 12 or 12}:{t.minute:02} {'AM' if t.hour < 12 else 'PM'}"


def short(t) -> str:
    """'11 PM', '7:30 AM'"""
    return {"12:00 AM": "midnight", "12:00 PM": "noon"}.get(said(t), said(t).replace(":00", ""))


def written(day, year=False) -> str:
    """'Thursday, 24 December', in America 'Thursday, December 24'"""
    text = f"{day:%B} {day.day}" if machine.country() == "US" else f"{day.day} {day:%B}"
    return f"{day:%A}, {text}" + (f"{',' if machine.country() == 'US' else ''} {day.year}" if year else "")


def lasting(seconds: float) -> str:
    """'2 hours and 5 minutes', 'less than a minute'"""
    minutes = round(seconds / 60)
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    parts = [f"{n} {name}{'' if n == 1 else 's'}" for n, name in ((days, "day"), (hours, "hour"), (minutes if not days else 0, "minute")) if n]
    return " and ".join(parts) or "less than a minute"


# ── Points in time ────────────────────────────────────────
_IN = re.compile(r"(?:in|after|within)?(?: another)? ?(?:(\d+(?:\.\d+)?) ?(?:hours?|hrs?|h))?(?:,? ?(?:and )?(\d+(?:\.\d+)?) ?(?:minutes?|mins?|m))?(?:,? ?(?:and )?(\d+) ?(?:seconds?|secs?))?(?: from now| time)?")
_AT = re.compile(r"(?:(tonight|today|tomorrow|this (?:evening|afternoon|morning)),? ?)?(?:(?:at|by|until|till|for) )?(?:(half past|quarter past|quarter to|(\d+) (?:minutes? )?(past|to)) )?"
                 r"(\d{1,2})(?:[:. ](\d{2}))?(?: ?([ap])\.? ?m\.?| ?o'?clock)?(?:,? (tonight|today|tomorrow(?: (?:morning|evening|night|afternoon))?|(?:in the |this )(?:morning|afternoon|evening)|at night))?")


def when(text: str, at=None):
    """'in half an hour', 'at 11 pm', 'at quarter to 8', 'at midnight' -> the point in time, or None. Without am or pm the next one counts."""
    at = at or now()
    text = re.sub(r"\b(?:an? )?half (?:an? )?hour\b", "30 minutes", text.strip(" ,."))
    text = re.sub(r"\ban? (?=(?:hour|minute)\b)", "1 ", text)
    text = re.sub(r"\b(\d+|one|two|three) hours? and a half\b", lambda m: f"{units.digits(m[1])}.5 hours", text)
    text = units.digits(text).replace("0.25 past", "quarter past").replace("0.25 to", "quarter to").replace("0.5 past", "half past")
    text = re.sub(r"\b(?:12 )?(?:noon|midday)\b", "12:00 pm", re.sub(r"\b(?:12 )?midnight\b", "12:00 am", text))
    m = _IN.fullmatch(text)
    if m and (m[1] or m[2] or m[3]) and re.match(r"(?:in|after|within)\b|.*\b(?:from now|time)$", text):
        return at + datetime.timedelta(hours=float(m[1] or 0), minutes=float(m[2] or 0), seconds=float(m[3] or 0))
    m = _AT.fullmatch(text)
    if not m or not (m[2] or m[6] or m[7] or m[8] or m[1] or re.search(r"\bat\b|\bby\b|o'?clock", text)):
        return None
    hour, minute, half, part = int(m[5]), int(m[6] or 0), m[7] or "", f"{m[1] or ''} {m[8] or ''}"
    if hour > 23 or minute > 59 or half and not 1 <= hour <= 12:
        return None
    if not half and 1 <= hour <= 12:
        half = "a" if "morning" in part else "p" if re.search("afternoon|evening", part) else ("a" if hour in (12, 1, 2, 3, 4) else "p") if "night" in part else ""
    hours = [hour % 12 + (12 if half == "p" else 0)] if half else [hour] if not 1 <= hour <= 12 else [hour % 12, hour % 12 + 12]
    off = {"half past": 30, "quarter past": 15, "quarter to": -15}.get(m[2] or "", int(m[3]) * (1 if m[4] == "past" else -1) if m[3] else 0)
    points = [at.replace(hour=h, minute=minute, second=0, microsecond=0) + datetime.timedelta(minutes=off) for h in hours]
    if "tomorrow" in part:
        points = [p + datetime.timedelta(days=1) for p in points]
        return next((p for p in points if p.hour >= 7), points[-1])
    return min(p if p > at else p + datetime.timedelta(days=1) for p in points)


def day(text: str, today=None):
    """'14 february', 'friday', 'tomorrow', 'christmas' -> the date, or None"""
    today = today or now().date()
    text = re.sub(r"^(?:on |the |next |this |coming )+", "", text.strip())
    if text in ("today", "tomorrow", "yesterday", "day after tomorrow", "day before yesterday"):
        return today + datetime.timedelta(days={"today": 0, "tomorrow": 1, "yesterday": -1, "day after tomorrow": 2, "day before yesterday": -2}[text])
    if text in _WEEK:
        return today + datetime.timedelta(days=(_WEEK.index(text) - today.weekday() - 1) % 7 + 1)
    year = re.search(r",? ?(?:in )?((?:19|20|21)\d\d)$", text)
    text = text[:year.start()] if year else text
    m = re.fullmatch(rf"(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({_MONTH})|({_MONTH}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?", text)
    if text in _FEASTS:
        month, number = _FEASTS[text]
    elif m:
        month, number = next(i for i, name in enumerate(_MONTHS, 1) if name[:3] == (m[2] or m[3])[:3]), int(m[1] or m[4])
    else:
        return None
    try:
        found = datetime.date(int(year[1]) if year else today.year, month, number)
        return found if year or found >= today else found.replace(year=today.year + 1)
    except ValueError:                          # 30 February, or a leap day that isn't this year
        return next((datetime.date(y, 2, 29) for y in range(today.year, today.year + 9) if month == 2 and number == 29 and not year and y % 4 == 0 and datetime.date(y, 2, 29) >= today), None)


# ── Other places ──────────────────────────────────────────
_ZONES = """Asia/Karachi pakistan lahore islamabad rawalpindi faisalabad multan peshawar quetta|Asia/Kolkata india delhi new_delhi mumbai bombay bangalore bengaluru chennai pune kolkata calcutta jaipur ahmedabad lucknow goa kerala punjab
Asia/Dhaka bangladesh|Asia/Kathmandu nepal|Asia/Colombo sri_lanka|Asia/Kabul afghanistan|Asia/Tehran iran|Asia/Baghdad iraq|Asia/Riyadh saudi_arabia saudi mecca makkah medina madinah jeddah|Asia/Dubai uae abu_dhabi sharjah the_uae emirates
Asia/Qatar qatar doha|Asia/Kuwait kuwait|Asia/Muscat oman|Asia/Bahrain bahrain|Asia/Jerusalem israel tel_aviv|Asia/Gaza palestine|Asia/Beirut lebanon|Asia/Amman jordan|Asia/Damascus syria|Asia/Shanghai china beijing shenzhen guangzhou wuhan
Asia/Hong_Kong|Asia/Taipei taiwan|Asia/Tokyo japan osaka kyoto|Asia/Seoul south_korea korea busan|Asia/Singapore|Asia/Kuala_Lumpur malaysia|Asia/Jakarta indonesia|Asia/Makassar bali|Asia/Bangkok thailand phuket|Asia/Ho_Chi_Minh vietnam saigon hanoi
Asia/Manila philippines the_philippines|Asia/Yangon myanmar|Asia/Tashkent uzbekistan|Asia/Almaty kazakhstan|Europe/London uk the_uk england britain great_britain scotland wales united_kingdom manchester birmingham edinburgh glasgow liverpool leeds
Europe/Dublin ireland|Europe/Paris france marseille lyon nice|Europe/Berlin germany munich hamburg frankfurt cologne stuttgart|Europe/Madrid spain barcelona valencia|Europe/Lisbon portugal porto|Europe/Rome italy milan venice naples florence
Europe/Amsterdam netherlands the_netherlands holland rotterdam|Europe/Brussels belgium|Europe/Zurich switzerland geneva|Europe/Vienna austria|Europe/Stockholm sweden|Europe/Oslo norway|Europe/Copenhagen denmark|Europe/Helsinki finland
Europe/Warsaw poland krakow|Europe/Prague czech_republic czechia|Europe/Budapest hungary|Europe/Bucharest romania|Europe/Sofia bulgaria|Europe/Belgrade serbia|Europe/Zagreb croatia|Europe/Athens greece|Europe/Istanbul turkey ankara
Europe/Kyiv kiev ukraine|Europe/Moscow st_petersburg|Atlantic/Reykjavik iceland|Africa/Cairo egypt|Africa/Casablanca morocco|Africa/Tunis tunisia|Africa/Algiers algeria|Africa/Lagos nigeria abuja|Africa/Accra ghana|Africa/Nairobi kenya
Africa/Addis_Ababa ethiopia|Africa/Johannesburg south_africa cape_town pretoria durban|America/New_York washington boston miami atlanta philadelphia orlando florida detroit washington_dc|America/Chicago texas houston dallas austin new_orleans
America/Denver colorado salt_lake_city|America/Phoenix arizona|America/Los_Angeles la california san_francisco seattle las_vegas san_diego silicon_valley portland hollywood|America/Anchorage alaska|Pacific/Honolulu hawaii|America/Toronto ottawa montreal
America/Vancouver|America/Edmonton calgary|America/Mexico_City mexico|America/Sao_Paulo rio rio_de_janeiro|America/Argentina/Buenos_Aires argentina|America/Santiago chile|America/Lima peru|America/Bogota colombia|America/Caracas venezuela|America/Havana cuba
Australia/Sydney canberra|Australia/Melbourne|Australia/Brisbane|Australia/Perth|Australia/Adelaide|Pacific/Auckland new_zealand wellington|UTC gmt utc greenwich"""
_WIDE = {("usa", "us", "the us", "the usa", "america", "united states", "the united states", "the states"): (("New York", "America/New_York"), ("Los Angeles", "America/Los_Angeles")),
         ("canada",): (("Toronto", "America/Toronto"), ("Vancouver", "America/Vancouver")), ("australia",): (("Sydney", "Australia/Sydney"), ("Perth", "Australia/Perth")),
         ("russia",): (("Moscow", "Europe/Moscow"), ("Vladivostok", "Asia/Vladivostok")), ("brazil",): (("São Paulo", "America/Sao_Paulo"), ("Manaus", "America/Manaus"))}


@functools.lru_cache(maxsize=1)
def _places() -> dict:
    found = {}
    for entry in re.split(r"[|\n]", _ZONES):
        zone, *names = entry.split()
        for name in [zone.split("/")[-1].lower(), *names]:
            found[name.replace("_", " ")] = zone
    return found


def _icu_offset(zone: str, at: datetime.datetime) -> float:
    """Windows has its own list of the time zones, also when Python has none."""
    import ctypes
    icu, bad = ctypes.CDLL("icu"), ctypes.c_int(0)
    icu.ucal_open.restype, icu.ucal_open.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p, ctypes.c_int32, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p]
    icu.ucal_setMillis.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_void_p]
    icu.ucal_get.argtypes, icu.ucal_close.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p], [ctypes.c_void_p]
    calendar = icu.ucal_open(zone, -1, None, 0, ctypes.byref(bad))
    if not calendar or bad.value > 0:
        raise OSError(zone)
    try:
        icu.ucal_setMillis(calendar, at.timestamp() * 1000, ctypes.byref(bad))
        return (icu.ucal_get(calendar, 15, ctypes.byref(bad)) + icu.ucal_get(calendar, 16, ctypes.byref(bad))) / 1000
    finally:
        icu.ucal_close(calendar)


def offset(zone: str, at=None):
    """Seconds between that place and Greenwich right now, or None when this computer doesn't know the zone"""
    at = at or datetime.datetime.now(datetime.timezone.utc)
    if zone == "UTC":
        return 0.0
    try:
        import zoneinfo
        return at.astimezone(zoneinfo.ZoneInfo(zone)).utcoffset().total_seconds()
    except Exception:                           # Python on Windows can come without the list
        try:
            return _icu_offset(zone, at)
        except (OSError, AttributeError):
            return None


def places(name: str) -> list:
    """'tokyo' -> [("Tokyo", seconds from Greenwich)], 'america' -> two of them, [] when it isn't known here"""
    name = re.sub(r"\s+", " ", name.lower()).strip()
    wide = next((two for names, two in _WIDE.items() if name in names), None)
    zone = _places().get(name)
    some = wide or ([(name.removeprefix("the ").title() if len(name.removeprefix("the ")) > 3 else name.upper(), zone)] if zone else [])
    found = [(title, offset(z)) for title, z in some]
    return [] if any(o is None for _, o in found) else found


# ── The sentences ─────────────────────────────────────────
_PLACE = r"([^\W\d_][^\d,?!]{1,40}?)"
_NOW = re.compile(rf"(?:what(?:'s| is) the (?:current )?time|what time is it|what time(?:'s it| it is)|the (?:current |exact )?time|(?:current|local) time|what(?:'s| is) the local time|have you got the time|do you have the time)(?: (?:right )?now)?(?: (?:in|at) {_PLACE})?(?: (?:right )?now)?")
_DATE = re.compile(r"(?:what(?:'s| is) )?(?:the |today's |the current |the exact )date(?: (?:is it )?(?:today|now|right now))?|what(?:'s| is) today|what (?:date|day|day of the week|day and date|weekday) (?:is it|is today|do we have)(?: (?:today|now))?|what(?:'s| is) the day(?: today)?|what day of the month is it")
_PART = re.compile(r"(?:what|which) (month|year|week|week number|season) (?:is it|is this|are we in|do we have)(?: now| right now)?|what(?:'s| is) the (?:current )?(week number|year|month)")
_OF = re.compile(r"(?:what|which) (?:day|date|weekday|day of the week)(?:'s| is| was| will)(?: it)?(?: be)?(?: on)? (.+?)(?: (?:fall|falls|be) on)?|(?:what|which) (?:day|weekday) (?:does|did|will) (.+?) (?:fall|be|land)(?: on)?|what(?:'s| is| was) the date(?: on| of)? (.+)|(?:when|what date) is (christmas(?: eve| day)?|halloween|new year'?s(?: eve| day)?|valentine'?s day)")
_UNTIL = re.compile(r"how (?:long|much time|many minutes|many hours|much longer)(?: (?:is it|is there|do i have|is left|left|is|have i got))?(?: left)? (?:un)?(?:til|till|to|before) (.+?)")
_APART = re.compile(rf"(?:what(?:'s| is) )?(?:the )?time (?:zone )?difference (?:between|with|to) {_PLACE}(?: (?:and|to) {_PLACE})?|how (?:many hours|far) (?:ahead|behind) is {_PLACE}")
_SUN = re.compile(rf"(?:when(?:'s| is| will| does| do)?|what time(?:'s| is| does| will)?) (?:the )?(?:(sunset|sunrise)|sun (?:going to )?(set|rise|go(?:es)? down|come up|comes up|sets|rises)|(?:it )?(?:get|be) (dark|light))(?: be)?"
                  rf"(?: (?:on |in )?(today|tomorrow|{'|'.join(_WEEK)}))?(?: (?:in|at) {_PLACE})?(?: (?:on )?(today|tomorrow|{'|'.join(_WEEK)}))?")
_SUNTIME = re.compile(rf"what(?:'s| is) (?:the |today's |tomorrow's )?(sunset|sunrise)(?: time)?(?: (?:for )?(today|tomorrow))?(?: (?:in|at) {_PLACE})?(?: (?:for )?(today|tomorrow))?|(sunset|sunrise)(?: time)?(?: (?:for )?(today|tomorrow))?(?: (?:in|at) {_PLACE})?")
_HERE = re.compile(r"(?:here|my (?:city|town|area|country|place)|the (?:morning|evening|afternoon|world|game|movie|video|picture|story)|this .+|your .+|my .+|space|heaven|minecraft)")


def parse(low: str):
    """('now', place or ''), ('date',), ('part', 'year'), ('day', date), ('until', time), ('apart', a, b), ('sun', 'set' or 'rise', day, place), or None"""
    m = _NOW.fullmatch(low)
    if m and not (m[1] and re.fullmatch(r"(?:my|your|this|the) .+", m[1]) and not _places().get(m[1])):
        return "now", "" if m[1] in (None, "here") else m[1]
    if _DATE.fullmatch(low):
        return ("date",)
    m = _PART.fullmatch(low)
    if m:
        return "part", (m[1] or m[2]).split()[0]
    m = _OF.fullmatch(low)
    found = m and day(next(filter(None, m.groups())))
    if found:
        return "day", found, bool(m[3] or m[4])
    m = re.fullmatch(r"(?:how (?:many days|long|many more days)(?: (?:is it|are there|are left|left|do i have))? (?:un)?(?:til|till|to|before) )(.+?)", low)
    found = m and m[1] not in ("today", "tomorrow", "yesterday") and day(m[1])
    if found:
        return "days", found, m[1]
    m = _UNTIL.fullmatch(low)
    if m:
        text = m[1]
        at = when(text if re.match(r"(?:at|by) ", text) else "at " + text)
        return ("until", at, text) if at else None
    m = _APART.fullmatch(low)
    if m and not (m[2] and _HERE.fullmatch(m[2]) and m[2] != "here"):
        a, b = m[1] or m[3], m[2] or ""
        return ("apart", b if a == "here" else a, "" if b == "here" or a == "here" else b) if a != b else None
    m = _SUNTIME.fullmatch(low)
    if m and (m[1] or "time" in low or m[6] or m[7]):
        place = m[3] or m[7] or ""
        return ("sun", "rise" if (m[1] or m[5]) == "sunrise" else "set", m[2] or m[4] or m[6] or ("tomorrow" if "tomorrow" in low else "today"), place) if not _HERE.fullmatch(place) else None
    m = _SUN.fullmatch(low)
    if m and not (m[5] and _HERE.fullmatch(m[5]) and m[5] != "here"):
        rise = m[1] == "sunrise" or (m[2] or "").startswith(("rise", "come")) or m[3] == "light"
        return "sun", "rise" if rise else "set", m[4] or m[6] or "today", "" if m[5] in (None, "here") else m[5]
    return None


def there(seconds: float) -> datetime.datetime:
    """The time at a place that is so many seconds from Greenwich"""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(seconds=seconds)


def time_in(found: list) -> str:
    """found: [("Tokyo", 32400.0)]"""
    here = now()
    said_all = []
    for i, (title, seconds) in enumerate(found):
        t = there(seconds)
        other = "" if t.date() == here.date() else " tomorrow" if t.date() > here.date() else " yesterday"
        said_all.append(f"{said(t)}{other} in {title}")
    return f"[gesture:nod] It's {' and '.join(said_all)}."


def apart(a: tuple, b=None) -> str:
    """How far two places are apart: ("Tokyo", 32400.0), and here when there is no second one"""
    mine = b[1] if b else datetime.datetime.now().astimezone().utcoffset().total_seconds()
    hours = (a[1] - mine) / 3600
    name = f"{b[0]}" if b else "you"
    if not hours:
        return f"[gesture:nod] {a[0]} and {b[0]} have the same time." if b else f"[gesture:nod] {a[0]} has the same time as you."
    return f"[gesture:nod] {a[0]} is {units.show(abs(hours))} hour{'' if abs(hours) == 1 else 's'} {'ahead of' if hours > 0 else 'behind'} {name}. It's {said(there(a[1]))} there now."


def answer(asked: tuple) -> str:
    """What she says. Other places and the sun are for controls.py, which may have to ask the weather service."""
    kind, t = asked[0], now()
    if kind == "now":
        return f"It's {said(t)}, Daddy." + (" You should be asleep, you know!" if 1 <= t.hour < 5 else "")
    if kind == "date":
        return f"It's {written(t, year=True)}."
    if kind == "part":
        season = ("winter", "spring", "summer", "autumn")[t.month % 12 // 3]
        return {"month": f"It's {t:%B}.", "year": f"It's {t.year}.", "week": f"It's week {t.isocalendar()[1]}.", "season": f"It's {season} in the northern half of the world."}[asked[1]]
    if kind == "day":
        d, far = asked[1], (asked[1] - t.date()).days
        if asked[2]:
            return f"That's {written(d, year=d.year != t.year)}."
        if -1 <= far <= 1:
            return f"{('Yesterday was', 'Today is', 'Tomorrow is')[far + 1]} {written(d)}."
        return f"{f'{d:%B} {d.day}' if machine.country() == 'US' else f'{d.day} {d:%B}'}{f' {d.year}' if d.year != t.year else ''} {'is' if far >= 0 else 'was'} a {d:%A}."
    if kind == "days":
        far, d = (asked[1] - t.date()).days, asked[1]
        name = asked[2].title().replace("'S", "'s") if asked[2] in _FEASTS else f"{d:%A}" if asked[2] in _WEEK else written(d, year=d.year != t.year)
        return "[gesture:excited] That's today!" if not far else f"One more sleep until {name}!" if far == 1 else f"{far} days until {name}, Daddy." if far > 0 else f"That was {-far} days ago."
    if kind == "until":
        return f"{lasting((asked[1] - t).total_seconds()).capitalize()} until {short(asked[1])}, Daddy."
    return ""
