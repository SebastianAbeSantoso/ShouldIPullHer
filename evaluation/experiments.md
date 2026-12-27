# Retrieval and answer quality in Silver Palace

The [final run](#final-run) compares four systems on 20 questions set aside for evaluation. The earlier runs below show how we chose the retrieval method and prompt. They used different questions and grading rules.

## Original system on saved passages

Qwen answered 15 of 16 reference questions correctly with the original instructions. It struggled when a recommendation depended on ownership, upgrade requirements or event eligibility. Only one of 15 answers across five decision questions met the full rubric.

We kept the original instructions. With shorter instructions and reformatted evidence, Qwen often gave the requested fact and then added incorrect advice. In F04, it identified the threshold of 40 Chainsaw Speed correctly, then suggested gaining speed with Charged Attacks. Those attacks consume speed.

### Prompt changes

The [trial log](../old/evaluation/results.csv) contains 95 Qwen answers, their manual grades and the reason for each grade. The [question set](../old/evaluation/questions.json) gives the references and decision rubrics. Each reference question used seed 17. Each decision used seeds 17, 43 and 89. The 15 attempts cover five distinct questions. Repeated answers to one question share the same evidence.

| Generator and condition | Reference answers passed | Decision answers passed | Decision answers with valid citation IDs |
| --- | ---: | ---: | ---: |
| Qwen3.5-9B Q8_0, original | 15/16 | 1/15 | 15/15 |
| Qwen, thinking enabled | Unmeasured | 2/15 | 14/15 |
| Qwen, general instructions only | Unmeasured | 0/15 | 11/15 |
| Qwen, reformatted evidence and shorter instructions | 8/16 | 0/15 | 8/15 |

These replays used the saved 22 December evidence from run `8945a2f2fd`, temperature 0.2 and a 2,048-token completion limit. Thinking was disabled except in the labeled condition. A fresh evaluation in Colab runs retrieval again and can return different passages.

The combined change replaced the original instructions with six principles and rendered player state, unknowns, requirements and Attunement values in plain text. Across the 16 reference questions, Qwen generated 2,476 tokens, up from 922. Twelve answers added a heading for advice, a recommendation or a best option. The original answers had none. Both prompts limited factual answers to three sentences. The original also explicitly discouraged unsolicited advice. The experiment changed the evidence format and instructions together, so it cannot isolate the effect of that rule.

### Decision errors

| Question | What happened with the reformatted evidence |
| --- | --- |
| H01 · Fourth teammate | Two Qwen answers recommended Gucia's bonus without its P2 requirement. |
| H02 · Damage comparison | All three withheld a winner and requested comparable measurements, a target and a time window. All omitted the required assumption about farmable upgrades. |
| H03 · Four-star Motive | Two answers treated Ultimate Charge Efficiency as a source of Rage for Rex's skills. |
| H04 · Free selector | All three chose Cinderella. Passage 29 listed Cynthia II, Gratia, Morgane, Rex and Tinsley as the only options. |
| D01 · Second team | Qwen treated distance to pity as available pulls or counted a planned character as already owned. |

Qwen failed all three additional D01 attempts with explicit team rules. The [team guide](https://store.epicgames.com/news/silver-palace-beginners-guide-tips-and-tricks?lang=id) sets a maximum of four. [Some Thought Experiment challenges](https://silverpalace.life/database/tutorials/) require two teams. A [beta guide](https://silverpalacegame.wiki/guides/thought-experiment-guide/) describes a reuse restriction for split rooms. Its scope outside those rooms remains uncertain.

### Earlier generator comparison

In a separate experiment, Nemotron 3.5 Super 120B generated answers through NVIDIA NIM using the same saved passages. The trial log at commit `8999f21` contains its 65 answers alongside Qwen’s. The current CSV contains only Qwen answers.

| Nemotron condition | Reference answers passed | Decision answers passed | Decision answers with valid citation IDs |
| --- | ---: | ---: | ---: |
| Original | 15/16 | 1/15 | 13/15 |
| Reformatted evidence and shorter instructions | 13/16 | 3/15 | 11/15 |

Nemotron also failed all three additional D01 attempts with explicit team rules. None of its generated answers enters the RAGAS evaluation below.

### What the checks measure

The router matched 21/21 development questions and 14/20 subsequent wording probes. These numbers measure route selection. The table above measures answer quality with saved evidence.

Manual review rejected materially false additions even when the opening sentence was correct. Citation checks only verified that the answer cited at least one available passage and used valid IDs. Six reformatted Qwen decisions lacked citations and one used an invalid label.

### RAGAS on the graded replays

The [scoring notebook](../old/notebooks/experiments/05_ragas.ipynb) pairs the same 16 manually graded Qwen reference answers with their saved passages from run `8945a2f2fd`. It uses the `original` condition and seed 17, removes numeric citation markers and keeps the answer wording. Seven answers differ from the initial run (F02, F03, F04, M02, M03, T01 and T04).

RAGAS 0.2.15 uses Nemotron 3.5 Super 120B (`nvidia/nemotron-3.5-super-vl-120b-a12b`) as the judge through NVIDIA NIM and MiniLM for embeddings. The five decision questions and alternative prompts are evaluated manually.

All [48 scores](../old/evaluation/ragas.csv) were finite.

| Metric | Mean across 16 answers |
| --- | ---: |
| Context relevance | 0.9063 |
| Faithfulness | 0.9792 |
| Answer relevancy | 0.7639 |

T04 failed manual review despite a faithfulness score of 0.9167. The judge found evidence for 11 of 12 statements. Manual review also checked omissions. Qwen left out two P5 requirements and described Crimson Bloom as specific to Ignis.

For F04, P04, T01, T03 and T04, context relevance uses only the first 7,000 characters. Faithfulness uses the full saved passages.

## Development runs, 24 to 27 December

We selected [v19](../v19/) on 27 December. On 48 two-link practice questions it passed 23 against 17 for v9 with the same prompt. Both passed 2 of 15 decisions. On the original factual questions v19 passed 14 of 16 and v9 passed 15.

Even with every required fact supplied, Qwen passed 6 of 15 decisions with its best prompt alone. None of the other models up to 9B that we tried scored higher. The [conclusion](#conclusion) compares these findings with related work.

## How to read these numbers

- Scores from different datasets describe different questions. Compare runs within each table.
- Early tests counted individual answers. Six questions with three attempts gave 18 answers. Later tests counted a question as correct if at least two of three attempts passed.
- Claude graded all answers after 22 December. Starting with the alternating context cards test, a separate Claude session graded shuffled responses with version names hidden. Earlier comparisons had less blinding.
- The T4 tests used Qwen3.5-9B Q8_0. API tests used a hosted version of Qwen3.5-9B.
- Each test had a threshold set in advance.
- The replay above scored the original at 1/15 on decisions. Later tests used 0/15 after a separate review.

## The graph and the prompt, 24 and 25 December

The original patterns linked 31 of 96 team effects on the reference list. The edges lacked amounts, triggers and required Psyche ranks. Qwen saw the passages alone. We tested whether extracting effects once per description would recover those details.

| Extractor | Team effects right, of 96 |
| --- | ---: |
| Original regular expressions, links only | 31 |
| Qwen4 35B | 85 |
| Qwen3.5-9B | 73 |
| Nemotron 3.5 Lightning 30B | 58 |
| Both Qwen models with 29 cases reviewed by Claude | 92 |

Claude also wrote the reference list. The 92 matches measure agreement with that list. The 29 decisions still need independent review.

We retested six questions the original missed (T04, H01, H02, H03, H04 and D01).

| Condition | Answers passed | Where |
| --- | ---: | --- |
| Original graph, original prompt | 0/18 | API |
| New graph, original prompt | 3/18 | API |
| Original graph, shorter prompt | 2/18 | API |
| New graph, shorter prompt | 4/18 | API |
| Same, and the graph checks Qwen's draft once | 7/18 | API |
| Same as the 4/18 version, thinking enabled | 6/18 | API |
| New graph, original prompt | 3/18 | T4, our Q8 file |

On T04 and H01, the Q8 model recommended locked bonuses without naming the required rank in five of six answers. With the new graph it did so once.

The draft check sent 10 of 18 answers back for revision. Three failures became passes and no pass became a failure. Five of the seven passes were borderline. The test required nine passes. With thinking enabled, eight of 18 attempts reached the token limit without an answer.

With thinking enabled, the new graph and the shorter prompt, Qwen4 35B and Nemotron 120B each passed four of six questions in a single attempt. With the original prompt they passed one and two respectively.

## Walking the graph without a planner, v1 to v10

Gemma chose each retrieval step in the original. An answer took about 69 seconds on a T4 in this test. After the v1 to v5 design sketches, we tested routes proposed by FAISS and followed by Python.

| Version | What changed | Result | Decision |
| --- | --- | --- | --- |
| v6 | A small mixture-of-experts model selects one of four retrieval modes | Granite retrieved the required evidence for 1 of 12 two-link questions and LFM2 for 4. The target was 10. | Dropped |
| v7 | Python follows the five highest-ranked FAISS routes | Retrieved evidence for 17 of 24 new two-link questions against a target of 20. Passed 7 questions against 1 for plain RAG. | Used as a baseline |
| v7 with context cards | Group passages by character or item and describe their connection to the question | Passed 14 of 24 new two-link questions against 5 without cards. The target was 12. | Kept |
| Alternating context cards | Alternate characters, equipment and rules when filling the token budget | 15 of 24 against 14. One borderline grade decided the difference. | Dropped |
| v8 | Qwen identifies missing facts for a second search | In a preliminary test Qwen chose correctly in 19 of 51 trials and rarely stopped. | Design only |
| v9 | Allow routes through all edge types | Retrieved evidence for 18 of 24 new questions against 13 with v7. Both passed 8 of 24. | Met the retrieval target and became the baseline |
| v10 | Qwen lists facts before answering | Passed 7 of 24 against 6 with v9. Answers took 23 seconds against 7. | Dropped |

v9 passed 15 of 16 reference questions. With the original rubric, an omitted Psyche requirement would bring that to 13 or 14. The original passed 15. Generation and retrieval together took 7 seconds with v9 and 69 with the original.

## Tiered trial, 26 December

Twenty new questions, five per tier, one answer each on a T4.

| System | One link | Two links | Three links | Decisions | Total | Seconds per answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Plain RAG | 2/5 | 1/5 | 0/5 | 1/5 | 4/20 | 9 |
| Original | 2/5 | 2/5 | 0/5 | 0/5 | 4/20 | 90 |
| v9 | 2/5 | 2/5 | 0/5 | 0/5 | 4/20 | 6 |

All three systems passed 4 of 20. The one-link questions required applying a fact to a situation. All 15 failed three-link answers lacked a required fact. In 10 of 14 failed decision answers, the evidence was complete.

## Finding more facts, v11 to v13

| Version | What changed | Result | Decision |
| --- | --- | --- | --- |
| v11 | Reserve context space for names recognized in the graph | Retrieved all required facts for 2 of 10 new questions against 1 with v9. The target was 3 more than v9. | Dropped |
| v12, retrieval | Python runs a second search | 2 of 10 new three-link questions, tied with v9. The target was 5. | Dropped |
| v12, counting | Qwen extracts player values and Python counts | 0 of 5 new decisions, tied with v9. Retrieval found 9 of 27 required facts. | Dropped |
| v13 | Double the passage budget to 4,096 tokens | We estimated that the larger budget alone would recover few facts. | Tested later as part of the baseline |

## Supplying all required facts

We bypassed retrieval and supplied every required fact for 15 development decisions. These runs used a hosted full-precision model. An earlier 4-bit run scored 1 of 15 on the first condition.

| Condition | Decisions right, of 15 |
| --- | ---: |
| v9's prompt, facts only | 0 |
| v9's prompt, all 94 checks written out by hand | 8 |
| Qwen may call a comparison tool | 2 |
| Qwen must call the tool | 1 |
| Shorter, cleaner prompt | 1 |
| Reasoning first, verdict last | 1 |
| **Both together, the new prompt** | **6** |
| Worked example | 3 |
| One option at a time | 1 |
| Thinking enabled | 2 |
| New prompt, with 61 checks a general rule could write | 9, or 8 when graded again |
| New prompt, with 89 checks from one "needs X, has X" rule | 9 |

A check states a comparison explicitly, for example “118%, the set needs 125%, not met”. The new prompt gives five rules, places the question last and asks for the calculation before the verdict. When the comparison tool was optional, Qwen never called it in 45 attempts.

We considered generating 61 checks in Python (v14) or deriving 89 from one rule (v15). The extra checks showed no clear benefit. Neither version was built.

We tried 17 conditions on the same 15 questions and wrote prompts after reading them. The best scores may reflect how closely the prompts fit those questions.

## Selecting evidence for v16 and v17

The baseline combined v9, the new prompt, v11’s name lookup and a 4,096-token passage budget. We used the same 15 decisions and 16 reference questions.

| | v9 | v9, new prompt | Base |
| --- | ---: | ---: | ---: |
| Decisions right | 0/15 | 2/15 | 2/15 |
| Reference questions right | 13/16 | 15/16 | 13/16 |
| Needed facts found for the decisions | 27/73 | 27/73 | 56/73 |

The baseline fell short of four decisions. It retrieved twice as many required facts as v9, but relevant passages accounted for only about 10% of the text. Of 38 wrong decision answers, 15 lacked the deciding fact, 17 misread or omitted it or added a false claim, and 6 made a counting or comparison error. We deferred v14 because it addressed the smallest group.

Before running generation, v16 and v17 had to retain at least 45 of the baseline’s 56 facts within 1,200 tokens on average. Neither could lose a passage needed for a reference question.

| Version | How it cuts | Facts kept, of 56 | Tokens left | Reference questions that lost a passage |
| --- | --- | ---: | ---: | ---: |
| v16 | Qwen picks the passages it needs | 33 | 496 | 3 |
| v17 | Python replaces passages with short lines from the graph | 55 | about 3,000 | 1 |

Neither met all three conditions, so we stopped before generation. v16 often dropped one side of a comparison. v17 shortened individual passages but still had about 50 per question.

## Reranking in v18

v18 followed all graph edges from named entities and added the game rules and banner pages. This produced about 457 candidates per question and covered all 73 required facts. A 0.6B cross-encoder (`bge-reranker-v2-m3`) ranked the candidates. The top 1,200 tokens had to retain 45 of 73 facts and all passages needed for the reference questions.

| What the reranker reads beside the question | Facts kept, of 73 | Tokens left | Reference questions that lost a passage |
| --- | ---: | ---: | ---: |
| The passage and its graph links (the design) | 36 | 1,193 | 1 |
| The passage alone | 41 | 1,193 | 1 |

Neither configuration met the target, so we stopped before generation. Of 37 facts missed when the reranker saw graph links, 25 ranked too low even for a 4,800-token budget. Most came from basic character or item pages. A character’s element or class can decide a recommendation even when the question doesn’t mention it. We didn’t train the reranker further.

The baseline reserved a place for each named character or item. Restoring that step after seeing the scores recovered 50 of 73 facts, though one reference question still lost a passage. We tested that change separately below.

On a T4, reranking took 3.0 seconds per question and peaked at 1.4 GB of memory. The estimate for a Colab CPU was about seven minutes.

The 2026-12-26 snapshot adds graph edges from Phase Transition to each element. Earlier runs used the unchanged 2026-12-22 snapshot.

### v18 with each named page first

This version reserves space for named pages before filling the remaining budget by score. We selected it after examining its results on these questions. Qwen then answered all 31 questions three times. Graders reviewed those answers alongside anonymized v9 answers with the new prompt.

| Version | Decisions right, of 15 | Reference questions right, of 16 | Decision facts that reached Qwen, of 73 |
| --- | ---: | ---: | ---: |
| v9 with the new prompt | 1 | 15 | 27 |
| v18 with named pages first | 4 | 11 | 50 |

v18 met the target of four decisions but missed the target of 14 reference questions. Wrong answers caused by missing evidence fell from 27 to 13. Four reference questions failed despite complete evidence. Only P02 failed on every attempt. P03 and M03 missed a detail twice. Similar passages alone don’t explain the drop. v9 had more of them for P02 and passed.

### v19 retrieval

v19 reserves half of its 2,048-token budget for passages in v9’s order. Named pages come next. The v18 reranker fills the remaining space. We kept the targets of four decisions and 14 reference questions.

| Version | Decisions right, of 15 | Reference questions right, of 16 | Decision facts that reached Qwen, of 73 |
| --- | ---: | ---: | ---: |
| v9 with the new prompt | 2 | 15 | 27 |
| v19 | 2 | 14 | 59 |

v19 passed 14 reference questions but only two decisions. Correct individual decision answers rose from 4 to 9 of 45. Failures attributed mainly to invented facts fell from 14 to 2. In 24 of 36 failures, Qwen chose the right option but omitted or misstated a reason. The gap from v18’s four passes was sensitive to individual answers. On two questions v19 had every fact, and one sentence in one attempt decided the grade.

This test reused questions we had planned to retire. We already knew the scores of both versions that contributed to v19.

### v19 against v9 on two-link questions

Both versions answered the 48 two-link questions from the v9 and v10 tests with the new prompt. Each had three attempts per question. The graders saw the answers together without version names. We required six more passes than v9.

| Version | Right, of 48 | First set, of 24 | Second set, of 24 | Questions with every needed passage, of 48 |
| --- | ---: | ---: | ---: | ---: |
| v9 with the new prompt | 17 | 10 | 7 | 21 |
| v19 | 23 | 14 | 9 | 29 |

v19 met the threshold exactly. In seven of its eight wins, it retrieved a required passage that v9 missed. Reranking added 2.7 seconds per question on a T4.

On a Colab CPU, v9 retrieved two passages it missed on the test machine, possibly because the quantized MiniLM model rounds differently on different processors. With those passages v9 passed both questions. We estimated that the lead would narrow to about five. We also designed the named-page step after reviewing v9’s errors on the second set. The larger gain came on the first set.

### Testing a fixed decision procedure

We asked Qwen to list the options, compare each requirement with the player’s state, calculate any shortfall and explain the deciding condition. We supplied all facts for the 15 development decisions. Graders reviewed both prompts together without labels. The new procedure needed three more passes than the current prompt.

| Prompt | Decisions right, of 15 | Answers right, of 45 | Ran into the length cap |
| --- | ---: | ---: | ---: |
| Current prompt | 6 | 16 | 1 |
| Fixed procedure | 4 | 14 | 3 |

The fixed procedure missed the threshold, so we didn’t build v20. Qwen sometimes completed the steps but left the deciding reason out of the answer. Twice it reached the token limit while listing options. The difference between six and four passes was too small to distinguish the prompts under the rule.

### Testing other generators

We supplied the same prompt and required facts to three other small models and one larger model. The assignment limits the generator to 9B, so the 35B model served only as a comparison. Granite replaced Nemotron Nano 9B when the host dropped it. Graders reviewed the shuffled answers without model names. A replacement needed three more passes than Qwen3.5 9B.

| Model | Decisions right, of 15 | Answers right, of 45 | Right pick, of 15 | Ran into the length cap |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5 9B | 6 | 18 | 13 | 1 |
| Ministral 3 8B | 2 | 7 | 12 | 0 |
| Granite 4.2 8B | 1 | 6 | 10 | 9 |
| Llama 3.1 8B | 0 | 0 | 6 | 10 |
| Qwen4 35B-A3B, ceiling only | 10 | 29 | 13 | 1 |

No eligible model reached the target. Qwen3.5 9B had the highest score among the small models, though the prompt was written around its errors. The 35B model passed 10 of 15. Rejecting every close call would give the 9B four passes and the 35B six.

## Before the final run

On 27 December we froze the code, prompt, data and settings for v19. At that point we had yet to try it on new questions, three-link questions or the T4 with the Q8 file. These were the main issues from development.

| Cause of wrong decisions | Evidence |
| --- | --- |
| The search misses facts | v9 brought 27 of the 73 facts the 15 decisions need, v19 brings 59 |
| Too much irrelevant text | Over all 31 questions, about 93% of the words v9 passes to Qwen belong to passages the question does not need |
| Qwen misuses facts it has | With exactly the needed facts, the best prompt got 6 of 15 |
| Right pick, wrong reason | 24 of v19's 36 wrong decision answers had the right pick |

v19 retrieved 59 of 73 required facts against v9’s 27, but both passed only 2 of 15 decisions.

## Final run

On 27 December, four systems ran on the same T4 with [20 new questions](final-run/questions.json) and [rules set in advance](final-run/rules.md). Each system generated three answers per question. Nine of the 240 attempts reached the token limit and failed automatically. Five separate Claude sessions graded the remaining 231 answers without system labels. A question passed if at least two attempts passed.

| Questions right, of 5 | Plain RAG | Original | v9, new prompt | Frozen v19 |
| --- | ---: | ---: | ---: | ---: |
| One link | 4 | 5 | 5 | 4 |
| Two links | 2 | 2 | 4 | 5 |
| Three links | 1 | 1 | 2 | 1 |
| Decisions | 0 | 0 | 0 | 0 |
| Of 20 | 7 | 8 | 11 | 10 |

v19 passed five two-link questions against two for the original. The gap met the within-tier threshold of three. No overall gap reached six questions. Plain RAG and the original first fell below three passes at two links. v9 and v19 did so at three.

No system passed a decision. v19 had every needed passage for two of the five and got both wrong.

RAGAS scored the 15 factual questions with the judge and script of the earlier evaluation.

| RAGAS mean over 15 questions | Plain RAG | Original | v9, new prompt | Frozen v19 |
| --- | ---: | ---: | ---: | ---: |
| Context relevance | 0.7167 | 0.7333 | 0.8000 | 0.9333 |
| Faithfulness | 0.8465 | 0.9176 | 0.8847 | 0.8556 |
| Answer relevancy | 0.5313 | 0.5302 | 0.6056 | 0.5573 |

The rules treat gaps below 0.05 as inconclusive. v19 had the highest mean context relevance. The original had the highest mean faithfulness. The rubric checks correctness separately.

The original took about 120 seconds per question, mostly in Gemma’s planning steps. Plain RAG took about 10 seconds and v9 about 16. v19 generation took about as long as v9 generation. The final run didn’t time v19 retrieval separately. Its reranker added about three seconds in an earlier test. See [benchmark timings](final-run/results.md).

## Larger generators on the same evidence

These comparisons used criteria set before grading. The app kept Qwen3.5 9B. With all required facts supplied, no model passed all 15 development decisions.

| Size | Model, better arm | Decisions right, of 15 |
| ---: | --- | ---: |
| 9B | Qwen3.5 9B | 6 |
| 26B | Inkling 2 Mini, thinking | 10 |
| 30B | Nemotron 3.5 Lightning, thinking | 5 |
| 33B | Laguna XS 2.1, thinking | 3 |
| 35B | Qwen4 35B | 11 |
| 120B | Nemotron 3.5 Super, thinking | 11 |
| 284B | INTELLECT-4, thinking | 14 |
| 552B | DeepSeek V4.1 Flash 1214, thinking | 13 |
| 1,020B | MiMo V2.6 Pro, thinking | 13 |

Three larger models also answered the 20 benchmark questions with the saved prompts and passages from each system. Graders reviewed the 9B responses again in the same anonymized batch. The v9 and v19 totals each rose by one compared with the published grades.

| Questions right, of 20 | Plain RAG | Original | v9, new prompt | Frozen v19 |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5 9B | 7 | 8 | 12 | 11 |
| Nemotron 3.5 Super 120B | 11 | 12 | 14 | 16 |
| INTELLECT-4 284B | 11 | 12 | 12 | 12 |
| DeepSeek V4.1 Flash 552B | 11 | 12 | 14 | 16 |

No gain reached the six-question threshold. The next table groups results by whether retrieval supplied all required passages. It counts each question once per system.

| Questions right, summed over the four approaches | Complete evidence, out of 42 | Incomplete evidence, out of 38 |
| --- | ---: | ---: |
| Qwen3.5 9B | 29 | 9 |
| 120B | 42 | 11 |
| 284B | 40 | 7 |
| 552B | 42 | 11 |

The 120B and 552B models passed all 42 cases with complete evidence. The 9B passed 29. With incomplete evidence the two larger models each passed 11 of 38 against 9 for the 9B. On v19 decisions the 9B passed one of five and the two larger models each passed four.

INTELLECT-4 returned 56 empty or truncated responses out of 240. The larger models used reasoning while the 9B had it disabled. Nemotron 3.5 Super 120B also served as the RAGAS judge. Eight models returned no answers, including seven between 320B and 2,800B. See the [size comparison](final-run/bigger-models.md) and [results by retrieval system](final-run/stronger-writers.md).

## Data behind v19

The [ETL](../v19/etl/ETL.md) starts with records parsed on 19 December because the repository excludes the HTML cache. Two clean builds used saved model responses and matched all ten reference files. On 27 December, two Colab runs also produced identical vectors.

Qwen3.5 9B and Qwen4 35B disagreed on 28 of 291 descriptions. Claude resolved those cases and corrected a team shield both missed in Gratia’s Skill.

On 27 December, Nemotron 3 Super 120B supplied a third vote for the 28 disagreements. The [voting protocol](../v19/etl/RULE_120B.md) set a threshold of 85 matches.

| Team effects right, of the 96 that Claude listed | |
| --- | ---: |
| Claude's choices, the frozen v19 | 92 |
| Qwen4 35B alone | 85 |
| Vote of the three models | 83 |

The vote fell short. Compared with Qwen4 35B alone, it corrected three effects and introduced five errors where Nemotron agreed with Qwen3.5 9B. v19 retained the 29 overrides. Claude wrote both the overrides and the 96 reference labels, which limits what the 92 matches tell us.

## Conclusion

The assignment capped the generator at 9B and ruled out fine-tuning. None of the eligible models we tried gave reliable recommendations, even with the required facts supplied.

| Part | What was tried | Best result |
| --- | --- | --- |
| Graph | Regular expressions, three models as extractors, and two of them combined | Team effects right rose from 31 to 92 of 96. Passed answers to the six failed questions rose from 0 to 3 of 18 |
| Search | A model that picks the route, FAISS routes walked by Python, routes from every kind of link, name recognition, a second round, more room, and a reranker of the BERT type | v19 brings 59 of 73 needed facts, against 27 for v9 |
| Amount of text | Qwen picks its passages, short lines from the graph, best-scoring passages only | None met its bar. Each lost a passage for at least one reference question |
| Prompt | 18 ways of asking on the 15 decisions with every fact given, among them worked examples, tables, one option at a time, thinking, tools and a fixed procedure | From 0 to 6 of 15 without checks |
| Python checks | Counting by Python was built (v12). Checks from general rules were tested written out by hand | 0 of 5 for v12, 8 or 9 of 15 for the handwritten checks |
| Writer | Four models of 9B or smaller, with the same facts and prompt | Qwen3.5 9B with 6 of 15, the others 2, 1 and 0 |

We built and tested ten of the versions numbered v1 to v20. The other ten remained designs. Four additional tests covered context cards, alternating cards, the baseline and v18 with named pages first.

With retrieval enabled, the best decision score was 4 of 15. That version lost four reference questions. From v9 onward, versions that preserved reference performance passed at most 2 of 15 decisions.

On the 20 new questions v19 passed all five two-link questions against two for the original. The overall difference was two questions. No system passed a decision question.

Supplying 61 handwritten checks raised Qwen’s score from 6 to 8 or 9 of 15. We didn’t implement automatic checks in v14. Only 6 of 38 wrong answers with baseline retrieval involved counting or comparison errors. Checks written for particular questions risked fitting the test.

The larger generators helped most when retrieval supplied every required passage. With complete evidence the 120B and 552B each passed 42 of 42 cases against 29 for the 9B. With missing passages the gap narrowed to 11 of 38 against 9.

### What others found

| Finding here | Published finding | How that setting differs |
| --- | --- | --- |
| With every needed fact, Qwen3.5 9B still gets 9 of 15 decisions wrong | With the right passage in front of it, Qwen2.5 7B gets 14.6% on questions it cannot answer alone, and 61% of its failures ignore the passage [1] | Short fact questions, exact match, an older Qwen |
| 24 of v19's 36 wrong decision answers have the right pick and a missing or false reason | Between 50% and 69% of right answers from three models of 7B to 8B rest on flawed reasoning [2] | Mathematics, multi-hop and common-sense questions |
| Qwen's own steps before the answer did not close the gap, and a fixed procedure did not help (4 against 6 of 15) | Checking itself moves a 13B model from 37.2% to 37.5% and a 7B model from 36.3% to 36.7%. With GPT-4 as the checker they reach 41.4% and 42.5% [3] | Mathematics, models trained to correct themselves |
| One general procedure for every question did not help | Written instructions raise small models by 9.4, 7.9 and 5.1 points on three tests [4] | GPT-5 wrote the instructions, one for each group of similar questions |

The first two studies describe similar failure modes. The last two used larger models for assistance. None tested game recommendations, so the comparison is indirect.

### What these results cannot show

- We repeatedly used 15 development decisions and revised prompts after reading the errors. The five new decisions in the final run all failed.
- Most scores of the last two days come from a hosted Qwen3.5 9B in full precision, not from our Q8 file.
- Claude graded the answers. Many grades were close calls.
- Qwen4 35B and Qwen3.5 9B extracted effects for v9 and v19. Claude reviewed 29 descriptions. We applied the 9B limit to the generator.
- These results cover only the models, prompts and retrieval designs tested here.

### References

1. S. Pandey, "Can Small Language Models Use What They Retrieve? An Empirical Study of Retrieval Utilization Across Model Scale," 2026, arXiv:2603.11513.
2. L. Advani, "When Small Models Are Right for Wrong Reasons: Process Verification for Trustworthy Agents," 2026, arXiv:2601.00513.
3. Y. Zhang, M. Khalifa, L. Logeswaran, J. Kim, M. Lee, H. Lee, and L. Wang, "Small Language Models Need Strong Verifiers to Self-Correct Reasoning," in Findings of the Association for Computational Linguistics: ACL 2024, 2024, pp. 15637–15653, doi: 10.18653/v1/2024.findings-acl.924.
4. K. Alkiek, D. Jurgens, and V. Vydiswaran, "Big Reasoning with Small Models: Instruction Retrieval at Inference Time," 2025, arXiv:2510.13935. A later version is titled "Instruction Retrieval at Inference Time for Small Language Models" and gives 10.6 points for the medical test.
