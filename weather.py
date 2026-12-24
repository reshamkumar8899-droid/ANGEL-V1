"""The weather from open-meteo.com: free, without a key. Only the name of the city and where it lies go there, never where the computer is."""

import datetime
import difflib
import re
import time
import unicodedata
import urllib.parse

import clock
import machine

_SEARCH = "https://geocoding-api.open-meteo.com/v1/search?format=json&count={count}&language={language}&name={name}"
_ONE = "https://geocoding-api.open-meteo.com/v1/get?format=json&language=en&id={id}"
_FORECAST = ("https://api.open-meteo.com/v1/forecast?latitude={lat:.2f}&longitude={lon:.2f}&timezone=auto&forecast_days=9"
             "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation,is_day"
             "&hourly=temperature_2m,apparent_temperature,precipitation_probability,weather_code,wind_speed_10m"
             "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset,wind_speed_10m_max")
_kept = {}                                      # address -> (when, answer): the same question again costs nothing


def _get(url: str, fresh: float):
    old = _kept.get(url)
    if old and time.time() - old[0] < fresh:
        return old[1]
    got = machine.fetch(url)
    if len(_kept) > 60:
        _kept.clear()
    _kept[url] = time.time(), got
    return got


# ── Where ─────────────────────────────────────────────────
def _plain(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.lower())
    return re.sub(r"[^\w]+", " ", "".join(c for c in text if not unicodedata.combining(c))).strip()


def _search(name: str, count=10, language="en") -> list:
    got = _get(_SEARCH.format(count=count, language=language, name=urllib.parse.quote(name)), 86400).get("results") or []
    return [p for p in got if str(p.get("feature_code", "PPL")).startswith(("PPL", "ADM", "PCL", "ISL")) and "latitude" in p]


_TONGUES = {"DEVANAGARI": ("hi", "mr"), "ARABIC": ("ur", "ar", "fa"), "CYRILLIC": ("ru", "uk"), "BENGALI": ("bn",), "TAMIL": ("ta",), "TELUGU": ("te",), "GUJARATI": ("gu",), "GURMUKHI": ("pa",),
            "KANNADA": ("kn",), "MALAYALAM": ("ml",), "CJK": ("ja", "zh"), "HANGUL": ("ko",), "THAI": ("th",), "GREEK": ("el",), "HEBREW": ("he",), "KATAKANA": ("ja",), "HIRAGANA": ("ja",)}


def _in_other_letters(name: str) -> list:
    import languages
    for language in _TONGUES.get(languages.alphabet(name), ()):
        found = [p for p in _search(name, 3, language) if (p.get("population") or 0) > 1000 and _plain(p["name"]) == _plain(name)]
        if found:
            return [_get(_ONE.format(id=found[0]["id"]), 86400)]
    return []


def label(place: dict, long=False) -> str:
    """'Lahore', or 'Lahore, Pakistan' / 'Springfield, Illinois'"""
    name, area, land = place["name"], place.get("admin1") or "", place.get("country") or ""
    more = area if place.get("country_code") in ("US", "CA", "AU") and area != name else land
    return f"{name}, {more}" if long and more and more != name else name


def full(place: dict) -> str:
    """How it is kept in the settings, so that it is found again: 'Hyderabad, Sindh, Pakistan'"""
    parts = [place["name"], place.get("admin1") or "", place.get("country") or ""]
    return ", ".join(p for i, p in enumerate(parts) if p and p not in parts[:i])


# Old and short names, and areas that people call by name
_ALSO = {"bombay": "Mumbai", "calcutta": "Kolkata", "madras": "Chennai", "peking": "Beijing", "saigon": "Ho Chi Minh City", "makkah": "Mecca", "madinah": "Medina", "madina": "Medina", "muenchen": "Munich",
         "koeln": "Cologne", "la": "Los Angeles", "nyc": "New York", "new york city": "New York", "sf": "San Francisco", "vegas": "Las Vegas", "pindi": "Rawalpindi", "kashmir": "Srinagar", "washington": "Washington, District of Columbia"}


