"""Exact answers without the AI: units, money, tips and discounts, and numbers in words."""

import re
import time

import machine

# ── Numbers in words ──────────────────────────────────────
_ONES = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_BIG = {"hundred": 100, "thousand": 1000, "lakh": 10 ** 5, "lac": 10 ** 5, "lakhs": 10 ** 5, "million": 10 ** 6, "crore": 10 ** 7, "crores": 10 ** 7, "billion": 10 ** 9}
_SMALL = rf"(?:(?:{'|'.join(_TENS)})(?:[ -](?:{'|'.join(list(_ONES)[1:10])}))?|{'|'.join(sorted(_ONES, key=len, reverse=True))})"
_HUNDREDS = rf"(?:(?:{_SMALL}|an?) hundred(?: (?:and )?{_SMALL})?|{_SMALL})"
_WORDS = re.compile(rf"\b(?:(?:{_HUNDREDS}|an?) thousand(?: (?:and )?{_HUNDREDS})?|{_HUNDREDS})\b")


def _count(words: str) -> int:
    whole = part = 0
    for w in re.split(r"[ -]+", words):
        if w in _ONES or w in _TENS:
            part += _ONES.get(w, _TENS.get(w))
        elif w in ("a", "an"):
            part = 1
        elif w == "hundred":
            part = (part or 1) * 100
        elif w == "thousand":
            whole, part = whole + (part or 1) * 1000, 0
    return whole + part


def digits(text: str) -> str:
    """'twenty five percent' -> '25 percent', 'two and a half cups' -> '2.5 cups', 'half a mile' -> '0.5 mile', '1/2 cup' -> '0.5 cup', '5 lakh' -> '500000'"""
    text = re.sub(r"(?<=\d),(?=\d\d\d\b|\d\d,)", "", text)
    text = _WORDS.sub(lambda m: str(_count(m[0])), text)
    text = re.sub(r"\b(\d+) point (\d+)\b", r"\1.\2", text)
    text = re.sub(r"(\d+) ?([½¼¾])", lambda m: str(int(m[1]) + {"½": 0.5, "¼": 0.25, "¾": 0.75}[m[2]]), text)
    text = re.sub(r"[½¼¾]", lambda m: str({"½": 0.5, "¼": 0.25, "¾": 0.75}[m[0]]), text)
    text = re.sub(r"\b(?:(\d+) and )?(?:a |1 )?(half|quarter|3 quarters)(?: of)?(?: an?)?(?= [a-z])", lambda m: str(int(m[1] or 0) + {"half": 0.5, "quarter": 0.25}.get(m[2], 0.75)), text)
    text = re.sub(r"(?<![\d/.])(\d) (\d)/([2348])(?![\d/])", lambda m: str(int(m[1]) + int(m[2]) / int(m[3])), text)
    text = re.sub(r"(?<![\d/.])(\d)/([2348])(?= [a-z])", lambda m: str(round(int(m[1]) / int(m[2]), 6)), text)
    return re.sub(r"\b(?:(\d+(?:\.\d+)?)|an?) ?(lakhs?|lac|crores?|million|billion|thousand|k(?= (?:dollars?|euros?|rupees|usd|pkr|inr)))\b",
                  lambda m: show(float(m[1] or 1) * _BIG.get(m[2], 1000), plain=True), text)


def show(value: float, plain=False) -> str:
    """32.186880 -> '32.19', 1609.344 -> '1,609.34', 0.0012345 -> '0.001235'"""
    if value == 0:
        return "0"
    size = abs(value)
    places = 2 if size >= 1 else min(12, 3 - _power(size))
    text = f"{value:.{places}f}" if plain else f"{value:,.{places}f}"
    return re.sub(r"\.?0+$", "", text) if "." in text else text


def _power(size: float) -> int:
    n = 0
    while size < 1 and n > -12:
        size, n = size * 10, n - 1
    return n


