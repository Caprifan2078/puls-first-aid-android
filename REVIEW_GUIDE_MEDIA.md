# Independent media review workflow

This utility does not approve media, contact reviewers, or authenticate reviewer credentials. A qualified reviewer must inspect the actual candidate, the clinical guidance, exact step and source, and record an actual medical, visual and rights review reference for each accepted association. Review decisions should be kept private if they contain reviewer personal information.

1. Extract the debug review assets directory (media/review, including its manifest).
2. Export the pending dossier: `python3 tools/review_guide_media.py dossier --review /path/to/review --html app/src/main/assets/index.html --out review.json`.
3. Review every relevant file independently. Leave uncertain items pending or reject them. For an approved association supply actual review references, accurate bilingual captions and an optional exact step index. Public-domain files require the legal basis and jurisdictions.
4. Stage externally approved associations: `python3 tools/review_guide_media.py stage --review /path/to/review --html app/src/main/assets/index.html --decisions review.json --out staging-firstaid`.
5. Inspect the resulting manifest, manually merge with the existing approved assets after resolving conflicts and run the existing release media audit. Never copy review-only media or the dossier into a public release. This tool deliberately refuses to overwrite existing output and never modifies live assets.

Guide and media hashes invalidate stale decisions. Approval references are checked for presence only; their authenticity and clinical validity require real independent review.
