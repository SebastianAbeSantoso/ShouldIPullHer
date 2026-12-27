# Benchmark results, 27 December 2026

Four systems answered the same [20 questions](questions.json) in a single T4 session from 12:33 to 2:27 PM. Each system retrieved passages once per question and generated three answers. Nine of the 240 attempts reached the token limit and failed automatically. Five separate Claude sessions graded the remaining 231 answers without system labels. The mapping from answer IDs to systems was opened after grading. The [rules](rules.md) were set in advance. The benchmark results did not change the choice of v19.

## Questions passed

A question passed if at least two of its three answers met the rubric. Each tier contained five questions.

| Tier | Plain RAG | Original | v9, new prompt | v19 (frozen) |
| --- | ---: | ---: | ---: | ---: |
| One link | 4 | 5 | 5 | 4 |
| Two links | 2 | 2 | 4 | 5 |
| Three links | 1 | 1 | 2 | 1 |
| Decisions | 0 | 0 | 0 | 0 |
| **Of 20** | **7** | **8** | **11** | **10** |
| Factual only, of 15 | 7 | 8 | 11 | 10 |
| Single answers right, of 60 | 20 | 26 | 31 | 31 |
| Limit (first tier under 3 of 5) | Two links | Two links | Three links | Three links |

## Where the systems differed

On two-link questions, v19 passed five and the original and plain RAG each passed two. That gap met the preset threshold of three questions within a tier. v19 passed one more two-link question than v9 but one fewer question overall.

Across all 20 questions, the largest gap was four. The rules required six to distinguish systems overall. v19’s two-question lead over the original fell below even the three-question threshold for a tentative lead.

No system passed a decision question. Only one of 60 individual answers passed, the original’s response to Z401. Scoring the choice alone would give plain RAG 2 of 5, the original 3, v9 1 and v19 2. The explanations often omitted the deciding condition or gave a false reason.

Before the run, we expected plain RAG to fall below three correct answers at two links and the other systems at three. The original reached that limit one tier earlier than expected. The predicted advantage for v19 over v9 at two links was one question. All four failed the decision tier as expected.

## Which questions changed the result?

| Compared | Won | Lost |
| --- | --- | --- |
| v19 against the original | Z201, Z204, Z205, Z304 | Z105, Z303 |
| v19 against v9 | Z205 | Z105, Z303 |
| v19 against plain RAG | Z102, Z201, Z204, Z205 | Z105 |
| v9 against the original | Z201, Z204, Z304 | none |
| Original against plain RAG | Z102, Z303 | Z304 |

- On Z105, v19 identified the trigger and stack count in all three attempts. Two answers attributed the amount to card level or rarity. It depends on Attunement. Both were marked as close calls.
- On Z303, v19 missed the passage with the required number. All three answers reached the token limit while looking for it.

## Evidence coverage

| | Plain RAG | Original | v9 | v19 |
| --- | ---: | ---: | ---: | ---: |
| Questions with every needed passage, per tier | 5, 3, 0, 1 | 5, 2, 3, 2 | 5, 1, 1, 2 | 5, 4, 1, 2 |
| Needed passages found, per tier | 5 of 5, 6 of 10, 6 of 13, 10 of 26 | 5 of 5, 7 of 10, 8 of 13, 15 of 26 | 5 of 5, 6 of 10, 8 of 13, 10 of 26 | 5 of 5, 9 of 10, 8 of 13, 19 of 26 |
| Right although a listed passage was missing | Z304 | none | Z201, Z203, Z204, Z304 | Z201, Z304 |

For the correct answers in the last row, another passage or context card supplied the same information. Missing facts were common in three-link failures. On two decision questions, v19 retrieved all the listed passages and still failed both.

## RAGAS on 15 factual questions

RAGAS 0.2.15 scored the seed 17 answers to the 15 factual questions for each system. Nemotron 3.5 Super 120B judged through NVIDIA NIM with reasoning off. Answer relevancy also used MiniLM. All 180 scores were finite. The five decision questions used the rubric alone.

| Mean | Plain RAG | Original | v9 | v19 |
| --- | ---: | ---: | ---: | ---: |
| Context relevance | 0.7167 | 0.7333 | 0.8000 | **0.9333** |
| Faithfulness | 0.8465 | **0.9176** | 0.8847 | 0.8556 |
| Answer relevancy | 0.5313 | 0.5302 | **0.6056** | 0.5573 |

v19 had the highest mean context relevance. The original had the highest mean faithfulness. v9’s mean answer relevancy was 0.6056 against 0.5573 for v19. That gap fell below the preset 0.05 threshold.

Faithfulness measures support in the supplied passages. An answer can follow those passages and still miss the fact the question asks for. The rubric determines correctness.

## Seconds per question on the T4

| | Plain RAG | Original | v9 | v19 |
| --- | ---: | ---: | ---: | ---: |
| Finding passages, median | 3.3 | 114 | 0.8 | Not timed in this run. The reranker added 2.7 s per question in an earlier test |
| Writing the answer, median | 6.8 | 6.3 | 15.0 | 15.1 |

The v9 and v19 prompts ask Qwen to work through the question before answering. The original spent most of its time on Gemma’s retrieval steps. The benchmark didn’t time v19 retrieval separately.

## Grading notes

- No grader used grade `b`, which allows an omitted side detail. No grader flagged a reference as wrong.
- Plain RAG, the original, v9 and v19 had 5, 6, 7 and 10 close calls respectively. Accepting every close call gives totals of 9, 11, 12 and 13 out of 20. Rejecting all of them gives 7, 8, 11 and 10.
- Six v19 answers reached the token limit (Z303 three times, Z304, Z401 and Z402). Three v9 answers did too (Z302, Z305 and Z401). All counted as failures. Plain RAG and the original stayed within the limit.
- On Z402, five answers chose the right character but gave only half the reason. On Z403, five chose the right pair but described a character as a healer before the player had unlocked her healing.

## Limits

One question changes a tier score by 20 percentage points. Claude wrote the questions, set the grading criteria and graded the answers. Players haven’t verified the grades. Plain RAG and the original used a different prompt from v9 and v19. Only the v9 and v19 comparison holds their prompt constant while varying retrieval.

The saved files include [answers and passages](answers.json), the [system key](key.json), [grades](grades.json) and [RAGAS scores](ragas.json).