# ── Units ─────────────────────────────────────────────────
# kind: (names, how much in the first unit of its kind, one, many)
_UNITS = {
    "length": (("m|metres?|meters?", 1, "metre", "metres"), ("km|kms|kilomet(?:re|er)s?", 1000, "kilometre", "kilometres"), ("cm|cms|centimet(?:re|er)s?", .01, "centimetre", "centimetres"),
               ("mm|millimet(?:re|er)s?", .001, "millimetre", "millimetres"), ("miles?|mi", 1609.344, "mile", "miles"), ("feet|foot|ft|'", .3048, "foot", "feet"),
               ("inch(?:es)?|in|\"", .0254, "inch", "inches"), ("yards?|yds?", .9144, "yard", "yards"), ("nautical miles?", 1852, "nautical mile", "nautical miles"),
               ("light[ -]?years?", 9.4607304725808e15, "light year", "light years")),
    "weight": (("kg|kgs|kilos?|kilograms?", 1, "kilogram", "kilograms"), ("g|gms?|grams?|grammes?", .001, "gram", "grams"), ("mg|milligrams?", 1e-6, "milligram", "milligrams"),
               ("pounds?|lbs?", .45359237, "pound", "pounds"), ("ounces?|oz", .028349523125, "ounce", "ounces"), ("stones?", 6.35029318, "stone", "stone"),
               ("tonnes?|metric tons?|tons?", 1000, "tonne", "tonnes"), ("tolas?", .0116638038, "tola", "tolas"), ("carats?", .0002, "carat", "carats"), ("maunds?", 37.3242, "maund", "maunds")),
    "volume": (("ml|millilit(?:re|er)s?", 1, "millilitre", "millilitres"), ("l|lit(?:re|er)s?", 1000, "litre", "litres"), ("cups?", 236.5882365, "US cup", "US cups"),
               ("tablespoons?|tbsps?|tbs", 14.78676478125, "tablespoon", "tablespoons"), ("teaspoons?|tsps?", 4.92892159375, "teaspoon", "teaspoons"),
               ("fluid ounces?|fl\\.? ?oz", 29.5735295625, "fluid ounce", "fluid ounces"), ("pints?", 473.176473, "US pint", "US pints"), ("quarts?", 946.352946, "US quart", "US quarts"),
               ("gallons?|gal", 3785.411784, "US gallon", "US gallons"), ("cl|centilit(?:re|er)s?", 10, "centilitre", "centilitres")),
    "speed": (("km/h|kmh|kph|kmph|kilomet(?:re|er)s? (?:per|an) hour", 1, "kilometre per hour", "kilometres per hour"), ("mph|miles? (?:per|an) hour", 1.609344, "mile per hour", "miles per hour"),
              ("m/s|met(?:re|er)s? per second", 3.6, "metre per second", "metres per second"), ("knots?", 1.852, "knot", "knots")),
    "area": (("square met(?:re|er)s?|sq\\.? ?m(?:et(?:re|er)s?)?|m2|m²", 1, "square metre", "square metres"), ("square (?:feet|foot)|sq\\.? ?(?:ft|feet|foot)|ft2", .09290304, "square foot", "square feet"),
             ("square kilomet(?:re|er)s?|sq\\.? ?km|km2|km²", 1e6, "square kilometre", "square kilometres"), ("square miles?|sq\\.? ?mi(?:les?)?", 2589988.110336, "square mile", "square miles"),
             ("square yards?|sq\\.? ?y(?:ar)?ds?|gaj", .83612736, "square yard", "square yards"), ("acres?", 4046.8564224, "acre", "acres"), ("hectares?|ha", 10000, "hectare", "hectares"),
             ("marlas?", 25.29285264, "marla", "marlas"), ("kanals?", 505.8570528, "kanal", "kanals")),
    "data": (("bytes?", 1, "byte", "bytes"), ("kb|kilobytes?", 1e3, "kilobyte", "kilobytes"), ("mb|megabytes?", 1e6, "megabyte", "megabytes"), ("gb|gigabytes?|gigs?", 1e9, "gigabyte", "gigabytes"),
             ("tb|terabytes?", 1e12, "terabyte", "terabytes"), ("mbits?|megabits?", 125e3, "megabit", "megabits"), ("gbits?|gigabits?", 125e6, "gigabit", "gigabits")),
    "time": (("seconds?|secs?", 1, "second", "seconds"), ("minutes?|mins?", 60, "minute", "minutes"), ("hours?|hrs?", 3600, "hour", "hours"), ("days?", 86400, "day", "days"),
             ("weeks?", 604800, "week", "weeks")),
    "energy": (("kcal|kilocalories?|calories?|cals?", 1, "calorie", "calories"), ("kj|kilojoules?", 1 / 4.184, "kilojoule", "kilojoules"), ("kwh|kilowatt[ -]hours?", 3600 / 4.184, "kilowatt hour", "kilowatt hours")),
}
_FLAT = [(kind, re.compile(names), size, one, many) for kind, units in _UNITS.items() for names, size, one, many in units]
_DEGREES = {"c": r"(?:°|º|degrees? )?(?:c|celsius|celcius|centigrade)", "f": r"(?:°|º|degrees? )?(?:f|fahrenheit|farenheit)", "k": r"(?:degrees? )?(?:k|kelvins?)"}
_ANY = "|".join(names for units in _UNITS.values() for names, *_ in units)
_WARM = "|".join(_DEGREES.values())


