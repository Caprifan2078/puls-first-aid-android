# PULS — Priority visual replacement queue (2026-12-03)

This is a research and acquisition queue, not approved medical content. The exact compiled #59 QA dossier (artifact 15706817200) had 499 guide/media associations; two metadata screening rounds identified 162 unsuitable links in 82 topics. The remaining 337 associations are still unverified. Round two excludes 40 additional associations, including historic CPR, unrelated clinical research and incorrectly matched diseases. Do not copy external artwork without rights review. Do not depict an unsafe demonstration merely to fill a slot.

## No remaining eligible topic candidates after quarantine (16)

| Guide ID | Desired visual, not a medical instruction | Primary source to compare |
| --- | --- | --- |
| infant-choking | Separate, high-resolution views of infant back blows and age-specific chest thrusts on a manikin; clearly distinguish the two steps from adult choking | [RCUK 2025 paediatric basic life support](https://www.resus.org.uk/professional-library/2025-resuscitation-guidelines/paediatric-basic-life-support-guidelines); [ERC 2025, figures 16 and 17, p.16](https://www.erc.edu/media/03xnpjmj/gl2025-09-pls-e.pdf#page=16) |
| croup | Clinician-reviewed recognition visual for breathing difficulty, not an airway procedure; audio only if verified and licensed | [NHS Croup](https://www.nhs.uk/conditions/croup/) |
| acute-confusion | Contextual scene of calm communication and calling for help; not a diagnostic photograph | [NHS Sudden confusion](https://www.nhs.uk/symptoms/confusion/) |
| battery-ear-nose | Clearly identifiable button battery and contextual safety card, not an extraction demonstration | [NHS child accidents](https://www.nhs.uk/baby/first-aid-and-safety/first-aid/what-to-do-if-your-child-has-an-accident/) |
| tia | Clear recognition diagram and urgency message despite resolved symptoms; avoid diagnostic certainty | [NHS TIA symptoms](https://www.nhs.uk/conditions/transient-ischaemic-attack-tia/symptoms/) |
| child-green-vomit | Clinician-reviewed colour reference with explanatory labels and a warning that colour alone does not establish a diagnosis | [NHS diarrhoea and vomiting](https://www.nhs.uk/symptoms/diarrhoea-and-vomiting/); [University Hospitals Sussex bilious vomiting](https://www.uhsussex.nhs.uk/resources/bilous-vomiting-by-your-baby/) |
| head-injury-anticoagulant | Contextual photo of medicine packaging/medication list and urgency card, not a diagnostic head-injury photo | [NICE NG232 recommendations](https://www.nice.org.uk/guidance/NG232/chapter/recommendations) |
| child | Recognition card for serious illness; avoid suggesting a single image rules out illness | [NHS urgent help for children under five](https://www.nhs.uk/baby/health/when-to-get-urgent-medical-help-for-babies-and-children-under-5/) |
| swallowed-object | Recognisable objects with separate high-risk battery/magnet category; no removal manoeuvre | [Alder Hey swallowed something](https://www.alderhey.nhs.uk/conditions/symptoms-checker/swallowed-something/) |
| nose-ear-object | Contextual photo of common foreign objects; no blind removal technique | [NHS child accidents](https://www.nhs.uk/baby/first-aid-and-safety/first-aid/what-to-do-if-your-child-has-an-accident/) |
| faint | Clinician-reviewed position and breathing assessment demonstration; do not use ammonia inhalant advertising | [NHS Fainting](https://www.nhs.uk/symptoms/fainting/) |

| childfever | Age-appropriate recognition illustration and clear thermometer example, not a single disease-specific video | NHS child fever guidance (verify exact source before reuse) |
| cord-prolapse | Clinician-reviewed educational visual that matches current emergency guidance; do not reuse historical obstetric diagrams | Professional maternity emergency guidance (verify exact source before reuse) |
| priapism | Discreet, non-graphic recognition card with appropriate urgency; no unrelated ultrasound images | Clinical patient guidance (verify exact source before reuse) |
| rectal-bleeding | Non-graphic symptom/urgency card; no single syndrome-specific diagnostic photograph | Clinical patient guidance (verify exact source before reuse) |
| reduced-fetal-movement | Plain-language recognition card, not an ultrasound-service advertisement or image that implies reassurance | Professional maternity guidance (verify exact source before reuse) |

## Acceptance rubric

1. Exact topic, step and age group; distinguish recognition, equipment, context and action technique.
2. Clinician checks actual picture or full clip against current source and the exact Russian and English step. Record independently verifiable reviewer evidence, source version, media SHA-256, guide digest and step index.
3. License/rights review of the exact file; no inferred permission from online access. Do not repackage ERC or NHS figures until reuse rights are confirmed.
4. Prefer original at least 640 pixels on the long side and 320 on the short side, video at least 360 pixels on the short side; technical triage thresholds only. Inspect original at phone size and zoom for legibility, focus, contrast and unobstructed hand placement. Avoid misleading crops, watermarks over key details and unnecessary disturbing images.
5. For video: verify beginning, middle, end and the entire action, correct captions, sound or a clear silent-video label, no misleading cuts, real offline playback and seek on Android.
6. No topic-level image counts as a step demonstration. An illustration is not necessary for every short instruction; retain clear text and emergency actions if a safe picture adds nothing.
7. Do not replace missing images with automatically scraped search results. Keep rejected associations out of display and staging; preserve source archive for audit.

## Current structural text audit

162 guides, 504 RU/EN step pairs, zero empty steps, zero mismatched step counts, zero exact repeated Russian steps within a guide, all 162 include RU/EN avoid sections, 3–5 steps per guide. This is a structure check only, not a clinical content/completeness certification.

## Full original-media technical audit (PR #63)

Actual CI run 47088177239, evidence artifact 15710516451: 1,264 physical files, including 1,040 JPEGs and 224 MP4s. Four sample errors, 27 low-resolution flags, 10 low-contrast flags, no exact duplicate groups, 74 perceptual duplicate candidates. Contact sheets and per-file metadata are preserved in that artifact.

The four sample errors have reported duration 0.04 seconds. All four associations were already quarantined. Decode the first frame and flag them as unusable video; a real checksum/decode error still blocks the full QA gate. A visible subsecond video also blocks it. Synthetic one-frame H.264 regression confirmed this distinction, including an alternate unblocked label and corrupted expected checksum.

Visual inspection of the flagged contact sheet revealed ten black-looking chemical diagrams, one unrelated typeface sample, two unrelated historical newspaper clippings, and a Heatstroke film banner. Thirteen exact originals are hidden across all categories, and the film banner association is quarantined. Bytes remain preserved. A contact sheet cannot establish medical correctness, original legibility or full video quality. The 74 perceptual duplicate pairs require comparison before deletion.

The review gallery now starts with zero video elements per twelve-card page and maintains at most one opened player, releasing its source before opening another. Actual Chromium and Android regression results for this revision remain pending.
