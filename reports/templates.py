"""Deterministic template text (no model), the fallback that guarantees a report is always produced.

Templates emit the same ``{{fact:ID}}`` placeholders the model is asked to use and pass through the same validator.
Hindi and Gujarati text below is MACHINE-GENERATED and NOT yet reviewed by a native speaker; reports in those
languages carry a visible banner (``reports.lang.REVIEW_NOTES``) until reviewed.
"""

from __future__ import annotations

from reports import lang as L
from reports.facts import FactTable
from reports.plan import Plan, SectionPlan


def _p(fid: str) -> str:
    return "{{fact:%s}}" % fid


def _join(parts: list[str]) -> str:
    return " ".join(x for x in parts if x)


# ------------------------------------------------------------------------------------------------ monthly (en)
def _monthly_executive(v: FactTable) -> str:
    parts = []
    if "records_processed" in v:
        s = f"For {_p('period_label')} the screening covered {_p('records_processed')} collection records"
        if "societies_active" in v:
            s += f" from {_p('societies_active')} active societies"
        parts.append(s + ".")
    else:
        parts.append(f"This report covers {_p('period_label')}.")
    if v.value("period_mode") == "calibration":
        parts.append("This period was calibration-only because the history is not yet long enough for record-level screening.")
    if "cases_total_count" in v:
        parts.append(f"The screening opened {_p('cases_total_count')} review case(s): {_p('cases_resample_count')} at resample "
                     f"priority, {_p('cases_review_count')} at review priority and {_p('cases_monitor_count')} at monitor "
                     f"priority; {_p('cases_open_items_count')} are not yet closed.")
    elif "farmer_alerts_count" in v and "alerts_open_items_count" in v:
        parts.append(f"The screening raised {_p('farmer_alerts_count')} farmer-level alerts, {_p('alerts_severity_review_count')} "
                     f"at review severity; {_p('alerts_open_items_count')} are not yet resolved.")
    pat = sum(int(v.value(f"pattern_{n}_count", 0)) for n in ("route_cluster", "common_mode_shift", "facility_cluster"))
    if pat > 0:
        parts.append(f"Shared patterns ({_p('pattern_route_cluster_count')} route cluster(s), "
                     f"{_p('pattern_common_mode_shift_count')} common-mode shift(s)) are described below.")
    if int(v.value("drift_flagged_count", 0)) > 0:
        parts.append(f"Analyser series with a possible calibration drift that should be checked: {_p('drift_flagged_count')}.")
    parts.append("These are screening signals, not proof: each of them asks for a re-test or controlled resample before any "
                 "conclusion is drawn.")
    return _join(parts)


def _monthly_patterns(v: FactTable) -> str:
    return (f"{_p('pattern_route_cluster_count')} route cluster(s), {_p('pattern_common_mode_shift_count')} common-mode "
            f"shift(s) and {_p('pattern_facility_cluster_count')} facility cluster(s) were reported. A route cluster means "
            "several societies on the same vehicle moved in the same direction on the same shift; a common-mode shift means the "
            "typical society at a facility moved together. Both can reflect transport, sampling, instrument or feed "
            "conditions as well as other causes. They are shared patterns listed for follow-up, not proof of any cause.")


def _monthly_drift(v: FactTable) -> str:
    return (f"{_p('drift_flagged_count')} of {_p('drift_series_count')} analyser series show a possible calibration drift "
            "against the plant reference. The estimated bias is in the table; a flag means the analyser's calibration should "
            "be checked, not that the analyser or any society is at fault.")


