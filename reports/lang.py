"""Language data: caveat patterns, accusatory-language blocklists, section titles and disclaimers.

Hindi and Gujarati strings in this package are MACHINE-GENERATED and have NOT been reviewed by native speakers.
Every report in those languages says so (see ``REVIEW_NOTES``) and ``Report.review_status`` reflects it.
"""

from __future__ import annotations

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
           "liar", "lying", "scam", "blame", "accus", "offender", "misconduct", "wrongdoing", "fake", "tamper"),
    "hi": ("धोखा", "धोखाधड़ी", "चोरी", "चोर", "दोषी", "अपराध", "बेईमान", "झूठ", "जालसाज", "आरोप", "ठग", "कसूरवार", "फ्रॉड", "चीटिंग", "छेड़छाड़"),
    "gu": ("છેતરપિંડી", "ઠગાઈ", "ચોરી", "ચોર", "દોષી", "ગુનો", "ગુનેગાર", "બેઈમાન", "જૂઠ", "આરોપ", "ઠગ", "વાંક", "ફ્રોડ", "ચીટિંગ", "છેડછાડ"),
}
FARMER_EXTRA_TERMS: dict[str, tuple[str, ...]] = {
    "en": ("adulterat", "water added", "added water", "penalt", "punish", "fined", "reject", "banned", "suspend",
           "illegal", "violation", "contaminat", "poison"),
    "hi": ("मिलावट", "सजा", "दंड", "जुर्माना", "अस्वीकार", "प्रतिबंध", "अवैध", "ज़हर", "जहर"),
    "gu": ("ભેળસેળ", "સજા", "દંડ", "અસ્વીકાર", "પ્રતિબંધ", "ગેરકાયદે", "ઝેર"),
}

# Spelled-out numbers the model could use to sneak a figure past the digit check. Token-equality match.
NUMBER_WORDS: dict[str, tuple[str, ...]] = {
    "en": ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
           "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty",
           "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "dozen", "dozens",
           "twice", "thrice", "double", "triple", "half", "quarter"),
    "hi": ("दो", "तीन", "चार", "पाँच", "पांच", "छह", "छः", "सात", "आठ", "नौ", "दस", "बीस", "सौ", "हज़ार", "हजार"),
    "gu": ("બે", "ત્રણ", "ચાર", "પાંચ", "છ", "સાત", "આઠ", "નવ", "દસ", "વીસ", "સો", "હજાર"),
}


def norm(text: str) -> str:
    """NFC-normalise and casefold, so composed/decomposed Indic forms (e.g. ड़) compare equal."""
    return unicodedata.normalize("NFC", text).casefold()