def _unit(text: str) -> list:
    """Every meaning of a name: 'pounds' is only the weight here, money comes later"""
    return [(kind, size, one, many) for kind, names, size, one, many in _FLAT if names.fullmatch(text)]


# ── Money ─────────────────────────────────────────────────
_RUPEE = {"PK": "PKR", "IN": "INR", "NP": "NPR", "LK": "LKR", "MU": "MUR", "SC": "SCR"}
_DOLLAR = {"US": "USD", "CA": "CAD", "AU": "AUD", "NZ": "NZD", "SG": "SGD", "HK": "HKD"}
_HOME = {**_RUPEE, **_DOLLAR, "GB": "GBP", "BD": "BDT", "AE": "AED", "SA": "SAR", "QA": "QAR", "KW": "KWD", "JP": "JPY", "CN": "CNY", "KR": "KRW", "CH": "CHF", "SE": "SEK", "NO": "NOK", "DK": "DKK", "PL": "PLN",
         "TR": "TRY", "RU": "RUB", "BR": "BRL", "MX": "MXN", "PH": "PHP", "TH": "THB", "ID": "IDR", "MY": "MYR", "VN": "VND", "ZA": "ZAR", "NG": "NGN", "EG": "EGP", "AF": "AFN", "UA": "UAH"}
_MONEY = {      # code: (names, what she says)
    "USD": (r"us dollars?|american dollars?|usd|us\$", "US dollars"), "EUR": (r"euros?|eur|€", "euros"), "GBP": (r"british pounds?|pounds? sterling|sterling|gbp|quid|£", "British pounds"),
    "INR": (r"indian rupees?|inr|₹", "Indian rupees"), "PKR": (r"pakistani rupees?|pkr", "Pakistani rupees"), "NPR": (r"nepali rupees?|nepalese rupees?|npr", "Nepali rupees"),
    "LKR": (r"sri lankan rupees?|lkr", "Sri Lankan rupees"), "BDT": (r"takas?|bangladeshi takas?|bdt", "taka"), "AED": (r"dirhams?|uae dirhams?|emirati dirhams?|aed", "UAE dirhams"),
    "SAR": (r"riyals?|saudi riyals?|sar", "Saudi riyals"), "QAR": (r"qatari riyals?|qar", "Qatari riyals"), "KWD": (r"kuwaiti dinars?|kwd", "Kuwaiti dinars"), "JPY": (r"yen|japanese yen|jpy|¥", "Japanese yen"),
    "CNY": (r"yuan|chinese yuan|rmb|renminbi|cny", "Chinese yuan"), "KRW": (r"(?:south )?korean won|krw|₩|won", "South Korean won"), "CAD": (r"canadian dollars?|cad", "Canadian dollars"),
    "AUD": (r"australian dollars?|aud", "Australian dollars"), "NZD": (r"new zealand dollars?|nzd", "New Zealand dollars"), "SGD": (r"singapore dollars?|sgd", "Singapore dollars"),
    "HKD": (r"hong kong dollars?|hkd", "Hong Kong dollars"), "CHF": (r"swiss francs?|francs?|chf", "Swiss francs"), "SEK": (r"swedish kron(?:a|or)|sek", "Swedish kronor"),
    "NOK": (r"norwegian kron(?:e|er)|nok", "Norwegian kroner"), "DKK": (r"danish kron(?:e|er)|dkk", "Danish kroner"), "PLN": (r"zloty|zlotys|pln", "Polish zloty"),
    "TRY": (r"turkish liras?|liras?|₺", "Turkish lira"), "RUB": (r"(?:russian )?roubles?|(?:russian )?rubles?|rub|₽", "Russian roubles"), "BRL": (r"brazilian rea(?:l|is)|reais|brl", "Brazilian reais"),
    "MXN": (r"mexican pesos?|mxn", "Mexican pesos"), "PHP": (r"philippine pesos?|₱", "Philippine pesos"), "THB": (r"(?:thai )?baht|thb", "Thai baht"), "IDR": (r"(?:indonesian )?rupiah|idr", "Indonesian rupiah"),
    "MYR": (r"(?:malaysian )?ringgit|myr", "Malaysian ringgit"), "VND": (r"(?:vietnamese )?dong|vnd", "Vietnamese dong"), "ZAR": (r"(?:south african )?rand|zar", "South African rand"),
    "NGN": (r"(?:nigerian )?naira|ngn", "Nigerian naira"), "EGP": (r"egyptian pounds?|egp", "Egyptian pounds"), "AFN": (r"afghanis?|afn", "Afghani"), "UAH": (r"hryvnias?|uah", "Ukrainian hryvnia")}
