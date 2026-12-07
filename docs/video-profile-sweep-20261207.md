# PULS video compression experiment — 2026-12-07

Verified source APK: run 47819741534 / artifact 16059493701, commit 82b75b60250e9ce9b927a340497371b0d48bbbe5. APK 1,416,395,402 bytes; 219 MP4 files occupy 1,251,144,595 bytes (~88.3%). Existing strict quality gate retained (>=15% savings, SSIM >=.985, worst frame >=.95, exact frame count/timing, audio hash, stream geometry/metadata and full decode). New bounded sweep: CRF 20/23/26 on at most two eligible visible guide-associated sources <=90 seconds. Candidates only in separate review artifact, not Android assets.

Local FFmpeg synthetic test (640x360, 90 frames, motion/text/audio, 681840 source bytes): CRF20 421373 bytes, SSIM .997280, worst .996258; CRF23 337722 bytes, .995187, .993082; CRF26 252676 bytes, .990693, .987393. CRF29 182519 bytes, SSIM .984432, below threshold; excluded. Audio hash and geometry matched; source hash unchanged. Synthetic test not clinical proof or result on real medical clips.

Python unit/real-source CI pending. No APK size savings claimed, no original replacement, no main/release changes.