def find(name: str, home="") -> tuple:
    """("one", place), or ("ask", [two places]) when the name isn't clear, or ("none", []). home: the country that counts first ("PK"). Raises OSError without internet."""
    name = _ALSO.get(name.lower().strip(), name)
    parts = [p.strip() for p in name.split(",") if p.strip()]
    wide = next((two for names, two in clock._WIDE.items() if name.lower().strip() in names), ())
    if wide:                                    # a country with several climates
        return "ask", [find(f"{title}, {'United States' if title == 'New York' else ''}", home)[1] for title, _ in wide]
    if not parts:
        return "none", []
    import languages
    if languages.foreign(name):
        found = _in_other_letters(parts[0])
        return ("one", found[0]) if found else ("none", [])
    first, want = parts[0], _plain(parts[0])

    def one(p):                                 # Hyderabad, not Hyderābād
        return "one", {**p, "name": first.title() if first.islower() else first} if first.isascii() and not p["name"].isascii() and _plain(p["name"]) == want else p
    people = lambda p: p.get("population") or 0         # noqa: E731
    found = _search(first, 20 if parts[1:] else 10)
    if parts[1:]:                               # "Hyderabad, Pakistan"
        about = lambda p: {_plain(x) for x in (p.get("admin1") or "", p.get("country") or "", p.get("country_code") or "")}       # noqa: E731
        fits = [p for p in found if all(_plain(x) in about(p) for x in parts[1:])]
        if fits:
            return one(max(fits, key=lambda p: (_plain(p["name"]) == want, people(p))))
    same = sorted((p for p in found if _plain(p["name"]) == want or p is found[0] and p.get("population", 0) and p["population"] > 100_000 and not p["name"].isascii()), key=people, reverse=True)
    same = same or [p for p in found[:1] if want in (_plain(p.get("admin1") or ""), _plain(p.get("country") or ""))]
    if found and _plain(found[0]["name"]) != want and people(found[0]) > 500_000 and not _plain(found[0]["name"]).startswith(want):
        same = [found[0]]                       # Bombay is Mumbai: the service knows the old name
    if same and str(same[0].get("feature_code")).startswith("PCL"):         # a whole country: its best known city
        city = clock.places(want)
        zone = clock._places().get(want, "").split("/")[-1].replace("_", " ")
        if city and zone:
            return find(zone, home)
        return "one", same[0]
    here = [p for p in same if p.get("country_code") == home and people(p) > 100_000]
    if here:
        return one(here[0])
    if same and people(same[0]) >= 1000:
        if len(same) > 1 and people(same[1]) > people(same[0]) / 5 and people(same[1]) > 50_000 and home == "":
            return "ask", same[:2]
        return one(same[0])
    # Nobody lives there, or there is no such place: "Lahor", "Dehli", "Londn"
    close = [p for p in found if people(p) > 100_000 and _plain(p["name"]).startswith(want[:3])]
    for known in difflib.get_close_matches(want, [n for n in clock._places() if n.isascii()], 3, 0.72):
        close += [p for p in _search(known.title(), 3)[:1] if people(p) > 50_000]
    if not close:
        for short in (want[:-1], want[:-2], want[:5], want[:4]):
            if len(short) > 2:
                close += [p for p in _search(short) if people(p) > 50_000 and difflib.SequenceMatcher(None, want, _plain(p["name"])).ratio() > 0.6]
            if close:
                break
    near = {}
    for p in sorted(close, key=lambda p: (-round(difflib.SequenceMatcher(None, want, _plain(p["name"])).ratio(), 1), p.get("country_code") != home, -people(p))):
        near.setdefault((p["name"], p.get("country_code")), p)
    if near:
        return "ask", [*near.values(), *(p for p in same[:1] if p.get("country_code") == home)][:2]
    return one(same[0]) if same else ("none", [])


