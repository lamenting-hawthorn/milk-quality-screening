"""Language data: caveat patterns, accusatory-language blocklists, section titles and disclaimers.

Hindi and Gujarati strings in this package are MACHINE-GENERATED and have NOT been reviewed by native speakers.
Every report in those languages says so (see ``REVIEW_NOTES``) and ``Report.review_status`` reflects it.
"""

from __future__ import annotations

import re
import unicodedata

LANGUAGES = ("en", "hi", "gu")

REVIEW_STATUS = {
    "en": "source",
    "hi": "machine_generated_needs_native_review",
    "gu": "machine_generated_needs_native_review",
}

REVIEW_NOTES = {
    "en": "",
    "hi": "यह पाठ मशीन द्वारा तैयार किया गया है और किसी मूल हिंदी भाषी द्वारा जाँचा नहीं गया है। उपयोग से पहले समीक्षा आवश्यक है। "
    "(Machine-generated Hindi text, not yet reviewed by a native speaker.)",
    "gu": "આ લખાણ મશીન દ્વારા તૈયાર કરાયું છે અને કોઈ મૂળ ગુજરાતી ભાષી દ્વારા તપાસાયું નથી. ઉપયોગ પહેલાં સમીક્ષા જરૂરી છે. "
    "(Machine-generated Gujarati text, not yet reviewed by a native speaker.)",
}

# Every pattern in a tuple must match (case-insensitive) somewhere in the model-written text. Alternatives are
# separate tuples: any one complete tuple satisfies the requirement. Configurable through GroundingConfig.
CAVEATS: dict[str, tuple[tuple[str, ...], ...]] = {
    "en": (("screening signal", "not proof"),),
    "hi": (("स्क्रीनिंग संकेत", "प्रमाण नहीं"),),
    "gu": (("સ્ક્રીનિંગ સંકેત", "પુરાવો નથી"),),
}

# Fixed, code-written sentence appended to every report (not model text, so not validated as model text).
DISCLAIMERS = {
    "en": "Screening signal, not proof: this report prioritises milk for a re-test or controlled resample. It does not "
    "identify an adulterant, establish intent, or prove wrongdoing, and must not be the sole basis for rejecting milk "
    "or penalising anyone.",
    "hi": "स्क्रीनिंग संकेत, प्रमाण नहीं: यह रिपोर्ट केवल यह तय करने में मदद करती है कि किस दूध का दोबारा परीक्षण या नियंत्रित नमूना "
    "लिया जाए। यह किसी मिलावट की पहचान नहीं करती, किसी के इरादे को सिद्ध नहीं करती, और दूध अस्वीकार करने या किसी को दंडित करने का "
    "एकमात्र आधार नहीं होनी चाहिए।",
    "gu": "સ્ક્રીનિંગ સંકેત, પુરાવો નથી: આ અહેવાલ ફક્ત નક્કી કરવામાં મદદ કરે છે કે કયા દૂધનું ફરીથી પરીક્ષણ અથવા નિયંત્રિત નમૂનો લેવો. "
    "તે કોઈ ભેળસેળની ઓળખ કરતો નથી, કોઈના ઇરાદાને સાબિત કરતો નથી, અને દૂધ નકારવા કે કોઈને સજા કરવાનો એકમાત્ર આધાર ન હોવો જોઈએ.",
}

# Farmer-facing documents use this shorter wording: the standard disclaimer above names adulterants, rejection and
# penalties, which a farmer-facing text must not do (the same blocklist is applied to it in the tests).
FARMER_DISCLAIMERS = {
    "en": "This is a screening signal, not proof. A re-test will be done before any decision is made.",
    "hi": "यह स्क्रीनिंग संकेत है, प्रमाण नहीं। कोई भी निर्णय लेने से पहले दोबारा परीक्षण किया जाएगा।",
    "gu": "આ સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી. કોઈ પણ નિર્ણય લેતા પહેલાં ફરીથી પરીક્ષણ કરવામાં આવશે.",
}

