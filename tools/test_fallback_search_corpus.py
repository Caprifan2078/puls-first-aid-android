"""Compile the native Java index and test the actual bilingual app corpus."""
import base64
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / "app/src/main/java/com/puls/firstaid/rebuild"


def b64(value):
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


class FallbackCorpusTest(unittest.TestCase):
    def test_exact_canonical_phrase_targets(self):
        html = (ROOT / "app/src/main/assets/index.html").read_text(encoding="utf-8")
        guides = json.loads(html.split("const PAGES=", 1)[1].split(";\nconst NAV=", 1)[0])
        phrases = json.loads(html.split("const SEARCH_PHRASES=", 1)[1].split(";\nlet normalizedSearchPhrases", 1)[0])
        known = {g["id"] for g in guides}
        self.assertEqual(len(known), len(guides))
        rows = ["\t".join(["G", g["id"], b64(g["ru"]), b64(g["en"]), b64(g["aliases"]), g["level"]]) for g in guides]
        for ids, texts in phrases:
            self.assertTrue(ids and texts)
            self.assertTrue(set(ids) <= known)
            rows.extend("\t".join(["P", ",".join(ids), b64(text)]) for text in texts)
        quick = json.loads(html.split("const SOS_ORDER=", 1)[1].split(";", 1)[0])
        quick += json.loads(html.split("const CHILD_FAST_IDS=", 1)[1].split(";", 1)[0])
        self.assertEqual(len(quick), len(set(quick)))
        self.assertTrue(set(quick) <= {g["id"] for g in guides if g["level"] == "critical"})
        rows.extend("\t".join(["Q", guide_id]) for guide_id in quick)
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            fixture = folder / "corpus.tsv"
            fixture.write_text("\n".join(rows) + "\n", encoding="utf-8")
            subprocess.run(["javac", "-encoding", "UTF-8", "-d", d, str(JAVA / "FallbackGuideIndex.java"), str(ROOT / "tools/FallbackGuideCorpusTest.java")], check=True)
            subprocess.run(["java", "-cp", d, "com.puls.firstaid.rebuild.FallbackGuideCorpusTest", str(fixture)], check=True)


if __name__ == "__main__":
    unittest.main()