def forecast(place: dict) -> dict:
    return _get(_FORECAST.format(lat=place["latitude"], lon=place["longitude"]), 600)


# ── What is asked? ────────────────────────────────────────
_DAYS = "|".join(clock._WEEK)
_PARTS = "morning|afternoon|evening|night"
_WHEN = re.compile(rf"(?:,? ?\b(?:(right now|now|currently|at the moment|outside now)|(?:for |later )?(today|tonight)|(?:on |for |the )*(tomorrow|day after tomorrow)(?: (?:in the |at )?({_PARTS}))?|(?:for )?(?:this|in the|later this) ({_PARTS})"
                   rf"|(?:on |for |this |next )*({_DAYS})(?: (?:in the |at )?({_PARTS}))?|(?:on |at |over |for )?(?:this |the |next )?(weekend)|(?:for |over )?(?:this|next|the)(?: whole| coming)? (week)|(?:for |over )?the (?:next|coming) (?:few |\d )?(days)|(?:in )(\d) days|(later)(?: today)?|at (night)))(?:'s)?(?=\W|$)", re.I)
_LIKE = r"(?: like)?"
_WEATHER = re.compile(rf"(?:(?:what|how)(?:'s| is| will| are| does| about)?(?: it)? )?(?:the |today's |tomorrow's |a |any )?(?:current |local )?(?:weather|forecast)(?: (?:forecast|report|update|conditions?))?(?: (?:be|look|going to be|looking|supposed to be|gonna be))?{_LIKE}(?: outside| out there| here)?|what's it like (?:outside|out there)|how is it (?:outside|out there)")
_FALL = r"(rain|snow|storm|thunder|hail|drizzle|pour|rainy|snowy|stormy|raining|snowing|pouring|a storm|a thunderstorm|thunderstorms?|showers?)"
_RAIN = re.compile(rf"(?:is it|will it|will there|is there|does it|do we have|are we|will we|is it going|is there going)(?: (?:going to|gonna|to|be|have|get|any|a chance of|expected to|supposed to|look like))* {_FALL}(?: outside| here| again| a lot)?|(?:any|chances? of|what(?:'s| is| are) the chances? of|how likely is) (?:any )?{_FALL}|(when|what time) (?:will|does|is) (?:it|the rain) (?:going to )?(?:start |stop |start to )?{_FALL}?(?:stop|start)?")
_UMBRELLA = re.compile(r"(?:(?:do|will|would) (?:i|we) need|should (?:i|we) (?:take|bring|carry|have|pack)|is it worth taking) (?:an?|my|the|our) (?:umbrella|raincoat|rain jacket)(?: with me)?")
_HOW = re.compile(r"(?:how|what)(?:'s| is)? (?:the )?(warm|hot|cold|cool|chilly|windy|humid|temperature|temp)(?: (?:is|will|does|outside|out|right|there|the|temperature|it))*(?: (?:be|get|going to be|going to get|outside|out there|here|like))*|what temperature (?:is it|will it be)(?: outside| here)?"
                  r"|how (?:warm|hot|cold|cool) (?:is it|will it be|will it get|does it get|is it going to be|is it going to get)(?: outside| out there| here)?|(?:the )?temperature(?: outside)?|how many degrees (?:is it|are there|will it be)(?: outside)?")
_IS = re.compile(r"(?:is it|will it be|is it going to be|will it get|is it gonna be)(?: (?:very|really|too|so))? (warm|hot|cold|cool|chilly|freezing|sunny|cloudy|windy|foggy|clear|icy)(?: (outside|out there|out|here))?")
_WEAR = re.compile(r"(?:(?:do|will|would) (?:i|we) need|should (?:i|we) (?:wear|take|bring|put on)|is it) (?:an? |my |to wear (?:an? |my )?)?(?:warm |light |thick )?(jacket|coat|sweater|jumper|hoodie|scarf|gloves|hat|cap|jacket weather|shorts|t-?shirt)(?: weather)?(?: (?:outside|with me))?|what should i wear(?: outside)?|can i (?:wear|go out in) (shorts|a t-?shirt)")
_NOWHERE = re.compile(r"(?:my|your|his|her|the|this|that|a|an|our|their|here|there|in|it|me|you|space|heaven|hell|mars|venus|jupiter|saturn|mercury|neptune|uranus|pluto|moon|sun|general|minecraft|roblox|fortnite|english|hindi|urdu|celsius|fahrenheit|winter|summer|spring|autumn|"
                      + "|".join(clock._MONTHS) + r")(?: .*)?", re.I)


