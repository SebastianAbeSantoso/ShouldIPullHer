# Extracting team effects with Qwen4 35B

This Colab demo compares three live responses with the saved extractions. It then rebuilds the catalog using Qwen4 35B to resolve disagreements. All outputs go to `demo-35b/`. The default v19 data stays unchanged.

In v19, Qwen3.5 9B and Qwen4 35B agreed about team effects in 263 of 291 descriptions. Claude reviewed the 28 disagreements and Gratia’s Skill, where both models missed a team shield. With those [29 overrides](Daftar_29_teks.md), v19 matched 92 of 96 reference effects. Using Qwen4 35B to resolve disagreements matched 85. Claude also wrote the reference list.

## Colab setup

Zip the `v19/etl/` directory as `etl-demo.zip` with `etl/` at the top level. Upload it to Colab’s Files panel. A CPU runtime is enough. For live responses, grant the notebook access to `NVIDIA_API_KEY` in Secrets.

### Cell 1. Compare three descriptions

```python
import os, zipfile
from google.colab import userdata
zipfile.ZipFile("/content/etl-demo.zip").extractall("/content")
os.environ["NVIDIA_API_KEY"] = userdata.get("NVIDIA_API_KEY")
!cd /content/etl && python demo_35b.py
```

### Cell 2. Rebuild with Qwen4 35B as the tiebreaker

```python
!cd /content/etl && python build.py --twice --no-vectors --settle qwen4-35b --out demo-35b/build
!cd /content/etl && python check/check_96.py demo-35b/build/data/effects/2026-12-26.json
```

To use the 24 December responses offline, omit the line that reads `NVIDIA_API_KEY` and add `--saved` to the `demo_35b.py` command. Cell 2 always uses saved responses.

## Reading the extraction results

For each description, cell 1 shows the source text, the model’s JSON, the validation result and the effect stored in v19. If the live request fails, the demo labels the saved response it displays instead. Both cells ran on Colab on 27 December.

| Text | Qwen4 35B on Dec 24 | v19 |
| --- | --- | --- |
| Susan P3 | The team deals 14% more Skill damage | The same |
| Gratia, Ultimate | The team deals 8% more damage for 50s | The same |
| Morgane, Ultimate | Enemies take 12% more damage | The team deals 12% more damage |

On 27 December, each live request took 1 to 7 seconds. All three responses agreed with v19. The same model and settings had produced a different result for Morgane on 24 December. The build uses saved responses so this variation doesn’t change the catalog.

Morgane’s saved response passes validation even though it assigns the 12% to the enemy. The validator checks the quote and the number. It doesn’t check who receives the bonus.

To try other records, run `python demo_35b.py argos.skill rex.psyche.5`. Record IDs are in `inputs/base/2026-12-19/`.

## Comparing builds

| Line | With Qwen4 35B | Frozen v19 |
| --- | ---: | ---: |
| Effects read | 333 | 334 |
| Effects for others | 96 | 96 |
| Graph nodes | 1,732 | 1,734 |
| Graph links | 2,543 | 2,547 |
| BOOSTS_TEAM links | 32 | 34 |
| Team effects right, of 96 | 85 | 92 |

The effects file and graph differ from v19. The other eight files match. Compare the two demo builds with each other as well. All ten files should match across those runs.

When the models agree, both configurations use Qwen3.5 9B’s wording.

## Model roles

Qwen3.5 9B answers the player. This demo uses Qwen4 35B for offline extraction. The lecturer decides whether the assignment’s 9B limit also applies to that step.

On 27 December a [three-model vote](RULE_120B.md) with Nemotron 3 Super 120B matched 83 of 96 effects. The third model repeated five of Qwen3.5 9B’s errors.
