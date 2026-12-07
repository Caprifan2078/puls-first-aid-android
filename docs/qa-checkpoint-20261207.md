# PULS QA checkpoint — 2026-12-07

Base: 8e69447332048407cd94ce872d1a64d3d0d355d8, PR 111. Browser run 47816340728 and privacy checks passed. Verified baseline APK run 47477909831, artifact 15914542776.

Reproduced original failure while optional thumbnail manifest is still pending. The old load path leaves the original hidden after thumbnails arrive. Recovery now preserves the existing gallery DOM and restores the verified thumbnail, warning, action and keyboard focus only when the failed retry control was focused. Does not touch visible photos or media without an eligible thumbnail. 64 isolated assertions and JS syntax checks passed before commit. Added persistent Node test and actual browser delay/error/focus scenario.

Full APK rebuild configured from the previously tested artifact with all media bytes and metadata preserved, baseline/current size inventory, exact coverage, signature and Android offline smoke. New CI pending. No clinical approvals, content edits, release or main changes.