def parse(low: str):
    """(kind, place or '', when) for a question about the weather, or None. kind: 'weather', 'rain', 'snow', 'rain when', 'umbrella', 'warm', 'wind', 'wear' or a word such as 'sunny'.
    when: 'now', 'today', 'tonight', 'week', 'weekend', or (day, part): (1, 'evening')"""
    if re.search(r"\bin here$|^what(?:'s| is) weather$|\b(?:yesterday|last (?:week|night|month|year)|was|were|app|widget|website)\b", low):
        return None
    when = ""
    rest = low
    for m in _WHEN.finditer(low):
        if when:
            return None
        when = _when(m)
        rest = (low[:m.start()] + " " + low[m.end():]).strip()
    rest = re.sub(r"\s+", " ", rest).strip(" ,")
    place = ""
    m = re.match(r"^(.+?) (?:in|at|for|near|around) (?:the city of )?([^\W\d_][^\d?!]*)$", rest)
    if m and not re.fullmatch(r"(?:the )?(?:long run|moment|end)", m[2]) and not re.search(r"^(?!.*weather).*forecast for ", rest):
        rest, place = m[1], m[2].strip()
        if place in ("here", "my city", "my town", "my area", "my place", "this city", "town", "the city"):
            place = ""
    asked = _kind(rest)
    if not asked and not place:                 # "Lahore weather", "weather Lahore", "what's Lahore's weather like"
        m = re.fullmatch(r"(?:what's |what is |how's |how is )?(?:the )?([^\W\d_][\w .'-]{1,30}?)(?:'s)? (?:weather|forecast)(?: forecast| report)?(?: like)?|weather (?:forecast |report )?([^\W\d_][\w .'-]{1,30})", rest)
        if m and not re.search(r"\b(?:the|like|love|hate|nice|good|bad|great|this|that|is|under|about|hot|cold|any|cute|space|check|open|play|stormy|rainy|crazy|weird|lovely|beautiful|terrible|awful|today|proof|channel|girl|man|vane|balloon|station|data|api|icon|song|or|and|not)\b", m[1] or m[2]):
            asked, place = "weather", m[1] or m[2]
    if not asked or place and (_NOWHERE.fullmatch(place) and not re.fullmatch(r"the (?:hague|bahamas|maldives|philippines|netherlands|us|usa|uk|uae|emirates)", place) or len(place.split()) > 4):
        return None
    if asked == "clear" and not when and not rest.endswith("outside"):
        return None                             # "is it clear?" is about something she said
    if asked == "wind" and not when:
        when = "now"
    return asked, place, when or ("now" if asked in ("weather", "warm") or asked in _SKY else "today")


_SKY = ("hot", "cold", "cool", "chilly", "freezing", "sunny", "cloudy", "windy", "foggy", "clear", "icy")


def _kind(text: str) -> str:
    if _WEATHER.fullmatch(text):
        return "weather"
    if _UMBRELLA.fullmatch(text):
        return "umbrella"
    m = _RAIN.fullmatch(text)
    if m:
        what = next((g for g in (m[1], m[2], m[4]) if g), "rain")
        return "rain when" if m[3] else "snow" if "snow" in what else "rain"
    m = _HOW.fullmatch(text)
    if m:
        return "wind" if m[1] == "windy" else "warm"
    m = _IS.fullmatch(text)
    if m:
        return m[1]
    return "wear" if _WEAR.fullmatch(text) else ""


