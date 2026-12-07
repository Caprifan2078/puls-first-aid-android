# PULS QA checkpoint — 2026-12-07

Base: a4bf084818e4fb9846199cc5d3a48975e698012e (PR 110). Browser UI run 47478803880 succeeded. Last offline-tested compact UI APK: run 47477909831, artifact 15914542776, 1,385,233,377 bytes (different commit).

Reproduced original-photo failure hiding valid thumbnail. Recovery retains thumbnail, resets zoom and bilingual action, announces failure, allows retry; if thumbnail also fails, existing one-way fallback and generic recovery remain. 18 isolated assertions and 1 script syntax checks passed before commit. Added persistent Node test; browser CI pending. No medical content, approvals, media bytes or main branch changes.

Next: verify browser CI and real Android QA rebuild; do not claim new APK or clinical approval until verified.
