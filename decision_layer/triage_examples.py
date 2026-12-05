"""A tiny, author-written set of example messages for a text-triage smoke test (English, Hindi, Gujarati).

These are illustrative sentences written for this repository, with the category the author intended. They are NOT
a benchmark, were not reviewed by native speakers of every language, and say nothing about performance on real
secretary or farmer messages.
"""

from __future__ import annotations

# (language, category, text)
EXAMPLES: tuple[tuple[str, str, str], ...] = (
    ("en", "quality_complaint", "The fat percentage on my milk has been low for a week although my cows are fine."),
    ("en", "quality_complaint", "My morning milk was marked as sour and rejected. Please check the quality again."),
    ("en", "payment_dispute", "I have not received my payment for the last fortnight. Please check the amount."),
    ("en", "payment_dispute", "The rate per litre on my bill is lower than the notice board. Please explain the deduction."),
    ("en", "analyser_problem", "The milk analyser at our society shows wrong readings since Monday and needs calibration."),
    ("en", "analyser_problem", "The weighing scale display is flickering and the quantity looks wrong."),
    ("en", "adulteration_report", "I think someone is adding water to the milk at the collection point."),
    ("en", "adulteration_report", "A farmer was seen mixing urea into his can before it was tested."),
    ("en", "other", "What time will the collection van arrive tomorrow?"),
    ("en", "other", "Thank you for the training session last week."),
    ("hi", "quality_complaint", "मेरे दूध की गुणवत्ता कम बताई गई है, कृपया फैट दोबारा जांचें।"),
    ("hi", "quality_complaint", "आज सुबह का दूध खराब घोषित कर दिया गया, जबकि वह ताज़ा था।"),
    ("hi", "payment_dispute", "पिछले हफ्ते का भुगतान अभी तक नहीं मिला है, कृपया हिसाब देखें।"),
    ("hi", "payment_dispute", "बिल में दूध का भाव कम लगाया गया है और पैसे कट गए हैं।"),
    ("hi", "analyser_problem", "हमारी सोसाइटी की मशीन में रीडिंग गलत आ रही है, कैलिब्रेशन कराना होगा।"),
    ("hi", "analyser_problem", "तराजू का डिस्प्ले खराब है और मात्रा सही नहीं दिख रही।"),
    ("hi", "adulteration_report", "मुझे लगता है कोई दूध में पानी मिला रहा है, कृपया जांच करें।"),
    ("hi", "adulteration_report", "एक किसान के डिब्बे में यूरिया की मिलावट की शिकायत मिली है।"),
    ("hi", "other", "कल दूध गाड़ी कितने बजे आएगी?"),
    ("hi", "other", "पिछले सप्ताह की ट्रेनिंग के लिए धन्यवाद।"),
    ("gu", "quality_complaint", "મારા દૂધની ગુણવત્તા ઓછી બતાવી છે, કૃપા કરીને ફેટ ફરી તપાસો."),
    ("gu", "quality_complaint", "આજે સવારનું દૂધ ખાટું કહીને પાછું આપ્યું, કૃપા કરીને ફરી જુઓ."),
    ("gu", "payment_dispute", "ગયા અઠવાડિયાની ચુકવણી હજી સુધી મળી નથી, કૃપા કરીને હિસાબ તપાસો."),
    ("gu", "payment_dispute", "મારા બિલમાં દૂધનો ભાવ ઓછો લગાવ્યો છે અને પૈસા કપાયા છે."),
    ("gu", "analyser_problem", "અમારી મંડળીની મશીનમાં રીડિંગ ખોટું આવે છે, કેલિબ્રેશન કરાવવું પડશે."),
    ("gu", "analyser_problem", "કાંટાનું ડિસ્પ્લે બગડી ગયું છે અને જથ્થો ખોટો દેખાય છે."),
    ("gu", "adulteration_report", "મને લાગે છે કે કોઈ દૂધમાં પાણી ભેળવે છે, કૃપા કરીને તપાસ કરો."),
    ("gu", "adulteration_report", "એક ખેડૂતના કેનમાં યુરિયાની ભેળસેળની ફરિયાદ મળી છે."),
    ("gu", "other", "કાલે દૂધની ગાડી કેટલા વાગ્યે આવશે?"),
    ("gu", "other", "ગયા અઠવાડિયાની તાલીમ માટે આભાર."),
)