def _monthly_actions(v: FactTable) -> str:
    parts = []
    if "cases_status_open_count" in v:
        parts.append(f"Case status: {_p('cases_status_open_count')} open, {_p('cases_status_under_review_count')} under "
                     f"review, {_p('cases_status_resample_requested_count')} with a resample requested, "
                     f"{_p('cases_status_lab_pending_count')} waiting for laboratory results, "
                     f"{_p('cases_status_confirmed_count')} confirmed through a controlled process and "
                     f"{_p('cases_status_dismissed_count')} dismissed.")
    elif "alerts_status_open_count" in v:
        parts.append(f"Alert status: {_p('alerts_status_open_count')} open, {_p('alerts_status_acknowledged_count')} "
                     f"acknowledged, {_p('alerts_status_retest_pending_count')} waiting for a re-test, "
                     f"{_p('alerts_status_lab_pending_count')} waiting for laboratory results and "
                     f"{_p('alerts_status_resolved_count')} resolved.")
    if "lab_results_count" in v:
        parts.append(f"{_p('lab_results_count')} laboratory results were received: {_p('lab_within_limits_count')} within "
                     f"limits, {_p('lab_outside_limits_count')} outside limits and {_p('lab_inconclusive_count')} inconclusive.")
    parts.append("Laboratory results, not screening signals, are what confirm or clear a case.")
    return _join(parts)


def _monthly_open(v: FactTable) -> str:
    n = "cases_open_items_count" if "cases_open_items_count" in v else "alerts_open_items_count"
    thing = "case" if n.startswith("cases") else "alert"
    parts = [f"{_p(n)} {thing}(s) remain open.",
             "Next steps: complete the controlled resamples and laboratory checks, record each disposition, and re-check "
             "analyser calibration where a drift flag was raised."]
    return _join(parts)


# ------------------------------------------------------------------------------------------------ case (en)
def _case_summary(v: FactTable, p: str, lang: str = "en") -> str:
    g = lambda k: f"{p}_{k}" in v  # noqa: E731
    if v.alerts:  # alert subject
        parts = [f"Farmer {_p(p + '_farmer_id')}"]
        parts[0] += f" of society {_p(p + '_society_id')}" if g("society_id") else ""
        parts[0] += f" was flagged for {_p(p + '_date')}"
        if g("action") and g("severity"):  # DCS API alert: "action" holds the alert kind
            parts[0] += f"; alert kind: {_p(p + '_action')}"
        elif g("action"):
            parts[0] += f"; the recommended action is {_p(p + '_action')}"
        parts[0] += "."
        if g("severity"):
            parts.append(f"Severity: {_p(p + '_severity')}; status: {_p(p + '_status')}.")
        if g("resolution"):
            parts.append(f"Recorded resolution category: {_p(p + '_resolution')}.")
        if g("reason_codes"):  # fixed per-language wording per code; engine/DB free text is never rendered
            parts.append(L.reason_sentence(v.value(p + "_reason_codes"), lang))
        parts.append("This is a screening signal, not proof of any cause: a re-test or laboratory check is needed before "
                     "any conclusion.")
        return _join(parts)
    s = f"Case {_p(p + '_case_id')}"
    if g("priority"):
        s += f" is a {_p(p + '_priority')}-priority screening case"
    if g("category"):
        s += f" in category {_p(p + '_category')}"
    if g("society_name"):
        s += f" for society {_p(p + '_society_name')}"
        if g("society_code"):
            s += f" (code {_p(p + '_society_code')})"
    if g("facility"):
        s += f" at facility {_p(p + '_facility')}"
    if g("date"):
        s += f", screened on {_p(p + '_date')}"
        if g("shift"):
            s += f" ({_p(p + '_shift')} shift)"
    parts = [s + "."]
    if g("pattern_type"):
        t = f"It is a shared pattern of type {_p(p + '_pattern_type')}"
        if g("societies_affected"):
            t += f" affecting {_p(p + '_societies_affected')} societies"
        if g("pct_flagged"):
            t += f" ({_p(p + '_pct_flagged')}% of active societies)"
        if g("vehicle"):
            t += f" on vehicle {_p(p + '_vehicle')}"
        parts.append(t + ".")
    if g("status"):
        parts.append(f"Its status is {_p(p + '_status')}.")
    parts.append("This is a screening signal, not proof of any cause: the category is a neutral label and a controlled "
                 "resample or laboratory check is needed before any conclusion.")
    return _join(parts)