_ANY_MONEY = "|".join(names for names, _ in _MONEY.values()) + r"|dollars?|bucks?|\$|rupees?|rs\.?|₨|pounds?|pesos?"
_RATES = "https://open.er-api.com/v6/latest/USD"
_kept = {"at": 0.0, "rates": {}, "day": ""}


def _coins(text: str) -> list:
    """The money that is meant. "Rupees" and "dollars" depend on where the user lives, and rupees may stay two."""
    text = text.strip(" .")
    code = next((c for c, (names, _) in _MONEY.items() if re.fullmatch(names, text)), "")
    if code:
        return [code]
    here = machine.country()
    if re.fullmatch(r"dollars?|bucks?|\$", text):
        return [_DOLLAR.get(here, "USD")]
    if re.fullmatch(r"rupees?|rs|₨", text):      # the region says Pakistan and the clock India? Then both
        east = time.localtime().tm_gmtoff / 3600
        return [_RUPEE[here]] if here in _RUPEE and {"PK": 5, "IN": 5.5}.get(here, east) == east else ["INR", "PKR"]
    if re.fullmatch(r"pounds?", text):
        return ["GBP"]
    return ["MXN"] if re.fullmatch(r"pesos?", text) else []


def _rates() -> dict:
    """What one US dollar is worth in every money. The table comes once in a few hours; what is counted with it stays here."""
    if time.time() - _kept["at"] > 6 * 3600:
        got = machine.fetch(_RATES)
        if got.get("result") != "success" or not got.get("rates", {}).get("USD"):
            raise ValueError("no rates")
        day = time.gmtime(got["time_last_update_unix"])
        _kept.update(at=time.time(), rates=got["rates"], day=f"{day.tm_mday} {time.strftime('%B', day)}")
    return _kept["rates"]


def _money(amount: float, a: str, b: str) -> str:
    have, want = _coins(a), _coins(b) if b else _coins("rupees") if machine.country() in _RUPEE else [_HOME.get(machine.country(), "EUR")]
    if not b and have == want:                  # "what's the dollar rate", in America
        want = ["EUR"]
    if not have or not want:
        return ""
    if len(have) > 1:                           # "500 rupees in dollars", and no idea which rupees
        have, want = have, want[:1]
    if set(have) == set(want):
        return ""
    try:
        rates = _rates()
        found = [(h, w, amount / rates[h] * rates[w]) for h in have for w in want if h != w]
    except (OSError, ValueError, KeyError, TypeError):
        return "[gesture:sad] I can't reach the exchange rates right now, Daddy. Is the internet on?"
    said = lambda n, code: f"{show(n) if n < 1000 or n == int(n) else f'{round(n):,}'} {_MONEY[code][1]}"       # noqa: E731
    if len(have) > 1:
        return f"[gesture:nod] {' and '.join(f'{said(amount, h)} are about {said(n, w)}' for h, w, n in found)}. That's the rate of {_kept['day']}."
    is_are = "is" if amount == 1 else "are"
    first = said(amount, have[0]) if amount != 1 else "1 " + re.sub(r"s$", "", _MONEY[have[0]][1])
    return f"[gesture:nod] {first} {is_are} about {' or '.join(said(n, w) for _, w, n in found)}. That's the rate of {_kept['day']}."


