# PULS video compression experiment — 2026-12-07

Verified source APK: run 47819741534 / artifact 16059493701, commit 82b75b60250e9ce9b927a340497371b0d48bbbe5. APK 1,416,395,402 bytes; 219 MP4 files occupy 1,251,144,595 bytes (~88.3%). Existing strict quality gate retained (>=15% savings, SSIM >=.985, worst frame >=.95, exact frame count/timing, audio hash, stream geometry/metadata and full decode). New bounded sweep: CRF 20/23/26 on at most two eligible visible guide-associated sources <=90 seconds. Candidates only in separate review artifact, not Android assets.

Local FFmpeg synthetic test (640x360, 90 frames, motion/text/audio, 681840 source bytes): CRF20 421373 bytes, SSIM .997280, worst .996258; CRF23 337722 bytes, .995187, .993082; CRF26 252676 bytes, .990693, .987393. CRF29 182519 bytes, SSIM .984432, below threshold; excluded. Audio hash and geometry matched; source hash unchanged. Synthetic test not clinical proof or result on real medical clips.

Python unit/real-source CI pending. No APK size savings claimed, no original replacement, no main/release changes.


Follow-up run 47821819010: successful synthetic and source tests, but zero real encoding attempts, all eight largest clips rejected by eligibility/length. This is NOT evidence of real compression performance. Improve sampling toward 5 MB, cap individual files at 12 MB and scan at most 24; cheap header preflight records explicit rejection reasons before full decoding. At most two actual candidates, unchanged strict quality gates and original SHA checks. Added regression for ranking and preflight. Existing relevance metadata includes unrelated clips; association alone does not imply clinical relevance. No media replaced or approved.


Root cause refinement from actual full audit artifact 15909642315 and runtime sanitizer: five large rejected clips (96,900,886 bytes total) have exactly one guide association each, already excluded by existing per-topic quarantine. They are not visible to users; no need to change the gallery or delete originals. The experimental ranker only respected global hidden IDs. It now requires a known guide with a non-quarantined association, uses the same exclusion helper as the dossier, and records surviving guide IDs in the technical report. Tests cover all five actual filenames, the special recovery-video exclusion, unknown/malformed/duplicate labels and mixed associations. No app source or assets changed. CI pending.


Actions runner recovered; verified latest offline APK from run 47904337847 (all 2257 media bytes unchanged). Use that artifact for the updated preflight/quarantine experiment. Separate genuine measured profiles from failed or skipped encoding attempts; workflow now fails if no real-source quality result exists, after preserving diagnostic report. Added unit test for valid/rejected/failed/NaN/nonpositive profile values. No originals changed or clinical approvals granted. Pending new real-source run.