def _when(m):
    now, today, day, part1, part2, week_day, part3, weekend, week, days, number, later, night = m.groups()
    if now:
        return "now"
    if today or later or night:
        return "tonight" if today == "tonight" or night else "today"
    if day:
        return (2 if day.startswith("day") else 1), part1 or ""
    if part2:
        return (0, part2) if part2 != "night" else "tonight"
    if week_day:
        ahead = (clock._WEEK.index(week_day.lower()) - clock.now().weekday()) % 7
        return (ahead or (7 if "next" in m[0] else 0)), part3 or ""
    return "weekend" if weekend else (int(number), "") if number else "week"


# ── The answer ────────────────────────────────────────────
_CODES = ((0, "sunny", "clear"), (1, "mostly sunny", "mostly clear"), (2, "partly cloudy", "partly cloudy"), (3, "cloudy", "cloudy"), (48, "foggy", "foggy"), (57, "drizzling", "drizzling"), (65, "rainy", "rainy"),
          (67, "freezing rain", "freezing rain"), (77, "snowy", "snowy"), (82, "full of showers", "full of showers"), (86, "full of snow showers", "full of snow showers"), (99, "stormy", "stormy"))
_NOUNS = {"drizzling": "some drizzle", "rainy": "rain", "freezing rain": "freezing rain", "snowy": "snow", "full of showers": "showers", "full of snow showers": "snow showers", "stormy": "thunderstorms",
          "sunny": "sunshine", "clear": "a clear sky", "mostly sunny": "a lot of sun", "mostly clear": "a mostly clear sky", "partly cloudy": "sun and clouds", "cloudy": "clouds", "foggy": "fog"}
_PART_HOURS = {"morning": (6, 12), "afternoon": (12, 18), "evening": (17, 23), "night": (20, 30), "": (7, 23)}


def _sky(code, day=True) -> str:
    return next((d if day else n for limit, d, n in _CODES if (code or 0) <= limit), "cloudy")


def _shown(celsius: float, warm: bool) -> str:
    return f"{round(celsius * 9 / 5 + 32 if warm else celsius)}°"


class _Slice:
    """Some hours of the forecast: the lowest and highest warmth, the chance of rain and when it is highest, and the worst sky"""

    def __init__(self, data: dict, day: int, start: int, end: int):
        hourly = data["hourly"]
        at = range(day * 24 + start, min(day * 24 + max(end, start + 1), len(hourly["time"])))
        pick = lambda name: [(hourly[name][i], i) for i in at if hourly[name][i] is not None] or [(0, day * 24 + start)]      # noqa: E731
        self.low, self.high = min(pick("temperature_2m"))[0], max(pick("temperature_2m"))[0]
        self.feels = min(pick("apparent_temperature"))[0]
        self.feels_high = max(pick("apparent_temperature"))[0]
        rain = pick("precipitation_probability")
        self.rain = round(max(rain)[0])
        self.rain_at = next(i for value, i in rain if value == max(rain)[0]) % 24
        self.rain_hours = [i % 24 for value, i in rain if value >= 40]
        self.wind = max(pick("wind_speed_10m"))[0]
        codes = [c for c, _ in pick("weather_code")]
        wet = [c for c in codes if c > 48]
        self.code = max(wet) if len(wet) * 4 >= len(codes) or self.rain >= 60 and wet else max(set(codes), key=codes.count)
        self.snow = any(c in (71, 73, 75, 77, 85, 86) for c in codes)
        self.day = (start + end) / 2 < 19


def _hour(h: int) -> str:
    return clock.short(datetime.time(h))


def _gesture(code, feels) -> str:
    return "[gesture:shake] " if code >= 95 else "[gesture:sad] " if 50 < code < 70 or 79 < code < 83 else "[gesture:excited] " if code > 70 or code < 2 and 15 < feels < 31 else "[gesture:nod] "


