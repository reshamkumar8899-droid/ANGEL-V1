"""The commonest orders for the computer in Hindi and Urdu, in their own letters or in Latin ones, without asking the AI: at once, and also offline.
Every word of the sentence must be known here. Anything else goes to the brain, as before."""

import re

import languages

_WORDS = {word: kind for kind, words in {
    "VOL": "volume vol awaaz awaz aawaz aawaaz avaaz sound वॉल्यूम वाल्यूम वोल्यूम वॉल्युम आवाज़ आवाज साउंड والیوم والیم وولیوم آواز اواز ساؤنڈ",
    "LIGHT": "brightness roshni raushni ब्राइटनेस ब्राईटनेस रोशनी برائٹنس برائیٹنس روشنی",
    "SCREEN": "screen स्क्रीन اسکرین سکرین",
    "PC": "computer kompyutar pc laptop कंप्यूटर कम्प्यूटर कम्प्युटर कंप्युटर लैपटॉप पीसी کمپیوٹر کمپوٹر لیپ_ٹاپ پی_سی",
    "UP": "badhao badha badhaa badhana bada barhao barha increase tez zyada jyada unchi uncha oonchi बढ़ाओ बढ़ा बढ़ाना बढाओ बढा तेज़ तेज ज़्यादा ज्यादा ऊँची ऊंची ऊँचा بڑھاؤ بڑھا بڑھانا تیز زیادہ اونچی اونچا",
    "DOWN": "kam ghatao ghata dheema dheemi dhima dhimi dheere halki halka कम घटाओ घटा धीमा धीमी धीरे हल्की हल्का کم گھٹاؤ گھٹا دھیما دھیمی آہستہ ہلکی ہلکا",
    "OFF": "band bandh off mute बंद बन्द ऑफ म्यूट بند آف میوٹ",
    "ON": "chalu chaalu on unmute चालू ऑन अनम्यूट چالو آن",
    "LITTLE": "thoda thodi thora thori zara थोड़ा थोड़ी ज़रा जरा تھوڑا تھوڑی ذرا",
    "LOT": "bahut bohot kaafi kafi बहुत काफ़ी काफी بہت کافی",
    "FULL": "full poora poori pura puri फुल पूरा पूरी فل پورا پوری",
    "HALF": "aadha aadhi adha adhi half आधा आधी हाफ آدھا آدھی ہاف",
    "HOW": "kitna kitni kitne कितना कितनी कितने کتنا کتنی کتنے",
    "WHAT": "kya क्या کیا",
    "LIKE": "kaisa kaisi kaise कैसा कैसी कैसे کیسا کیسی کیسے",
    "WHY": "kyun kyon kyu kyo क्यों क्यूँ क्यूं کیوں",
    "OCLOCK": "baje baja बजे बजा بجے بجا",
    "TIME": "time samay waqt vaqt टाइम समय वक़्त वक्त ٹائم وقت",
    "DATE": "date tareekh tarikh taarikh तारीख़ तारीख डेट تاریخ",
    "DAY": "din दिन دن",
    "WHICH": "kaun konsa kaunsa sa si कौन सा सी कौनसा کون سا کونسا",
    "BATTERY": "battery बैटरी بیٹری",
    "LEFT": "bachi bacha baaki baki left बची बचा बाकी बाक़ी بچی بچا باقی",
    "WEATHER": "mausam mosam weather मौसम موسم",
    "RAIN": "barish baarish बारिश بارش",
    "TODAY": "aaj aj आज آج",
    "KAL": "kal कल کل",
    "NOW": "abhi अभी ابھی",
    "WILL": "hogi hoga rahega rahegi होगी होगा रहेगा रहेगी ہوگی ہوگا رہے_گا رہے_گی ہو_گی ہو_گا",
    "INTERNET": "internet net इंटरनेट नेट انٹرنیٹ نیٹ",
    "WORK": "chal chalta चल चलता چل چلتا",
    "SLOW": "slow dheema स्लो سلو",
    "RESTART": "restart reboot रीस्टार्ट रिस्टार्ट ری_اسٹارٹ ریسٹارٹ ری_سٹارٹ",
    "LOCK": "lock लॉक لاک",
    "SLEEP": "sula sulao sleep सुला सुलाओ स्लीप سلا سلاؤ سلیپ",
    "NOT": "mat na nahi nahin मत ना नहीं مت نہ نہیں",
    "MINUTE": "minute minutes min minat मिनट منٹ",
    "HOUR": "ghanta ghante hour घंटे घंटा گھنٹے گھنٹہ",
    "THEN": "baad बाद بعد",
    "BIN": "recycle_bin रीसायकल_बिन रिसाइकल_बिन ری_سائیکل_بن",
    "EMPTY": "khali khaali खाली ख़ाली خالی",
    "DARK": "dark डार्क ڈارک",
    "MODE": "mode मोड موڈ",
    "TEMP": "garmi thand sardi गर्मी ठंड सर्दी گرمی ٹھنڈ سردی سردی",
    # said along with an order, without a meaning of its own
    "": "itna itni इतना इतनी اتنا اتنی karo kar karein karen kijiye kijie karna do de dijiye dijie ko ki ka ke par pe tak mein me main hai hain hua hui huye ho raha rahi gaya gayi please plz angel mera meri mere apna apni yeh ye wala wali percent pratishat to bhai yaar zara_sa "
        "करो कर करें कीजिए कीजिये करना दो दे दीजिए दीजिये को की का के पर पे तक में है हैं हुआ हुई हुए हो रहा रही गया गयी गई प्लीज़ प्लीज एंजल मेरा मेरी मेरे अपना अपनी यह ये परसेंट प्रतिशत तो भाई यार "
        "کرو کر کریں کیجیے کیجئے کرنا دو دے دیجیے دیجئے کو کی کا کے پر پہ تک میں ہے ہیں ہوا ہوئی ہوئے ہو رہا رہی گیا گئی پلیز اینجل میرا میری میرے اپنا اپنی یہ فیصد پرسنٹ تو بھائی یار",
}.items() for word in words.split()}
_NUMBERS = {word: str(n) for n, words in {10: "das दस دس", 20: "bees बीस بیس", 30: "tees तीस تیس", 40: "chalis chalees चालीस چالیس", 50: "pachas pachaas पचास پچاس", 60: "saath साठ ساٹھ", 70: "sattar सत्तर ستر",
                                          80: "assi अस्सी اسی", 90: "nabbe नब्बे نوے", 100: "sau सौ سو"}.items() for word in words.split()}
