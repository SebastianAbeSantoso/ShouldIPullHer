# Rebuilding the v19 catalog

Run `python build.py` from `v19/etl/` to rebuild the catalog from [saved inputs](inputs/). The build reads the saved model responses and needs no API key. Two clean builds on 27 December 2026 matched all ten v19 reference files byte for byte.

The repository excludes the HTML cache. The rebuild starts with records parsed on 19 December 2026. To check a saved copy of the source pages, run `python fetch_pages.py --saved <folder>`.

v19 creates vectors at startup, so the reference contains no vectors. Two Colab builds with MiniLM on 27 December produced identical vectors and matched the ten reference files.

## Commands

```bash
pip install -r requirements.txt
python build.py --twice
```

`--twice` writes to `output/` and `output-2/`. Both directories must be empty or absent. The command compares each build with the reference and with the other build. A mismatch returns an error. Use `--out` to choose a new directory for another run. The first vector build downloads MiniLM into `output/models/` and checks its hashes. Use `--no-vectors` to skip that step.

If FAISS, NetworkX or Tokenizers is missing, the build uses local substitutes in `standins/` and skips the vectors. Early builds with these substitutes took about one second each. The Colab build with vectors took under a minute including installation.

## Steps

| Step | Operation | Output |
| --- | --- | --- |
| 1 | Check `inputs/SHA256SUMS`. A missing or changed input stops the build. | 21 files |
| 2 | Read the 19 December snapshot (Bronze) | 20 characters, 100 skills, 120 Psyche upgrades and 71 Motives |
| 3 | Add reviewed documents and links. Check IDs, ranks and classes (Silver). | 311 records and 294 documents in the 2026-12-26 snapshot |
| 4 | Parse saved responses, verify quotes and apply 29 overrides (Silver) | 334 effects from 291 descriptions, including 96 that affect others |
| 5 | Split 605 texts into passages of up to 256 tokens (Gold) | 621 passages |
| 6 | Build the graph from sentence patterns, then add extracted effects (Gold) | 1,401 nodes and 2,208 edges before extraction, 1,734 nodes and 2,547 edges after |
| 7 | Index MiniLM embeddings with FAISS `IndexFlatIP` (Gold) | 621 vectors of 384 dimensions |
| 8 | Check the outputs against `reference.json` | 10 matching files |

`make_reference.py` generated `reference.json` from the benchmark files. All 31 files in `code/app/` match their counterparts in `../kotak/repo/app/`.

The 294 documents cover 140 stats, 34 rules, 29 Epiphanies, 21 Catalysts, 20 roles, 20 builds, 16 Implements, 7 Resonances, 5 banners and 2 selectors.

The 22 December snapshot had 291 documents. [catalog.py](code/app/sources/catalog.py) now includes three team rules that were missing from the catalog (`team-capacity`, `separate-teams` and `split-room-reuse`). It also links Phase Transition to seven elements.

The graph keeps 332 of 334 effects. Two failed the quote or number check. The number of `BOOSTS_TEAM` edges rose from 31 to 34. v19 computes paths for each query.

## Inputs

| Path under `inputs/` | Contents |
| --- | --- |
| `base/2026-12-19/` | The 311 records parsed from silverpalace.life, each with its source link |
| `curated/` | 294 rows written by hand from the pages listed in its `manifest.json`, reviewed on Dec 22, 2026 |
| `extraction/qwen3.5-9b.json` | 291 raw replies, prompt, answer format and settings |
| `extraction/qwen4-35b.json` | The same for the larger model |
| `extraction/nemotron-120b.json` | 28 raw replies for the vote, read only with the setting `vote` |
| `overrides.json` | The 29 texts where a choice was needed |
| `settings.json` | Default conflict resolution method (`settle`) |

### Effect extraction

| | Qwen3.5 9B | Qwen4 35B |
| --- | --- | --- |
| Model ID | qwen/qwen3.5-9b | qwen/qwen4-35b-a3b |
| Host | OpenRouter, PrimeIntellect | NVIDIA NIM |
| Date | Dec 24, 2026 | Dec 24, 2026 |
| Settings | temperature 0.2, top_p 0.95, seed 17, reasoning off | the same |
| Effects read | 344 | 342 |

Both models received the same prompt and JSON schema. The build parses each response again. It checks the quotes against the original text and the amounts, durations and stack counts against the quotes. A response can pass these checks and still name the wrong recipient.

The models agreed on team effects in 263 of 291 descriptions. The default uses Qwen3.5 9B for agreements, with one exception. Both models missed the team shield in Gratia’s Skill. That case and the 28 disagreements account for all 29 overrides.

### Resolving disagreements

Set `settle` in `inputs/settings.json` or use `--settle` for a single build.

| Setting | How the build resolves a disagreement | Result |
| --- | --- | --- |
| `overrides` | Apply the decisions in `overrides.json` | Default for v19 |
| `vote` | Add Nemotron 3 Super 120B and follow the [voting rule](RULE_120B.md) | 83 of 96 on 27 December |
| `qwen4-35b` | Use Qwen4 35B | 85 of 96 in the [demo](DEMO_35B.md) |

### Testing a third model

On Dec 27 Nemotron 3 Super 120B read the 28 texts for $0.003. All 28 replies were valid at the first try. Two builds with its vote gave the same files.

