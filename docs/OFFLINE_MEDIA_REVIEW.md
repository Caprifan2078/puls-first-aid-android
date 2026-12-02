# Offline medical media review workspace

This is a QA/reviewer tool, **not an emergency first-aid guide**. Candidate media must never be treated as approved merely because it is available offline.

Run from the repository root using the exact QA APK and its matching guide review dossier (guide-review JSON, not the coverage report):

```sh
python3 tools/build_offline_review_workspace.py --apk app-debug.apk --dossier guide-review-dossier.json --out offline-review
```

Open `offline-review/index.html` in a browser. Use `--critical-only` for the first 73 critical topics in the current database. No server, network or installation is required to view extracted files. Each topic shows both original language versions of every step, contraindications and local candidate media, plus provenance. A file used by more than one topic is extracted once.

The tool verifies the guide revision, packaged media SHA-256, association completeness, file names and approval state before publishing any output. An existing destination is never overwritten. `decisions.json` contains only pending rows. Independent reviewers must supply real review references and captions before the existing staging process can accept any approval. Use the original review library with `tools/review_guide_media.py stage`; do not edit the emergency application or its approval manifest manually.

No original APK, source media or application content is changed.
