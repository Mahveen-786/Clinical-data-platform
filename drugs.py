"""Generic ingredient names from free-text drug descriptions (rule based)."""
import re

# Product names that carry no ingredient in the text. Extend for new data.
BRANDS = {
    "camila": "norethindrone", "errin": "norethindrone", "jolivette": "norethindrone",
    "kyleena": "levonorgestrel", "liletta": "levonorgestrel", "mirena": "levonorgestrel",
    "levora": "ethinyl estradiol / levonorgestrel",
    "seasonique": "ethinyl estradiol / levonorgestrel",
    "natazia": "dienogest / estradiol valerate",
    "nuvaring": "ethinyl estradiol / etonogestrel",
    "yaz": "drospirenone / ethinyl estradiol",
    "trinessa": "ethinyl estradiol / norgestimate",
    "ortho tri-cyclen": "ethinyl estradiol / norgestimate",
    "estrostep fe": "ethinyl estradiol / norethindrone",
    "norinyl": "mestranol / norethindrone",
    "verzenio": "abemaciclib", "nicotine transdermal patch": "nicotine", "nda020503": "albuterol",
}
SALTS = r"\b(hydrochloride|hydrocholoride|hydrobromide|bitartrate|succinate|maleate|monohydrate|sulfate|potassium|sodium(?! chloride))\b"


def generic_name(description):
    text = re.sub(r"\[.*?\]", "", description.lower())
    bare = text.strip()
    if bare in BRANDS:
        return BRANDS[bare]
    brackets = re.search(r"\(([a-z ]+)\)\s*$", text)  # "pulmozyme (dornase alfa)"
    if brackets:
        text = brackets.group(1)
    text = re.sub(r"^\s*nda\d+\s+", "", text)
    text = text.replace("abuse-deterrent", "")
    parts = []
    for part in re.split(r"\s+/\s+|(?<=[a-z]{4})/(?=[a-z]{4})", text.replace("vitamin b 12", "vitamin b12")):
        part = part.strip()
        part = re.sub(r"^[\d.]+\s*(ml|actuat|hr|day)\b\s*", "", part)
        part = re.split(r"\s+\d[\d.+/]*(?=\s|$)|\{", " " + part)[0]
        if part.strip() not in ("penicillin v potassium", "ferrous sulfate",
                                "levothyroxine sodium"):
            part = re.sub(SALTS, "", part)
        part = " ".join(part.split())
        parts.append(BRANDS.get(part, part))
    return " / ".join(sorted(set(filter(None, parts)))) or bare
