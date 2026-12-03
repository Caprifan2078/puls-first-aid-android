"""Verify the exact native JSON assets in a compiled QA APK."""
import argparse
import json
import re
from pathlib import Path
import zipfile


def extract_table(html, start, end):
    if html.count(start) != 1 or html.count(end) != 1:
        raise ValueError(f"Missing or ambiguous canonical boundary: {start}")
    before, _, tail = html.partition(start)
    raw, sep, _ = tail.partition(end)
    if not sep or not raw.strip():
        raise ValueError(f"Invalid canonical boundary order: {start}")
    return raw.encode("utf-8")


def canonical_assets(html):
    return {
        "assets/fallback-guides.json": extract_table(html, "const PAGES=", ";\nconst NAV="),
        "assets/fallback-search-phrases.json": extract_table(html, "const SEARCH_PHRASES=", ";\nlet normalizedSearchPhrases"),
    }


def validate_tables(expected):
    guides = json.loads(expected["assets/fallback-guides.json"])
    phrases = json.loads(expected["assets/fallback-search-phrases.json"])
    if not isinstance(guides, list) or len(guides) < 162:
        raise ValueError("Guide count regression")
    def nonblank(value):
        return isinstance(value, str) and bool(value.strip())
    def text_list(value):
        return isinstance(value, list) and bool(value) and all(nonblank(x) for x in value)
    ids = set()
    for guide in guides:
        if not isinstance(guide, dict):
            raise ValueError("Invalid guide row")
        ident = guide.get("id")
        if not isinstance(ident, str) or not re.fullmatch(r"[a-z0-9-]+", ident) or ident in ids:
            raise ValueError("Invalid or duplicate guide ID")
        ids.add(ident)
        if guide.get("level") not in ("critical", "urgent", "common"):
            raise ValueError(f"Invalid urgency: {ident}")
        if any(not nonblank(guide.get(k)) for k in ("ru", "en", "aliases", "avoidRu", "avoidEn", "category")):
            raise ValueError(f"Missing bilingual guide text or metadata: {ident}")
        ru, en = guide.get("stepsRu"), guide.get("stepsEn")
        if not text_list(ru) or not text_list(en) or len(ru) != len(en):
            raise ValueError(f"Invalid bilingual steps: {ident}")
        if ident == "cpr" and len(ru) != 5:
            raise ValueError("Unexpected canonical CPR step count")
    if "cpr" not in ids:
        raise ValueError("Missing canonical CPR guide")
    if not isinstance(phrases, list):
        raise ValueError("Invalid search phrase table")
    phrase_count = 0
    for row in phrases:
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError("Invalid search phrase group")
        targets, texts = row
        if (not text_list(targets) or len(set(targets)) != len(targets)
                or any(ident not in ids for ident in targets) or not text_list(texts)):
            raise ValueError("Invalid canonical search targets or text")
        phrase_count += len(texts)
    if phrase_count < 194:
        raise ValueError("Search phrase count regression")
    return len(guides), phrase_count


def verify(apk, source):
    web = source.read_bytes()
    expected = canonical_assets(web.decode("utf-8"))
    counts = validate_tables(expected)
    with zipfile.ZipFile(apk) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names):
            raise ValueError("Duplicate APK entries")
        for name, data in {"assets/index.html": web, **expected}.items():
            if archive.read(name) != data:
                raise ValueError(f"Packaged asset differs from the canonical web source: {name}")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=Path("app/src/main/assets/index.html"))
    args = parser.parse_args()
    guides, phrases = verify(args.apk, args.source)
    Path("native-guide-count.txt").write_text(str(guides), encoding="utf-8")
    Path("native-phrase-count.txt").write_text(str(phrases), encoding="utf-8")
    print(f"PASS: {guides} guides and {phrases} search phrases; unique APK entries and exact packaged web/native data")


if __name__ == "__main__":
    main()