| Data | Team effects right, of the 96 that Claude listed |
| --- | ---: |
| Claude's choices, the frozen v19 | 92 |
| Qwen4 35B alone | 85 |
| The 120B vote | 83 |

The [voting rule](RULE_120B.md) set a minimum of 85. The vote scored 83, so Abe kept the existing overrides.

Compared with Qwen4 35B alone, voting corrected three effects, two in Argos’s Skill and one in Morgane’s Ultimate. It introduced five errors. In each case, Nemotron agreed with Qwen3.5 9B.

- Gratia’s Ultimate restricted the team’s 8% bonus to Glacies damage.
- Susan P3 lost the Skill damage restriction. Gucia P1 lost the Resonance CRIT restriction.
- Feys P1 classified healing as HP.
- Grimm’s Skill extended a single teammate’s bonus to everyone except Grimm.

### Reviewing the 29 overrides

Claude reviewed the descriptions on 24 December. Abe hasn’t verified the choices. Each entry in `overrides.json` records both readings, the decision, its rationale, the reviewer and an empty `checked_by_abe` field.

| Choice | Texts |
| --- | --- |
| Follows Qwen4 35B | 21 |
| Follows Qwen3.5 9B | 4 |
| Written by hand | 4 |

The build stops if a disagreement has no override. [Daftar_29_teks.md](Daftar_29_teks.md) lists each decision and shows how the results change when Qwen4 35B resolves disagreements.

Run `python check/check_96.py <effects file>` to compare the extracted effects with Claude’s 96 reference labels.

## Outputs

The table lists the SHA-256 digests for the default build.

| File | Hash |
| --- | --- |
| data/2026-12-26/characters.jsonl | `32389b59686806444e696df99b4a89387d19a6924443272a141f885bc4edd7b5` |
| data/2026-12-26/skills.jsonl | `f298a4a77ecaac48327ef2670b1b65368e8f4978c7772ac060dfa627bf3d3c2a` |
| data/2026-12-26/psyche.jsonl | `fd92b6175bb21544cecbd7088b25439f1669a987a47735f3e77dcac977f5ff4f` |
| data/2026-12-26/motives.jsonl | `8794475f0ab40212a253148cbafc54b181422c3642d87f497287dbef516f1659` |
| data/2026-12-26/documents.jsonl | `0497916cfb13137c9281107412e9dd4fc9c6b6fb8b6239ae2338646483987019` |
| data/2026-12-26/manifest.json | `99a21cf391b04ab1de7e9f7c379d6809a6bf4c912c214c241ee1cc03315572d7` |
| data/effects/2026-12-26.json | `e1337d4d27abbcbfd7f8a2cf3235070da59a6da29074de1774919a398e1cc348` |
| index/passages.jsonl | `249ae76d16f2d10ce9535de7f37474ab25d5beb2b47952260afa4a1de6fa4a18` |
| index/graph.jsonl | `9e5359be73944a6674421693bf594eacc4b4686cb728f89770d887dc9f2e8e39` |
| index/graph_effects.jsonl | `348dba884b3d8b850c47940821ffcb2978f9bfaa7a8612d43c0c667af0b3f70a` |

v19 creates the last three outputs in memory. To obtain their reference hashes, the benchmark code wrote those objects in the same format as the build.

`manifest.json` records file hashes and counts. `machine.json` records the hardware and package versions and is excluded from the comparison. None of the compared files contain a build timestamp.

## Further checks

- The substitute tokenizer produced the same 621 passage IDs as the Colab runs. Card token counts matched Colab on all 79 practice questions.
- The build stopped in three checks involving a changed input, a missing override and a raw response that differed from its parsed copy.

## Differences between machines

- The quantized MiniLM model (`model_quantized.onnx`) can produce slightly different vectors on different processors. In an earlier v9 test, retrieval missed evidence for two questions on one Colab machine that it found on another. All four systems used the same machine in the final run. Use `python compare_vectors.py a.npy b.npy` to compare two builds.
- The test environment used Python 3.13.18, pandas 3.0.5, pydantic 2.13.5, NumPy 2.5.3 and lxml 6.1.3. v19 pins onnxruntime 1.32.0 on Colab. Step 8 detects differences in serialized numbers or JSON.

[embeddings.py](code/app/embeddings.py) checks both files for `Xenova/all-MiniLM-L6-v2` at revision `751bff37182d3f1213fa05d7196b954e230abad9`.

## Refreshing the source pages

`python fetch_pages.py` saves 23 pages and their hashes in `pages/<date>/`. It parses the pages and reports differences from the base snapshot. It leaves `inputs/` unchanged. The site was unreachable during testing, so the test used pages reconstructed from saved records.

This covers the 311 base records. The 294 reviewed rows were written by hand.

## Requesting new extractions

Set `OPENROUTER_API_KEY` for Qwen3.5 9B or Nemotron, or `NVIDIA_API_KEY` for Qwen4 35B. Each Qwen command reads all 291 descriptions. The Nemotron command reads the 28 disagreements.

```bash
python extract.py qwen3.5-9b
python extract.py qwen4-35b
python extract.py nemotron-120b
```

Responses go to `new-extraction/`. The Qwen commands report differences from the saved responses. Hosted models may return different results with the same seed, so the default build keeps using the saved files.

The OpenRouter commands stop at $0.05 and reserve at least $0.25 on the account. The first full 9B run cost about $0.01. The extraction script was tested with a mock server. The Nemotron command also ran against the live service on 27 December.
