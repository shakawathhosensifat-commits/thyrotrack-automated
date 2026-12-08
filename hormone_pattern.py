import math

REFERENCE = {"TSH": {"low": 0.4, "high": 4.8, "unit": "uIU/mL"},
             "FT4": {"low": 0.8, "high": 1.9, "unit": "ng/dL"}}
REFERENCE_URLS = ["https://medlineplus.gov/ency/article/003684.htm", "https://medlineplus.gov/ency/article/003517.htm"]

def hormone_pattern(tsh, ft4, ml_class=None):
    result = {"label": "Not evaluated", "detail": "Both numerical model outputs are required.",
              "agreement": "Not comparable", "reference_ranges": REFERENCE,
              "reference_sources": REFERENCE_URLS, "units_verified": False,
              "research_only": True}
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0 for v in (tsh, ft4)):
        return result
    def level(v, r):
        return "Low" if v < r["low"] else "High" if v > r["high"] else "Within range"
    t, f = level(tsh, REFERENCE["TSH"]), level(ft4, REFERENCE["FT4"])
    result.update(tsh_range=t, ft4_range=f)
    patterns = {
        ("Within range", "Within range"): ("Normal-range pattern", "Both predicted values are within the illustrative intervals.", "Normal-like"),
        ("High", "Low"): ("Hypothyroid-like pattern", "High predicted TSH and low predicted FT4 (overt primary hypothyroid-like pattern).", "Hypothyroid-like"),
        ("High", "Within range"): ("Hypothyroid-like pattern", "High predicted TSH with in-range FT4 (subclinical hypothyroid-like pattern).", "Hypothyroid-like"),
        ("Low", "High"): ("Hyperthyroid-like pattern", "Low predicted TSH and high predicted FT4 (overt hyperthyroid-like pattern).", "Hyperthyroid-like"),
        ("Low", "Within range"): ("Hyperthyroid-like pattern", "Low predicted TSH with in-range FT4 (subclinical hyperthyroid-like pattern).", "Hyperthyroid-like")}
    label, detail, comparable = patterns.get((t, f), ("Indeterminate pattern", "Discordant hormone pattern; these rules cannot assign a three-class label.", None))
    result.update(label=label, detail=detail)
    if comparable and ml_class in ("Normal-like", "Hypothyroid-like", "Hyperthyroid-like"):
        result["agreement"] = "Agree" if comparable == ml_class else "Disagree"
    return result