def _a(number: int) -> str:
    """'a 60', 'an 85'"""
    return f"{'an' if number in (8, 11, 18) or 80 <= number < 90 else 'a'} {number}"


def say(kind: str, when, place: dict, data: dict, fahrenheit=False, home=True) -> str:
    """One or two spoken sentences"""
    now, there = data["current"], clock.there(data["utc_offset_seconds"])
    first = (there.date() - datetime.date.fromisoformat(data["hourly"]["time"][0][:10])).days
    name = label(place, long=not home)
    hour = there.hour
    deg = lambda c: _shown(c, fahrenheit)       # noqa: E731
    if when in ("week", "weekend"):
        return _days(kind, when, name, data, first, there, deg)
    if when == "now":
        day, start, end, called = 0, hour, 24, "today"
    elif when == "today":
        day, start, end, called = 0, hour, 24, "today"
    elif when == "tonight":
        day, start, end, called = 0, max(hour, 18) if hour > 4 else hour, 30 if hour > 4 else 7, "tonight"
    else:
        day, part = when
        start, end = _PART_HOURS[part]
        if day == 0 and hour > start:
            start = min(hour, end - 1)
        named = "today" if day == 0 else "tomorrow" if day == 1 else f"on {there.date() + datetime.timedelta(days=day):%A}"
        called = (f"this {part}" if day == 0 else f"{named} {part}") if part else named
    if day + first > 8:
        return "[gesture:think] That's too far ahead, Daddy. I can only see one week."
    s = _Slice(data, day + first, start, end)
    code, feels = now["weather_code"] or 0, now["apparent_temperature"]
    wet_now = (now.get("precipitation") or 0) > 0 or code > 50
    wet = "snow" if kind == "snow" or s.snow and s.high < 3 else "rain"
    is_now = when == "now" or when == "today" and kind in ("weather", "warm")
    if kind in ("rain", "snow", "umbrella", "rain when"):
        falling = {"snow": code in (71, 73, 75, 77, 85, 86)}.get(kind, wet_now)
        if falling and called in ("today", "tonight"):
            dry = next((i for i in range(hour + 1, 24) if (data["hourly"]["precipitation_probability"][first * 24 + i] or 0) < 30), None)
            end_of_it = f" It should stop around {_hour(dry)}." if dry else ""
            return f"[gesture:sad] Yes, it's {'snowing' if kind == 'snow' else 'coming down'} in {name} right now.{end_of_it}{' Take your umbrella!' if kind != 'snow' else ' Dress warm!'}"
        if kind == "snow" and not s.snow:
            return f"[gesture:shake] No snow in {name} {called}. It gets {deg(s.low)} to {deg(s.high)}."
        peak = f", most likely around {_hour(s.rain_at)}" if len(s.rain_hours) < end - start - 1 else ""
        if s.rain >= 60:
            return f"[gesture:sad] Yes, probably: there's {_a(s.rain)}% chance of {wet} in {name} {called}{peak}." + ("" if wet == "snow" else " Take an umbrella!")
        if s.rain >= 30:
            return f"[gesture:think] Maybe. There's {_a(s.rain)}% chance of {wet} in {name} {called}{peak}." + ("" if wet == "snow" else " A small umbrella can't hurt.")
        return f"[gesture:nod] No, it looks dry in {name} {called}" + (f", only {_a(s.rain)}% chance of {wet}." if s.rain else ".")
    if kind == "wear":
        return _wear(s, name, called, deg)
    if kind in ("wind", "windy"):
        wind = now["wind_speed_10m"] if is_now else s.wind
        words = "hardly any wind" if wind < 12 else "a light breeze" if wind < 25 else "quite a bit of wind" if wind < 45 else "a strong wind" if wind < 70 else "a storm"
        return f"{'[gesture:shake] ' if wind >= 45 else '[gesture:nod] '}There's {words} in {name} {'right now' if is_now else called}: about {round(wind / 1.609344 if fahrenheit else wind)} {'mph' if fahrenheit else 'km/h'}."
    sky = _sky(code, now.get("is_day", 1)) if is_now else _sky(s.code, s.day)
    if kind in _SKY and kind != "windy":
        return _yes_no(kind, is_now, now, s, sky, name, called, deg)
    felt = f", and it feels like {deg(feels)}" if is_now and abs(feels - now["temperature_2m"]) >= 3 else ""
    if kind == "warm":
        if is_now:
            return f"{_gesture(code, feels)}It's {deg(now['temperature_2m'])} in {name} right now{felt}." + (f" Today goes up to {deg(s.high)}." if hour < 14 and s.high - now["temperature_2m"] >= 2 else "")
        return f"{_gesture(s.code, s.feels_high)}It will be {deg(s.low)} to {deg(s.high)} in {name} {called}."
    if is_now:
        text = f"{_gesture(code, feels)}It's {deg(now['temperature_2m'])} and {_now_words(code, now.get('is_day', 1))} in {name} right now{felt}."
        more = f"up to {deg(s.high)}" if hour < 14 and s.high - now["temperature_2m"] >= 2 else f"down to {deg(s.low)} tonight" if hour >= 14 and now["temperature_2m"] - s.low >= 3 else ""
        chance = f"{_a(s.rain)}% chance of {wet} around {_hour(s.rain_at)}" if s.rain >= 30 and not wet_now else ""
        return text + (f" It goes {more}{f', with {chance}' if chance else ''}." if more else f" There's {chance}." if chance else "")
    chance = f", and {_a(s.rain)}% chance of {wet}" if s.rain >= 30 else ""
    return f"{_gesture(s.code, s.feels_high)}{called[0].upper() + called[1:]} in {name}: {_NOUNS.get(sky, sky)}, {deg(s.low)} to {deg(s.high)}{chance}."