# ── The sentences ─────────────────────────────────────────
_ASK = r"(?:(?:how (?:much|many|long|tall|far|big|heavy|fast|hot|cold|warm)(?:'s| is| are| do| does)?|what(?:'s| is| are)?|convert|change|calculate|work out|so|and) )*"
_N = r"(-?\d+(?:\.\d+)?)"
_FEET = re.compile(rf"{_N} ?(?:feet|foot|ft|') ?(?:and )?{_N} ?(?:inch(?:es)?|in|\"|'')?(?= (?:in|into|to)\b)")
_CONVERT = re.compile(rf"{_ASK}{_N} ?({_WARM}|{_ANY}) (?:in|into|to|as|equals?(?: how many)?|is how many|are how many|make how many) ?(?:how many )?({_WARM}|{_ANY})")
_HOW_MANY = re.compile(rf"how (?:many|much) ({_WARM}|{_ANY}) (?:(?:are|is)(?: there)? in|in|is|are|equals?|make(?:s)?(?: up)?|to) (?:{_N}|an?|one|1|the)? ?({_WARM}|{_ANY})")
_PAY = re.compile(rf"{_ASK}(?:(\$|€|£|₹|¥|₨|₩|rs\.?|us\$) ?{_N}|(?:{_N}|an?|one) ?({_ANY_MONEY})(?: worth)?) (?:in|into|to|as|equals?(?: how many)?) ?(?:how many )?({_ANY_MONEY})(?: today| now| right now)?")
_RATE = re.compile(rf"(?:what(?:'s| is) )?(?:the |today's )?(?:(?:exchange )?rate (?:of|for) )?(?:the |an? |one |1 )?({_ANY_MONEY}) (?:(?:exchange )?rate|(?:to|in|vs) (?:the )?({_ANY_MONEY})(?: (?:exchange )?rate)?)(?: today| now| right now)?")
_TIP = re.compile(rf"{_ASK}(?:the |an? )?(?:{_N} ?(?:%|percent)(?: of)? tip|tip(?: of {_N} ?(?:%|percent))?)(?: be)? (?:on|for|of) (?:an? |the )?(?:bill (?:of |for )?)?[$€£₹]? ?{_N}(?: ?(?:{_ANY_MONEY}))?(?: (?:bill|meal))?(?: at {_N} ?(?:%|percent))?")
_OFF = re.compile(rf"{_ASK}{_N} ?(?:%|percent) (off|discount on|less than|more than)(?: of)? [$€£₹]? ?{_N}(?: ?(?:{_ANY_MONEY}))?")
_SPLIT = re.compile(rf"(?:{_ASK})(?:split|divide) (?:an? |the )?(?:bill (?:of |for )?)?[$€£₹]? ?{_N}(?: ?(?:{_ANY_MONEY}))?(?: bill)? (?:between|among|by|with|for) {_N}(?: (?:people|persons?|friends|of us|ways))?(?: with (?:an? )?{_N} ?(?:%|percent) tip)?")


def _warmth(n: float, a: str, b: str) -> str:
    kelvin = {"c": n + 273.15, "f": (n + 459.67) * 5 / 9, "k": n}[a]
    if kelvin < -1e-9:
        return "[gesture:think] That's colder than anything can be, Daddy!"
    got = {"c": kelvin - 273.15, "f": kelvin * 9 / 5 - 459.67, "k": kelvin}[b]
    name = {"c": "°C", "f": "°F", "k": " kelvin"}
    return f"[gesture:nod] {show(n)}{name[a]} is {show(round(got, 1) + 0.0)}{name[b]}."


