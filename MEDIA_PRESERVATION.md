# QA media preservation

The media pack is not in Git: large candidate media lives in GitHub Actions artifacts, which expire. The 8.21.0 baseline and 8.22.0 compiled APK are pinned for a byte-level comparison. The report checks every candidate's bytes, digest, source, license, and retained topic associations, not just totals. It does not imply clinical review, and does not include release assets outside the review library.

Keep an offline private backup of the verified QA APK and its SHA-256 inventory snapshot before the Actions retention deadline. The workflow does not make an external permanent backup or publish candidate media. To compare later builds, download the two actual APK files and run tools/verify_media_preservation.py with the same arguments as the workflow. Do not discard old files simply to satisfy counts.
