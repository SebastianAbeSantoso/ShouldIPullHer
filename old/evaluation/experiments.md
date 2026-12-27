# What the answers got right

Qwen answered 15 of 16 reference questions correctly with the original instructions. It struggled when a recommendation depended on ownership, upgrade requirements or event eligibility. Only one of 15 answers across five decision questions met the full rubric.

We kept the original instructions. With shorter instructions and reformatted evidence, Qwen often gave the requested fact and then added incorrect advice. In F04, it identified the threshold of 40 Chainsaw Speed correctly, then suggested gaining speed with Charged Attacks. Those attacks consume speed.

## Results on the same passages

The [trial log](results.csv) contains 95 Qwen answers, their manual grades and the reason for each grade. The [question set](questions.json) gives the references and decision rubrics. Each reference question used seed 17. Each decision used seeds 17, 43 and 89. The 15 attempts cover five distinct questions. Repeated answers to one question share the same evidence.

| Generator and condition | Reference answers passed | Decision answers passed | Decision answers with valid citation IDs |
| --- | ---: | ---: | ---: |
| Qwen3.5-9B Q8_0, original | 15/16 | 1/15 | 15/15 |
| Qwen, thinking enabled | Unmeasured | 2/15 | 14/15 |
| Qwen, general instructions only | Unmeasured | 0/15 | 11/15 |
| Qwen, reformatted evidence and shorter instructions | 8/16 | 0/15 | 8/15 |

These replays used the saved 22 December evidence from run `8945a2f2fd`, temperature 0.2 and a 2,048-token completion limit. Thinking was disabled except in the labeled condition. A fresh evaluation in Colab runs retrieval again and can return different passages.

The combined change replaced the original instructions with six principles and rendered player state, unknowns, requirements and Attunement values in plain text. Across the 16 reference questions, Qwen generated 2,476 tokens, up from 922. Twelve answers added a heading for advice, a recommendation or a best option. The original answers had none. Both prompts limited factual answers to three sentences. The original also explicitly discouraged unsolicited advice. The experiment changed the evidence format and instructions together, so it cannot isolate the effect of that rule.

## Where decisions failed

| Question | What happened with the reformatted evidence |
| --- | --- |
| H01 · Fourth teammate | Two Qwen answers recommended Gucia's bonus without its P2 requirement. |
| H02 · Damage comparison | All three withheld a winner and requested comparable measurements, a target and a time window. All omitted the required assumption about farmable upgrades. |
| H03 · Four-star Motive | Two answers treated Ultimate Charge Efficiency as a source of Rage for Rex's skills. |
| H04 · Free selector | All three chose Cinderella. Passage 29 listed Cynthia II, Gratia, Morgane, Rex and Tinsley as the only options. |
| D01 · Second team | Qwen treated distance to pity as available pulls or counted a planned character as already owned. |

Qwen failed all three additional D01 attempts with explicit team rules. The [team guide](https://store.epicgames.com/news/silver-palace-beginners-guide-tips-and-tricks?lang=id) sets a maximum of four. [Some Thought Experiment challenges](https://silverpalace.life/database/tutorials/) require two teams. A [beta guide](https://silverpalacegame.wiki/guides/thought-experiment-guide/) describes a reuse restriction for split rooms. Its scope outside those rooms remains uncertain.

## Earlier generator comparison

In a separate experiment, Nemotron 3.5 Super 120B generated answers through NVIDIA NIM using the same saved passages. The trial log at commit `8999f21` contains its 65 answers alongside Qwen’s. The current CSV contains only Qwen answers.

| Nemotron condition | Reference answers passed | Decision answers passed | Decision answers with valid citation IDs |
| --- | ---: | ---: | ---: |
| Original | 15/16 | 1/15 | 13/15 |
| Reformatted evidence and shorter instructions | 13/16 | 3/15 | 11/15 |

Nemotron also failed all three additional D01 attempts with explicit team rules. None of its generated answers enters the RAGAS evaluation below.

## Limits of the scores

The router matched 21/21 development questions and 14/20 subsequent wording probes. These numbers measure route selection. The table above measures answer quality with saved evidence.

Manual review rejected materially false additions even when the opening sentence was correct. Citation checks only verified that the answer cited at least one available passage and used valid IDs. Six reformatted Qwen decisions lacked citations and one used an invalid label.

## RAGAS on the graded replays

The [scoring notebook](../notebooks/experiments/05_ragas.ipynb) pairs the same 16 manually graded Qwen reference answers with their saved passages from run `8945a2f2fd`. It uses the `original` condition and seed 17, removes numeric citation markers and keeps the answer wording. Seven answers differ from the initial run (F02, F03, F04, M02, M03, T01 and T04).

RAGAS 0.2.15 uses Nemotron 3.5 Super 120B (`nvidia/nemotron-3.5-super-vl-120b-a12b`) as the judge through NVIDIA NIM and MiniLM for embeddings. The five decision questions and alternative prompts are evaluated manually.

All [48 scores](ragas.csv) were finite.

| Metric | Mean across 16 answers |
| --- | ---: |
| Context relevance | 0.9063 |
| Faithfulness | 0.9792 |
| Answer relevancy | 0.7639 |

T04 failed manual review despite a faithfulness score of 0.9167. The judge found evidence for 11 of 12 statements. Manual review also checked omissions. Qwen left out two P5 requirements and described Crimson Bloom as specific to Ignis.

For F04, P04, T01, T03 and T04, context relevance uses only the first 7,000 characters. Faithfulness uses the full saved passages.
