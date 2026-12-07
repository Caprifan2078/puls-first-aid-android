# PULS QA checkpoint — 2026-12-07

Base 82b75b60250e9ce9b927a340497371b0d48bbbe5 / PR 112: browser run 47819620886 succeeded, full Android build 47819741534 still running at branch creation. Avoid a competing APK rebuild.

Medicine search performance: cached normalized bilingual exact names with weak keys; ordered result key skips identical DOM rebuilds, preserving open details and decoded photos. Actual catalog parity 3214 queries over 534 medicines: every ordered result and group order identical; normalization operations 22824 -> 8030. Simulated 8 edits: DOM writes 8 -> 4. Source and browser test syntax passed; persistent Node and Chromium/WebKit DOM identity regression added. Not a physical-device latency or memory measurement. No medical content, approvals, media, release or main changes.
