# PULS — near-image review (2026-12-03)

Evidence: full technical quality audit run 47088177239, artifact 15710516451, 1,264 files. All 74 candidate pairs were inspected side by side using the actual contact sheets and manifest titles, labels and dimensions. Contact-sheet comparison is not pixel-level identity or clinical review.

- 55 pairs involve at least one low-contrast or nearly flat image. Keep the low-information collision list for review; do not treat these as duplicate candidates. Prior unusable-file exclusions remain.
- 7 pairs depict different products/subjects, including different pills: do not merge.
- 5 pairs depict similar scientific diagrams or different visual representations: retain until individually reviewed for relevance.
- 1 pair contains different language versions: retain.
- 1 pair is a previously quarantined association with vomiting: keep original evidence hidden.
- 3 pairs show the same subject across the primary reference and archive: retain the higher-resolution archive original and existing primary asset; these are not repeated cards in the same category.
- 2 pairs show the same packaging within a single medicine category. Hide redundant lower-quality variant from the user-facing review gallery, keep source bytes.

| Topic | Retained | Hidden | Basis |
| --- | --- | --- | --- |
| Mebendazole | 4b1e126ab51f4965b411e77ad0fd58e31ceac9a7.jpg | d4a758696390db2a1d663c936d18804b5a49992a.jpg | 1148x1280 versus 978x1280, same package composition |
| Bismuth subsalicylate | f0bbc37aa1559c3b7ac85aec5508c1a9ea2a6c10.jpg | 6fad69fd082179177114e6c9305b67ee899defd9.jpg | same dimensions 464x1280, higher encoded byte count and more explicit title; actual contact-sheet resemblance |

Do not identify a medicine by pill appearance. No clinical or rights approval is implied. No file deleted or re-encoded. The revised technical audit separates low-information collisions from other candidates, retains both lists, and leaves exact SHA-256 integrity unchanged.
