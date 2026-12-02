"""Verify the exact native JSON assets in a compiled QA APK."""
import argparse
import json
from pathlib import Path
import zipfile


def canonical_assets(html):
    return {
        "assets/fallback-guides.json": html.split("const PAGES=", 1)[1].split(";\nconst NAV=", 1)[0].encode("utf-8"),
        "assets/fallback-search-phrases.json": html.split("const SEARCH_PHRASES=", 1)[1].split(";\nlet normalizedSearchPhrases", 1)[0].encode("utf-8"),
    }


def verify(apk, source):
    expected = canonical_assets(source.read_text(encoding="utf-8"))
    with zipfile.ZipFile(apk) as archive:
        for name, data in expected.items():
            if archive.read(name) != data:
                raise ValueError(f"Native asset differs from the canonical web source: {name}")
    guides = json.loads(expected["assets/fallback-guides.json"])
    phrases = json.loads(expected["assets/fallback-search-phrases.json"])
    if len(guides) < 162:
        raise ValueError("Guide count regression")
    cpr = next(g for g in guides if g["id"] == "cpr")
    if len(cpr["stepsRu"]) != 5:
        raise ValueError("Unexpected canonical CPR step count")
    phrase_count = sum(len(texts) for ids, texts in phrases)
    if phrase_count < 194:
        raise ValueError("Search phrase count regression")
    return len(guides), phrase_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=Path("app/src/main/assets/index.html"))
    args = parser.parse_args()
    guides, phrases = verify(args.apk, args.source)
    Path("native-guide-count.txt").write_text(str(guides), encoding="utf-8")
    Path("native-phrase-count.txt").write_text(str(phrases), encoding="utf-8")
    print(f"PASS: {guides} guides and {phrases} search phrases match canonical data byte-for-byte")


if __name__ == "__main__":
    main()