def _convert(n: float, a: str, b: str, called="") -> str:
    degrees = [next((d for d, names in _DEGREES.items() if re.fullmatch(names, x)), "") for x in (a, b)]
    if all(degrees):
        return _warmth(n, *degrees) if degrees[0] != degrees[1] else ""
    from_, to = _unit(a), _unit(b)
    for kind, size, one, many in from_:
        for other, size2, one2, many2 in to:
            if kind == other and one != one2:
                got = n * size / size2
                value, few = show(got), n == 1 or 0 < n < 1 or called
                inches = round(got * 12)
                tall = f", so {inches // 12} feet {inches % 12}" if one2 == "foot" and 3 < got < 9 and inches % 12 and one in ("centimetre", "metre") else ""
                return f"[gesture:nod] {called or f'{show(n)} {one if few else many}'} {'is' if few else 'are'} {value} {one2 if value == '1' else many2}{tall}."
    if from_ and to and from_[0][0] != to[0][0]:
        kinds = {"length": "a length", "weight": "a weight", "volume": "a volume", "speed": "a speed", "area": "an area", "data": "a size of files", "time": "a time", "energy": "energy"}
        return f"[gesture:think] That doesn't fit together, Daddy: {from_[0][3]} are {kinds[from_[0][0]]}, and {to[0][3]} are {kinds[to[0][0]]}."
    return ""


def parse(low: str):
    """('unit', number, from, to), ('money', ...), ('tip', percent, bill), ('off', percent, how, price), ('split', bill, people, tip), or None. low: the sentence in small letters."""
    text = digits(low)
    text = re.sub(r"^(?:how (?:tall|long|big|far) is |what is |convert |what's )?(?=\d+ ?(?:feet|foot|ft|'))", "", text)
    tall = _FEET.match(text)
    if tall:
        text = f"{float(tall[1]) + float(tall[2]) / 12!r} feet" + text[tall.end():]
    m = _TIP.fullmatch(text)
    if m:
        return "tip", float(m[1] or m[2] or m[4] or 15), float(m[3])
    m = _OFF.fullmatch(text)
    if m:
        return "off", float(m[1]), m[2], float(m[3])
    m = _SPLIT.fullmatch(text)
    if m and 1 < float(m[2]) == int(float(m[2])):
        return "split", float(m[1]), int(float(m[2])), float(m[3] or 0)
    m = _CONVERT.fullmatch(text)
    if m:
        return "unit", float(m[1]), m[2], m[3], *([f"{show(float(tall[1]))} feet {show(float(tall[2]))}"] if tall else [])
    m = _HOW_MANY.fullmatch(text)
    if m and (m[2] or re.search(r"\b(?:an?|one|1|the) \S+$", low) or re.match(r"how many", text)):
        return "unit", float(m[2] or 1), m[3], m[1]
    m = re.fullmatch(rf"how (?:many|much) ({_ANY_MONEY}) (?:is|are|do i get for|for|make) ((?:{_N} ?)?(?:{_ANY_MONEY})|[$€£₹] ?{_N})", text)
    m = _PAY.fullmatch(f"{m[2]} in {m[1]}" if m else text)
    if m:
        return "money", float(m[2] or m[3] or 1), m[1] or m[4], m[5]
    m = _RATE.fullmatch(text)
    if m and (m[2] or "rate" in text):
        return "money", 1.0, m[1], m[2] or ""
    return None


def answer(asked: tuple) -> str:
    """What she says to what parse() found. '' when it makes no sense after all."""
    kind, *a = asked
    if kind == "unit":
        return _convert(*a)
    if kind == "money":
        return _money(*a)
    cash = lambda n: f"{n:,.2f}".removesuffix(".00")        # noqa: E731
    if kind == "tip":
        tip = a[1] * a[0] / 100
        return f"[gesture:nod] A {show(a[0])}% tip on {cash(a[1])} is {cash(tip)}. That makes {cash(a[1] + tip)} together."
    if kind == "off":
        change = a[2] * a[0] / 100
        return f"[gesture:nod] That's {cash(a[2] + change if a[1] == 'more than' else a[2] - change)}." + ("" if a[1] == "more than" else f" You save {cash(change)}.")
    whole = a[0] * (1 + a[2] / 100)
    return f"[gesture:nod] {'With the tip that' if a[2] else 'That'}'s {cash(round(whole / a[1], 2))} for each of the {a[1]}."
