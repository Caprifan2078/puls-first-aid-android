# PULS — frame integrity QA (2026-12-03)

Scope: isolated QA candidate compression. No medical approval, publication, or replacement of originals. Thresholds are engineering screening criteria, not evidence that medically relevant details remain legible.

## Reproducible regression

FFmpeg 7.1.5, local Linux. A 100-frame synthetic 160×120, 25 fps video with one black frame (frame 51) had average SSIM 0.992145, above the old 0.98 threshold, but minimum frame SSIM 0.214488. The new gate requires every decoded source frame to have a corresponding score, mean >= 0.98 and minimum >= 0.95. Missing, duplicate, malformed and non-finite results fail closed. Eight local tests passed; the candidate tool and updated test file matched Git blob SHAs a995998db8263f2a16221159b459c7732413adcf and 0dbf861e3c94cfb44c0dc77ad531770c9852ec31.

## Real review-only video: preliminary result

Input: GitHub Actions artifact 15159210325 (run 45905163614), file 2/video-review-31.mp4. The archive contained five MP4 files; only this shortest file was processed in this session.

- Source title: RCP EMBARAZADA; author: Primerosauxilios.
- Source: https://commons.wikimedia.org/wiki/File:RCP_EMBARAZADA.ogv
- License in source review manifest: CC BY-SA 3.0; https://creativecommons.org/licenses/by-sa/3.0/
- Input is already a review derivative; independent clinical, visual and rights review remain pending.
- Input SHA-256: 771c46a2bc2ebb0c17ec83b8f0cdc0f9d15dc27f165cc6cbd0357792e9d61066 (matches artifact report).
- Input bytes: 3175573; 462 decoded frames; 960×720; 25 fps; 18.529002 seconds; AAC stereo 44100 Hz.
- CRF 23: 3345193 bytes, -5.34% reduction (larger); mean SSIM 0.9875656623; minimum 0.982538; rejected by size gate.
- CRF 26: 2390283 bytes, 24.73% reduction; mean SSIM 0.9835074004; minimum 0.976553; worst frame 233; 462 scores; audio packet hash matches; dimensions, frame count, fps, aspect ratio, duration and audio properties preserved.
- CRF 26 output SHA-256: d251c9650d35d3debe23652d7cb82dd90b0e1c6ef28f8d2ca773d8f2a0e92669.
- Source remained unchanged. Candidate stays outside app assets; no candidate binary committed. No estimate for the entire library is justified by this single sample.

To reproduce, extract the stated QA artifact into a temporary directory, verify the input hash and run `python3 tools/video_candidate.py INPUT.mp4 SEPARATE_QA_DIR --crf 26`. Use a separate output directory for each CRF experiment. Default CRF 23 is unchanged.

Reference: FFmpeg SSIM per-frame stats documentation, https://ffmpeg.org/ffmpeg-filters.html#ssim

## Follow-up: audio timing verification

2026-12-03, FFmpeg 7.1.5. Re-encoded the same archived review-only input using CRF 26 and stream-copy audio. Input SHA-256 verified against the source artifact's report before processing and remained unchanged afterwards. Output hash exactly matched the previously recorded candidate (d251c9650d35d3debe23652d7cb82dd90b0e1c6ef28f8d2ca773d8f2a0e92669). Audio packet timing comparison using the new helper from PR #50: all 799 packets matched in count, byte boundaries, Skip Samples metadata and PTS/DTS/duration; maximum drift 0.0 ms. Input/output size unchanged from the earlier experiment (3175573 / 2390283 bytes). No candidate published in application assets. This verifies only this archived sample and is not clinical, visual or rights approval.

## Expanded archived-video pilot (2026-12-03)

FFmpeg 7.1.5, exact candidate tool blob bcaf0aba0268efcb0b1e67dbfd8973d17c857513. Input files are review-only derivatives from artifact 15159210325. CRF 26, no replacements, all source hashes verified before and after each completed file.

| Archive file | Source bytes | Candidate bytes | Reduction | Frames | Mean SSIM | Minimum SSIM | Frame drift | Audio packets / drift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| video-review-31.mp4 | 3175573 | 2390283 | 24.73% | 462 | 0.983507 | 0.976553 | 0 ms | 799 / 0 ms |
| video-review-15.mp4 | 4478501 | 2741969 | 38.77% | 2109 | 0.996812 | 0.992803 | 0 ms | none |
| video-review-03.mp4 | 7074897 | 6080265 | 14.06% | 2668 | 0.998708 | 0.994899 | 0 ms | 4598 / 0 ms |

Additional provenance:
- 15: https://commons.wikimedia.org/wiki/File:Heating_pad_in_action.ogv — Amada44, CC BY 3.0. Source SHA256 c6b66a62f266314e963485522f89c6eb58a4ef0f824928f077c8a22f0a88b8a7; candidate SHA256 2a7b4e6a0bad46f8afa4c0f1ee0443e097dae7077c55bc496c303cb3ade1f3af.
- 03: https://commons.wikimedia.org/wiki/File:How_to_save_lives_with_CPR.webm — Simpleshow foundation, CC BY-SA 3.0. Source SHA256 38b2393cd1227243ad3054ca41e6b634f9d6b99ffaca3ed4428f6b5678e93b50; candidate SHA256 f979701290d0f438f5e184b7f4c5127f71695daa245b106e8d378026eabfe032.

The first batch attempt was interrupted by the local execution limit after completing 03; 31 had already been independently verified. Do not count the interrupted operation as a complete batch. New tools/video_candidate_batch.py records running/processing/complete/aborted states and atomically persists results; six unit tests pass on exact blobs 0f76fa7b75370a937932027975a205eae0e3977c and e1f71f8ce565422cda671230a277c58053a8e29c. The final state-aware wrapper has unit coverage, not a completed multi-video run yet. All candidates remain QA-only, not clinical or visual approval. No extrapolation to all 224 videos.