def _now_words(code, day) -> str:
    """'raining' is what it does now, 'rainy' is a day"""
    return {"rainy": "raining", "snowy": "snowing", "full of showers": "raining on and off", "full of snow showers": "snowing on and off", "stormy": "thundering", "freezing rain": "icy with freezing rain"}.get(_sky(code, day), _sky(code, day))


def _wear(s, name, called, deg) -> str:
    cold = min(s.feels, s.low)
    words = ("[gesture:shake] Yes! Your warmest coat, and gloves too" if cold < 2 else "[gesture:nod] Yes, take a warm jacket" if cold < 10 else "[gesture:nod] A light jacket would be good" if cold < 17
             else "[gesture:nod] Not really, but something with long sleeves is nice later" if cold < 21 else "[gesture:excited] No, it stays warm")
    return f"{words}: it's {deg(s.low)} to {deg(s.high)} in {name} {called}." + (f" And an umbrella: {s.rain}% chance of rain." if s.rain >= 40 else "")


def _yes_no(kind, is_now, now, s, sky, name, called, deg) -> str:
    low, high = (now["apparent_temperature"],) * 2 if is_now else (s.feels, s.feels_high)
    code = now["weather_code"] if is_now else s.code
    yes = {"hot": high >= 30, "warm": high >= 20, "cold": low < 10, "cool": low < 18, "chilly": low < 14, "freezing": low <= 1, "icy": low <= 0, "sunny": code in (0, 1, 2) and bool(now.get("is_day", 1) if is_now else s.day),
           "clear": code < 2, "cloudy": code in (2, 3), "foggy": code in (45, 48)}[kind]
    warmth = deg(now["temperature_2m"]) if is_now else f"{deg(s.low)} to {deg(s.high)}"
    when = "right now" if is_now else called
    return f"{'[gesture:nod] Yes' if yes else '[gesture:shake] Not really'}, it{chr(39) + 's' if is_now else ' will be'} {warmth} with {_NOUNS.get(sky, sky)} in {name} {when}."