_PAIRS = sorted((w for w in _WORDS if "_" in w), key=len, reverse=True)
_HINDI = re.compile(r"\b(?:kar(?:o|na|ein|en)?|kijiye|kam|hai|hain|kya|kitn[aei]|kais[aei]|kyu?o?n?|ka|ki|ke|ko|baje|badha\w*|barha\w*|band|chalu|mausam|mosam|awaa?z|aawaa?z|barish|baarish|tareekh|thod[ai]|sula\w*|aaj|kal|mein|raha|rahi|hogi|hoga|rahega|khaa?li)\b", re.I)

_ORDERS = tuple((re.compile(pattern), order) for pattern, order in (
    (r"VOL (\d+)|(\d+) VOL", "set the volume to {0}"),
    (r"VOL (?:LITTLE )?(?:UP|LITTLE UP)", "volume up"),
    (r"(?:LITTLE )?VOL (?:LITTLE )?DOWN|(?:LITTLE )DOWN VOL|DOWN VOL", "volume down"),
    (r"(?:LITTLE )?UP VOL", "volume up"),
    (r"VOL OFF|OFF VOL", "mute the sound"), (r"VOL ON", "unmute the sound"),
    (r"VOL FULL|FULL VOL", "volume 100"), (r"VOL HALF|HALF VOL", "volume 50"), (r"VOL HOW", "how loud is it"),
    (r"(?:SCREEN )?LIGHT (\d+)", "set the brightness to {0}"), (r"(?:SCREEN )?LIGHT (?:LITTLE )?UP|UP LIGHT", "brightness up"), (r"(?:SCREEN )?LIGHT (?:LITTLE )?DOWN|DOWN LIGHT", "brightness down"),
    (r"(?:SCREEN )?LIGHT FULL|FULL LIGHT", "brightness 100"), (r"(?:SCREEN )?LIGHT HALF", "brightness 50"), (r"(?:SCREEN )?LIGHT HOW", "how bright is my screen"),
    (r"SCREEN OFF", "turn off the screen"), (r"DARK MODE ON", "turn on dark mode"), (r"DARK MODE OFF", "turn off dark mode"),
    (r"PC (?:NOW )?OFF", "shut down the computer"), (r"PC OFF NOT|PC NOT OFF", "don't shut down"),
    (r"(\d+) MINUTE (?:THEN )?PC OFF|PC (\d+) MINUTE (?:THEN )?OFF", "shut down in {0} minutes"), (r"(\d+) HOUR (?:THEN )?PC OFF|PC (\d+) HOUR (?:THEN )?OFF", "shut down in {0} hours"),
    (r"PC RESTART", "restart the computer"), (r"PC LOCK|LOCK PC|SCREEN LOCK", "lock my computer"), (r"PC SLEEP", "put the computer to sleep"),
    (r"(?:PC )?BATTERY (?:NOW )?HOW(?: LEFT)?|HOW BATTERY(?: LEFT)?", "how much battery is left"),
    (r"PC (?:WHY )?(?:LOT )?SLOW|PC (?:LOT )?SLOW WHY|PC WHY (?:LOT )?SLOW WORK", "why is my computer so slow"), (r"PC LIKE", "how is my computer"),
    (r"(?:WHAT )?INTERNET WORK", "is the internet working"), (r"BIN EMPTY", "empty the recycle bin"),
    (r"(?:NOW )?HOW OCLOCK|(?:NOW )?(?:TIME WHAT|WHAT TIME|TIME HOW)", "what time is it"),
    (r"(?:TODAY )?(?:WHAT DATE|DATE WHAT|WHICH DATE|DATE WHICH|WHICH WHICH DATE|WHICH DAY|WHICH WHICH DAY|WHAT DAY|DAY WHAT)", "what's the date"),
    (r"(?:TODAY |NOW )?WEATHER (?:TODAY |NOW )?LIKE", "what's the weather"), (r"(?:KAL )?WEATHER (?:KAL )?LIKE WILL|KAL WEATHER LIKE", "weather tomorrow"),
    (r"(?:WHAT )?TODAY (?:WHAT )?RAIN WILL", "will it rain today"), (r"(?:WHAT )?KAL (?:WHAT )?RAIN WILL", "will it rain tomorrow"), (r"(?:WHAT )?RAIN WILL", "will it rain today"),
))
# "computer band ho gaya", "awaaz kam hai": that is how it is, not what she should do
_IS_SO = frozenset("hai hain gaya gayi raha rahi hua hui huye है हैं गया गयी गई रहा रही हुआ हुई हुए ہے ہیں گیا گئی رہا رہی ہوا ہوئی ہوئے".split())
_DO = frozenset("karo kar karein karen kijiye kijie karna do de dijiye dijie करो कर करें कीजिए कीजिये करना दो दे दीजिए दीजिये کرو کر کریں کیجیے کیجئے کرنا دو دے دیجیے دیجئے".split())
_ASKS = re.compile(r"(?:what|how|why|is|will|weather)\b")
_CITY = re.compile(r"(.{2,30}?) (?:ka|ke|mein|me|का|के|में|کا|کے|میں) (?:(aaj|आज|آج|kal|कल|کل) )?(?:ka |का |کا )?(?:mausam|mosam|weather|मौसम|موسم) (?:(?:kaisa|kesa|कैसा|کیسا)|(?:kya|क्या|کیا))(?: (?:hai|है|ہے|rahega|hoga|रहेगा|होगा|رہے گا|ہوگا|ہو گا))?")
_LIVE = re.compile(r"(?:^|(?<=\s))(?:main|mein|me|hum|ham|rehta|rehti|rahta|rahti|rehte|hoon|hun|hu|hain|hai|se|mera|meri|shehar|sheher|shahar|city|मैं|में|हम|रहता|रहती|रहते|हूँ|हूं|हैं|है|से|मेरा|शहर|میں|ہم|رہتا|رہتی|رہتے|ہوں|ہیں|ہے|سے|میرا|شہر)(?=\s|$)", re.I)