def _case_follow_up(v: FactTable, p: str) -> str:
    parts = []
    if f"{p}_next_step" in v:
        parts.append(f"Recommended next step: {_p(p + '_next_step')}")
    if f"{p}_disposition" in v:
        parts.append(f"Recorded disposition: {_p(p + '_disposition')}.")
    if f"{p}_confirmation_reference" in v:
        parts.append(f"Confirmation reference: {_p(p + '_confirmation_reference')}.")
    for lp in v.links.get(p, []):
        if f"{lp}_outcome" in v:
            test = f"{_p(lp + '_test')} " if f"{lp}_test" in v else ""
            parts.append(f"Laboratory {test}(sample {_p(lp + '_sample_id')}): {_p(lp + '_outcome')}.")
    if not parts:
        parts.append("No follow-up has been recorded yet.")
    return _join(parts)


# ------------------------------------------------------------------------------------------------ farmer notice
def _farmer(v: FactTable, p: str, lang: str) -> str:
    lab = v.value(f"{p}_action") == "send lab sample"
    sid = f"{p}_society_id" in v
    if lang == "en":
        t = (f"Dear {{{{slot:farmer_name}}}}, routine checks on the milk delivered on {_p(p + '_date')} "
             f"(farmer ID {_p(p + '_farmer_id')}{', society ' + _p(p + '_society_id') if sid else ''}) showed readings that "
             "differ from your usual pattern. This is only a screening signal, not proof of any problem, and it is not a "
             "judgement about you. To be sure, we request a re-test of your milk at the next collection"
             + (", which may include a laboratory check of a sample" if lab else "")
             + ". The re-test result will decide the next step. Milk readings can vary for ordinary reasons such as feed, "
               "weather or the analyser. If you have any questions, please contact {{slot:contact}}.")
    elif lang == "hi":
        t = (f"प्रिय {{{{slot:farmer_name}}}}, {_p(p + '_date')} को आपके द्वारा दिए गए दूध की नियमित जाँच में रीडिंग आपके "
             f"सामान्य पैटर्न से अलग मिली (किसान आईडी {_p(p + '_farmer_id')}{', समिति ' + _p(p + '_society_id') if sid else ''})। "
             "यह केवल स्क्रीनिंग संकेत है, प्रमाण नहीं, और यह आपके बारे में कोई निर्णय नहीं है। सुनिश्चित करने के लिए हम अगले "
             "संग्रहण पर आपके दूध का दोबारा परीक्षण (री-टेस्ट) करने का अनुरोध करते हैं"
             + (", जिसमें नमूने की प्रयोगशाला जाँच भी शामिल हो सकती है" if lab else "")
             + "। री-टेस्ट के परिणाम से ही आगे का निर्णय होगा। चारा, मौसम या मशीन जैसे सामान्य कारणों से भी दूध की रीडिंग बदल सकती है। "
               "कोई प्रश्न हो तो कृपया {{slot:contact}} से संपर्क करें।")
    else:
        t = (f"પ્રિય {{{{slot:farmer_name}}}}, {_p(p + '_date')} ના રોજ તમે આપેલા દૂધની નિયમિત તપાસમાં રીડિંગ તમારા સામાન્ય "
             f"પેટર્નથી અલગ જોવા મળ્યું (ખેડૂત આઈડી {_p(p + '_farmer_id')}{', મંડળી ' + _p(p + '_society_id') if sid else ''}). "
             "આ માત્ર સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી, અને તમારા વિશે કોઈ નિર્ણય નથી. ખાતરી કરવા માટે અમે આગામી સંગ્રહ વખતે તમારા "
             "દૂધનું ફરીથી પરીક્ષણ (રી-ટેસ્ટ) કરવા વિનંતી કરીએ છીએ"
             + (", જેમાં નમૂનાની પ્રયોગશાળા તપાસ પણ સામેલ હોઈ શકે છે" if lab else "")
             + ". રી-ટેસ્ટના પરિણામથી જ આગળનો નિર્ણય લેવાશે. ખોરાક, હવામાન કે મશીન જેવા સામાન્ય કારણોસર પણ દૂધની રીડિંગ બદલાઈ શકે છે. "
               "કોઈ પ્રશ્ન હોય તો કૃપા કરીને {{slot:contact}} નો સંપર્ક કરો.")
    return t