def _days(kind, when, name, data, first, there, deg) -> str:
    daily = data["daily"]
    ahead = [i for i in range(7) if (there.weekday() + i) % 7 > 4][:2] if when == "weekend" else range(1, 8)
    if when == "weekend" and there.weekday() == 6:
        ahead = [0]
    some = [(there.date() + datetime.timedelta(days=i), first + i) for i in ahead if first + i < len(daily["time"])]
    chance = lambda i: daily["precipitation_probability_max"][i] or 0       # noqa: E731
    white = lambda i: daily["weather_code"][i] in (71, 73, 75, 77, 85, 86)       # noqa: E731
    wet = [f"{d:%A}" for d, i in some if (white(i) if kind == "snow" else chance(i) >= 50)]
    low, high = min(daily["temperature_2m_min"][i] for _, i in some), max(daily["temperature_2m_max"][i] for _, i in some)
    rain = f"{'Snow' if kind == 'snow' else 'Rain'} is likely on {' and '.join([', '.join(wet[:-1]), wet[-1]] if len(wet) > 1 else wet)}" if wet and len(wet) < len(some) else f"Expect {'snow' if kind == 'snow' else 'rain'} every day" if wet else "No snow" if kind == "snow" else "It looks dry"
    if kind in ("rain", "snow", "umbrella", "rain when"):
        return f"{'[gesture:sad] ' if wet else '[gesture:nod] '}{rain} in {name}{' this weekend' if when == 'weekend' else ' this week'}."
    if when == "weekend":
        each = ", ".join(f"{d:%A} {_NOUNS.get(_sky(daily['weather_code'][i]), '')} and up to {deg(daily['temperature_2m_max'][i])}" for d, i in some)
        return f"{'[gesture:sad] ' if wet else '[gesture:excited] '}The weekend in {name}: {each}." + (f" {rain}." if wet else "")
    return f"{'[gesture:nod] '}The next days in {name}: {deg(low)} to {deg(high)}. {rain}."


def sun(way: str, day: str, place: dict, data: dict) -> str:
    """When the sun rises or sets"""
    there = clock.there(data["utc_offset_seconds"])
    ahead = {"today": 0, "tomorrow": 1}.get(day, None)
    if ahead is None:
        ahead = (clock._WEEK.index(day) - there.weekday()) % 7
    first = data["daily"]["time"].index(there.date().isoformat())
    at = datetime.datetime.fromisoformat(data["daily"]["sunrise" if way == "rise" else "sunset"][first + ahead])
    past, name = at < there, label(place)
    named = {0: "today", 1: "tomorrow"}.get(ahead, f"on {at:%A}")
    if not past or ahead:
        left = f" That's in {clock.lasting((at - there).total_seconds())}." if ahead == 0 else ""
        return f"[gesture:nod] The sun {'rises' if way == 'rise' else 'sets'} at {clock.said(at)} {named} in {name}.{left}"
    again = datetime.datetime.fromisoformat(data["daily"]["sunrise" if way == "rise" else "sunset"][first + 1])
    return f"[gesture:nod] The sun {'rose' if way == 'rise' else 'went down'} at {clock.said(at)} in {name}. Tomorrow it's at {clock.said(again)}."


def line(place: dict, data: dict, fahrenheit=False) -> str:
    """One sentence for a look at the day"""
    there = clock.there(data["utc_offset_seconds"])
    first = (there.date() - datetime.date.fromisoformat(data["hourly"]["time"][0][:10])).days
    s, now = _Slice(data, first, there.hour, 24), data["current"]
    deg = lambda c: _shown(c, fahrenheit)       # noqa: E731
    text = f"It's {deg(now['temperature_2m'])} and {_now_words(now['weather_code'] or 0, now.get('is_day', 1))} in {label(place)}"
    if there.hour < 15 and s.high - now["temperature_2m"] >= 2:
        text += f", up to {deg(s.high)} today"
    return text + (f", and rain is likely around {_hour(s.rain_at)}, so take an umbrella." if s.rain >= 50 else ".")