def _bare(text: str) -> str:
    text = re.sub(r"[.,!?;:।۔؟،!…\"'%٪]+", " ", text.lower().replace("ي", "ی").replace("ك", "ک").replace("\u200c", " "))
    for a, b in (("ज़", "ज़"), ("ढ़", "ढ़"), ("ड़", "ड़"), ("क़", "क़"), ("ख़", "ख़"), ("फ़", "फ़")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


_TABLE = {_bare(w.replace("_", " ")).replace(" ", "_"): kind for w, kind in _WORDS.items()}


def order(message: str) -> tuple:
    """(the order in English, "Hindi" or "Urdu" or "" for Latin letters), or ("", "") when it isn't one of these"""
    text = _bare(message)
    if not 5 < len(text) < 90:
        return "", ""
    letters = languages.alphabet(text)
    if letters not in ("LATIN", "DEVANAGARI", "ARABIC") or letters == "LATIN" and not _HINDI.search(text):
        return "", ""
    tongue = {"DEVANAGARI": "Hindi", "ARABIC": "Urdu"}.get(letters, "")
    m = _CITY.fullmatch(text)
    if m and not any(w in _TABLE for w in m[1].split()) and len(m[1].split()) < 4:
        name = message[message.lower().find(m[1]):][:len(m[1])] if m[1] in message.lower() else m[1]
        tomorrow = m[2] in ("kal", "कल", "کل") or re.search(r"rahega|hoga|रहेगा|होगा|گا$", text) and not m[2]
        return f"weather in {name}" + (" tomorrow" if tomorrow else ""), tongue
    for pair in _PAIRS:
        text = re.sub(rf"(?<!\S){_bare(pair.replace('_', ' '))}(?!\S)", _bare(pair.replace("_", " ")).replace(" ", "_"), text)
    kinds = []
    for word in text.split():
        kind = str(int(word)) if word.isdecimal() else _NUMBERS.get(word, _TABLE.get(word))
        if kind is None:
            return "", ""
        if kind:
            kinds.append(kind)
    said = " ".join(kinds)
    for pattern, english in _ORDERS:
        m = pattern.fullmatch(said)
        if m:
            if not _ASKS.match(english) and not _DO & set(text.split()) and _IS_SO & set(text.split()):
                return "", ""
            return english.format(next((g for g in m.groups() if g), "")), tongue
    return "", ""


def place(text: str) -> str:
    """'main Lahore mein rehta hoon' -> 'Lahore'"""
    return re.sub(r"\s+", " ", _LIVE.sub(" ", text)).strip()


_ORDINALS = {word: i for i, words in enumerate(("pehla pehli pahla pahli pehle ek पहला पहली एक پہلا پہلی ایک", "doosra doosri dusra dusri do दूसरा दूसरी दो دوسرا دوسری دو", "teesra teesri tisra tisri teen तीसरा तीसरी तीन تیسرا تیسری تین",
                                                "chautha chauthi char chaar चौथा चौथी चार چوتھا چوتھی چار", "paanchva paanchvi panchwa panchwi paanch पाँचवाँ पाँचवीं पांचवां पांचवी पाँच पांच پانچواں پانچویں پانچ",
                                                "chhatha chhati chhathi chhe chhah छठा छठी छह छः چھٹا چھٹی چھ"), 1) for word in words.split()}
_AROUND = re.compile(r"(?:^|(?<=\s))(?:wal[aei]|kholo|khol|number|nambar|file|do|वाला|वाली|वाले|खोलो|खोल|नंबर|फाइल|फ़ाइल|दो|والا|والی|والے|کھولو|کھول|نمبر|فائل|دو|please|haan|हाँ|ہاں)(?=\s|$)", re.I)


def number(text: str) -> str:
    """'doosri wali kholo' -> '2', '' when it is no choice"""
    word = _bare(text)
    rest = word if word in _ORDINALS else re.sub(r"\s+", " ", _AROUND.sub(" ", word)).strip()
    known = {_bare(w): i for w, i in _ORDINALS.items()}.get(rest)
    return str(known) if known else ""
