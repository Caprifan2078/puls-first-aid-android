# PULS QA checkpoint — 2026-12-07

Base 82b75b60250e9ce9b927a340497371b0d48bbbe5 / PR 112: browser run 47819620886 succeeded, full Android build 47819741534 still running at branch creation. Avoid a competing APK rebuild.

Medicine search performance: cached normalized bilingual exact names with weak keys; ordered result key skips identical DOM rebuilds, preserving open details and decoded photos. Actual catalog parity 3214 queries over 534 medicines: every ordered result and group order identical; normalization operations 22824 -> 8030. Simulated 8 edits: DOM writes 8 -> 4. Source and browser test syntax passed; persistent Node and Chromium/WebKit DOM identity regression added. Not a physical-device latency or memory measurement. No medical content, approvals, media, release or main changes.

Late medicine manifest optimization: reproduced redundant rebuild on missing manifest. Now skip empty, invalid or unrelated photo updates without losing valid metadata for later queries. 96 isolated assertions over three routes, two queries and four manifest states passed. Real browser delayed unrelated photo and later decode regression added. No assets removed.

Verification update: PR 112 full Android run 47819741534 succeeded (artifact 16059493701; exact APK 1,416,395,402 bytes; all 2,257 media entries byte-identical; offline emulator passed). PR 113 app commit 590c12efdd0ce82ebff31e0f7c08c159561f1e37 browser run 47821229925 succeeded, 113/113 module tests in Chromium and WebKit, actual unrelated late media recovery passed, privacy checks green. Rebuild exact optimized source from the newly verified media baseline. No parallel duplicate Android build; browser CI not retriggered by workflow-only change. Pending final compiled APK and offline emulator.