# ------------------------------------------------------------------------------------------------ manager update
def _manager(v: FactTable, lang: str) -> str:
    cases = "cases_total_count" in v
    if lang == "en":
        if cases:
            return (f"{_p('period_label')} union quality update: {_p('cases_total_count')} screening case(s) "
                    f"({_p('cases_resample_count')} at resample priority); {_p('cases_open_items_count')} not yet closed. "
                    "Screening signals, not proof: re-tests and lab checks decide. Full report from the QA team.")
        return (f"{_p('period_label')} union quality update: {_p('farmer_alerts_count')} farmer alerts "
                f"({_p('alerts_severity_review_count')} at review severity); {_p('alerts_open_items_count')} not yet resolved. "
                "Screening signals, not proof: re-tests and lab checks decide. Full report from the QA team.")
    if lang == "hi":
        if cases:
            return (f"{_p('period_label')} संघ गुणवत्ता अपडेट: {_p('cases_total_count')} स्क्रीनिंग केस "
                    f"({_p('cases_resample_count')} पुनः-नमूना प्राथमिकता वाले); {_p('cases_open_items_count')} अभी बंद नहीं हुए। "
                    "ये स्क्रीनिंग संकेत हैं, प्रमाण नहीं; निर्णय री-टेस्ट और प्रयोगशाला जाँच से होगा। पूरी रिपोर्ट गुणवत्ता टीम से लें।")
        return (f"{_p('period_label')} संघ गुणवत्ता अपडेट: {_p('farmer_alerts_count')} किसान अलर्ट "
                f"({_p('alerts_severity_review_count')} समीक्षा स्तर के); {_p('alerts_open_items_count')} अभी हल नहीं हुए। "
                "ये स्क्रीनिंग संकेत हैं, प्रमाण नहीं; निर्णय री-टेस्ट और प्रयोगशाला जाँच से होगा। पूरी रिपोर्ट गुणवत्ता टीम से लें।")
    if cases:
        return (f"{_p('period_label')} સંઘ ગુણવત્તા અપડેટ: {_p('cases_total_count')} સ્ક્રીનિંગ કેસ "
                f"({_p('cases_resample_count')} ફરી-નમૂના અગ્રતાવાળા); {_p('cases_open_items_count')} હજુ બંધ થયા નથી. "
                "આ સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી; નિર્ણય રી-ટેસ્ટ અને પ્રયોગશાળા તપાસથી થશે. સંપૂર્ણ અહેવાલ ગુણવત્તા ટીમ પાસેથી મેળવો.")
    return (f"{_p('period_label')} સંઘ ગુણવત્તા અપડેટ: {_p('farmer_alerts_count')} ખેડૂત એલર્ટ "
            f"({_p('alerts_severity_review_count')} સમીક્ષા સ્તરના); {_p('alerts_open_items_count')} હજુ ઉકેલાયા નથી. "
            "આ સ્ક્રીનિંગ સંકેત છે, પુરાવો નથી; નિર્ણય રી-ટેસ્ટ અને પ્રયોગશાળા તપાસથી થશે. સંપૂર્ણ અહેવાલ ગુણવત્તા ટીમ પાસેથી મેળવો.")


# ------------------------------------------------------------------------------------------------ dispatch
def template_sections(plan: Plan) -> dict[str, str]:
    """Deterministic text for every ``llm`` section of ``plan`` (placeholders, not yet substituted)."""
    v, out = plan.view, {}
    for sec in plan.llm_sections:
        out[sec.key] = _section_text(plan, sec, v)
    return out


def _section_text(plan: Plan, sec: SectionPlan, v: FactTable) -> str:
    if plan.report_type == "monthly":
        return {"executive_summary": _monthly_executive, "patterns": _monthly_patterns, "analyser_drift": _monthly_drift,
                "actions_taken": _monthly_actions, "open_items": _monthly_open}[sec.key](v)
    if plan.report_type == "case":
        p = plan.subject
        return _case_summary(v, p, plan.lang) if sec.key == "summary" else _case_follow_up(v, p)
    if plan.report_type == "farmer":
        return _farmer(v, plan.subject, plan.lang)
    return _manager(v, plan.lang)