# Words that must never appear in model-written text. Farmer-facing text uses the full list; other report types use
# the ACCUSATION subset (the full list also contains neutral technical words such as "adulterant" that internal
# readers legitimately see in the code-written disclaimer). English terms match at a word start (so "cheat" also
# catches "cheating"); Indic terms match as substrings because Indic scripts have no word-boundary regex support.
ACCUSATION_TERMS: dict[str, tuple[str, ...]] = {
    "en": ("fraud", "cheat", "guilt", "culprit", "criminal", "crime", "theft", "thief", "steal", "stole", "dishonest",
           "liar", "lying", "scam", "blame", "accus", "offender", "misconduct", "wrongdoing", "fake", "tamper",
           "swindl", "forged", "forgery", "forging", "deliberate", "intentional", "adulterator", "knowingly", "willful",
           "wilful", "conspir", "racket", "bribe", "corrupt", "embezzl", "sabotag", "deceiv", "deceit", "decepti",
           "crook", "illicit", "unlawful", "rogue", "con artist", "caught red", "caught out"),
    "hi": ("धोखा", "धोखाधड़ी", "चोरी", "चोर", "दोषी", "अपराध", "बेईमान", "झूठ", "जालसाज", "आरोप", "ठग", "कसूरवार", "फ्रॉड", "चीटिंग", "छेड़छाड़", "जानबूझ", "जानबुझ", "भ्रष्ट", "रिश्वत", "साजिश", "नकली"),
    "gu": ("છેતરપિંડી", "ઠગાઈ", "ચોરી", "ચોર", "દોષી", "ગુનો", "ગુનેગાર", "બેઈમાન", "જૂઠ", "આરોપ", "ઠગ", "વાંક", "ફ્રોડ", "ચીટિંગ", "છેડછાડ", "જાણીજોઈને", "ભ્રષ્ટ", "લાંચ", "કાવતરું", "નકલી"),
}
FARMER_EXTRA_TERMS: dict[str, tuple[str, ...]] = {
    "en": ("adulterat", "water added", "added water", "penalt", "punish", "fined", "reject", "banned", "suspend",
           "illegal", "violation", "contaminat", "poison"),
    "hi": ("मिलावट", "सजा", "दंड", "जुर्माना", "अस्वीकार", "प्रतिबंध", "अवैध", "ज़हर", "जहर"),
    "gu": ("ભેળસેળ", "સજા", "દંડ", "અસ્વીકાર", "પ્રતિબંધ", "ગેરકાયદે", "ઝેર"),
}

# Spelled-out numbers the model could use to sneak a figure past the digit check. Token-equality match.
NUMBER_WORDS: dict[str, tuple[str, ...]] = {
    "en": ("zero", "one", "single", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
           "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty",
           "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "hundreds", "thousand",
           "thousands", "lakh", "lakhs", "crore", "crores", "million", "millions", "billion", "dozen", "dozens",
           "once", "twice", "thrice", "double", "triple", "half", "quarter", "first", "second", "third", "fourth",
           "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth", "nil", "nought", "pair"),
    # Hindi and Gujarati numeral words: MACHINE-GENERATED list, needs native-speaker review (see REVIEW_NOTES).
    "hi": ("शून्य", "एक", "दो", "तीन", "चार", "पाँच", "पांच", "छह", "छः", "छे", "सात", "आठ", "नौ", "दस", "ग्यारह", "बारह",
           "तेरह", "चौदह", "पंद्रह", "पन्द्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस", "बीस", "तीस", "चालीस", "पचास", "साठ",
           "सत्तर", "अस्सी", "नब्बे", "सौ", "हज़ार", "हजार", "लाख", "करोड़", "करोड", "दर्जन", "पहला", "पहली", "दूसरा",
           "दूसरी", "तीसरा", "तीसरी", "चौथा", "चौथी"),
    "gu": ("શૂન્ય", "એક", "બે", "ત્રણ", "ચાર", "પાંચ", "છ", "સાત", "આઠ", "નવ", "દસ", "અગિયાર", "બાર", "તેર", "ચૌદ",
           "પંદર", "સોળ", "સત્તર", "અઢાર", "ઓગણીસ", "વીસ", "ત્રીસ", "ચાળીસ", "પચાસ", "સાઠ", "સિત્તેર", "એંસી", "નેવું",
           "સો", "હજાર", "લાખ", "કરોડ", "ડઝન", "પહેલું", "પહેલો", "પહેલી", "બીજું", "બીજો", "ત્રીજું", "ત્રીજો", "ચોથું"),
}

# Controlled reason codes (``farmer_screening.alerts``) -> fixed, code-written wording per language. Engine/DB "reason"
# sentences are never rendered; only these strings are. hi/gu are MACHINE-GENERATED and need native review.
REASON_LEAD = {"en": "Screening reasons (fixed wording):", "hi": "स्क्रीनिंग के कारण (निश्चित शब्दावली):",
               "gu": "સ્ક્રીનિંગના કારણો (નિશ્ચિત શબ્દરચના):"}
