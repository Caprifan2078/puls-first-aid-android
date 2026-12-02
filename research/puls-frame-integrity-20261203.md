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
