# QA media preservation

The media pack is not in Git: large candidate media lives in GitHub Actions artifacts, which expire. The 8.21.0 baseline and 8.22.0 compiled APK are pinned for a byte-level comparison. The report checks every candidate's bytes, digest, source, license, and retained topic associations, not just totals. It does not imply clinical review, and does not include release assets outside the review library.

Keep an offline private backup of the verified QA APK and its SHA-256 inventory snapshot before the Actions retention deadline. The workflow does not make an external permanent backup or publish candidate media. To compare later builds, download the two actual APK files and run tools/verify_media_preservation.py with the same arguments as the workflow. Do not discard old files simply to satisfy counts.

## Offline recovery without Wikimedia or GitHub artifacts

Download and keep the tested QA APK privately. After obtaining its APK file, use Python 3.11+:

```sh
python3 tools/restore_review_media.py --apk app-debug.apk --out recovered-review
````

The output contains the exact review manifest and all verified candidate bytes. A damaged file, unregistered file or existing destination blocks recovery; the utility never overwrites live assets. Keep this private QA directory outside production assets. It remains unapproved medical content. The exact comparison workflow can be run manually for subsequent builds (update pinned run IDs to the intended baseline and current build). The recovery tests run separately, so editing the recovery utility does not repeat large APK downloads.