REASON_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "LOW_FAT_AND_SNF": "fat and SNF were both lower than this farmer's usual",
        "LOW_FAT_SNF_NOT_LOW": "fat was lower than this farmer's usual while SNF was not",
        "LOW_SNF": "SNF was lower than this farmer's usual",
        "LOW_CLR": "CLR was lower than usual",
        "VOLUME_UP": "volume was higher than usual",
        "COMBINED_PATTERN": "the combined pattern of readings was unusual for this farmer",
        "PERSISTENT": "the pattern has repeated over several days",
        "COLD_START": "there is limited history for this farmer",
        "SOCIETY_SHIFT_ACTIVE": "a society-wide shift was also active",
    },
    "hi": {
        "LOW_FAT_AND_SNF": "फैट और एसएनएफ दोनों इस किसान के सामान्य स्तर से कम थे",
        "LOW_FAT_SNF_NOT_LOW": "फैट इस किसान के सामान्य स्तर से कम था जबकि एसएनएफ कम नहीं था",
        "LOW_SNF": "एसएनएफ इस किसान के सामान्य स्तर से कम था",
        "LOW_CLR": "सीएलआर सामान्य से कम था",
        "VOLUME_UP": "मात्रा सामान्य से अधिक थी",
        "COMBINED_PATTERN": "रीडिंग का संयुक्त पैटर्न इस किसान के लिए असामान्य था",
        "PERSISTENT": "यह पैटर्न कई दिनों से दोहराया गया है",
        "COLD_START": "इस किसान का पिछला रिकॉर्ड सीमित है",
        "SOCIETY_SHIFT_ACTIVE": "समिति-व्यापी बदलाव भी सक्रिय था",
    },
    "gu": {
        "LOW_FAT_AND_SNF": "ફેટ અને એસએનએફ બંને આ ખેડૂતના સામાન્ય સ્તર કરતાં ઓછા હતા",
        "LOW_FAT_SNF_NOT_LOW": "ફેટ આ ખેડૂતના સામાન્ય સ્તર કરતાં ઓછું હતું જ્યારે એસએનએફ ઓછું ન હતું",
        "LOW_SNF": "એસએનએફ આ ખેડૂતના સામાન્ય સ્તર કરતાં ઓછું હતું",
        "LOW_CLR": "સીએલઆર સામાન્ય કરતાં ઓછું હતું",
        "VOLUME_UP": "જથ્થો સામાન્ય કરતાં વધુ હતો",
        "COMBINED_PATTERN": "રીડિંગની સંયુક્ત પેટર્ન આ ખેડૂત માટે અસામાન્ય હતી",
        "PERSISTENT": "આ પેટર્ન કેટલાક દિવસોથી પુનરાવર્તિત થઈ છે",
        "COLD_START": "આ ખેડૂતનો અગાઉનો રેકોર્ડ મર્યાદિત છે",
        "SOCIETY_SHIFT_ACTIVE": "મંડળી-વ્યાપી ફેરફાર પણ સક્રિય હતો",
    },
}
REASON_CODES = tuple(REASON_TEXT["en"])


def reason_sentence(codes, lang: str) -> str:
    """Fixed-wording sentence for the known codes in ``codes`` (unknown codes are dropped, never echoed)."""
    table = REASON_TEXT.get(lang, REASON_TEXT["en"])
    parts = [table[c] for c in codes if c in table]
    return f"{REASON_LEAD.get(lang, REASON_LEAD['en'])} " + "; ".join(parts) + "." if parts else ""


_EN_ATOMS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
             "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
             "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "lakh", "crore", "million")


def is_number_word(token: str, words: set[str]) -> bool:
    """True if ``token`` (already normalised) is a number word or a run-together compound such as ``thirtyfive``."""
    if token in words:
        return True
    if token.isascii() and len(token) >= 6 and token.isalpha():
        i = 0
        atoms = 0
        while i < len(token):
            for a in sorted(_EN_ATOMS, key=len, reverse=True):
                if token.startswith(a, i):
                    i += len(a)
                    atoms += 1
                    break
            else:
                return False
        return atoms >= 2
    return False


_CONFUSABLES = str.maketrans({"а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ѕ": "s",
                               "ԁ": "d", "ɡ": "g", "ο": "o", "ν": "v", "α": "a", "ι": "i", "ı": "i", "т": "t", "к": "k", "м": "m", "н": "h", "в": "b"})


def strip_invisible(text: str) -> str:
    """Drop format characters (zero-width space/joiner, bidi marks, soft hyphen, ...) after NFKC folding."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text) if unicodedata.category(ch) != "Cf")


def norm(text: str) -> str:
    """Canonical form for matching: NFKC, invisible (Cf) characters removed, combining marks dropped after Latin
    letters (so ``che\u0301at`` equals ``cheat``) while Indic vowel signs are kept, common Cyrillic/Greek look-alikes
    folded to Latin, then casefolded."""
    t = strip_invisible(text).casefold().translate(_CONFUSABLES)
    out: list[str] = []
    latin = False
    for ch in unicodedata.normalize("NFD", t):
        if unicodedata.category(ch) == "Mn" and latin:
            continue
        out.append(ch)
        latin = ord(ch) < 0x250 and ch.isalpha()
    return unicodedata.normalize("NFC", "".join(out)).casefold().translate(_CONFUSABLES)


# A bare domain or host/path such as ``evil.com/x`` (no scheme) is a link as far as a reader is concerned.
_TLDS = ("com|net|org|in|co|io|gov|edu|info|biz|me|app|dev|xyz|online|site|top|club|ru|cn|uk|us|ly|to|cc|tk|ml|ga|cf|gq|"
         "link|click|shop|store|tech|live|ai|pro|cloud|page|ws|su")
BARE_DOMAIN_RE = re.compile(r"(?<![\w@])(?:[a-z0-9-]+\.)+(?:" + _TLDS + r")\b(?:/\S*)?", re.IGNORECASE)
