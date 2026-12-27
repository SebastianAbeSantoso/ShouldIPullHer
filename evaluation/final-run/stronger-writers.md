# How larger generators used the same evidence

On 27 December 2026 we tested whether changing the generator could resolve the errors in the [final run](results.md). The comparison used the same 20 questions, passages and prompts for each retrieval system. Each generator had three attempts. A question passed if at least two attempts met the rubric.

Nemotron 3.5 Super 120B and DeepSeek V4.1 Flash 552B each passed all 42 cases with complete evidence. Qwen3.5 9B passed 29. With incomplete evidence, the two larger models each passed 11 of 38 cases and Qwen passed 9. Each case pairs one question with one retrieval system.

The comparison rules were set before generation. The app still uses Qwen3.5 9B and the published benchmark scores haven’t changed.

## Questions passed out of 20

The four counts in parentheses cover one link, two links, three links and decisions. Each tier has five questions.

| Generator | Plain RAG | Original | v9, new prompt | Frozen v19 |
| --- | --- | --- | --- | --- |
| Qwen3.5 9B | 7 (4, 2, 1, 0) | 8 (5, 2, 1, 0) | 12 (5, 4, 2, 1) | 11 (4, 5, 1, 1) |
| Nemotron 3.5 Super 120B | 11 (5, 3, 1, 2) | 12 (5, 2, 3, 2) | 14 (5, 4, 2, 3) | 16 (5, 5, 2, 4) |
| INTELLECT-4 284B | 11 (5, 3, 1, 2) | 12 (5, 2, 3, 2) | 12 (5, 4, 2, 1) | 12 (5, 5, 1, 1) |
| DeepSeek V4.1 Flash 552B | 11 (5, 3, 1, 2) | 12 (5, 2, 3, 2) | 14 (5, 4, 2, 3) | 16 (5, 5, 2, 4) |

The same graders reviewed the 9B answers again alongside the new ones. They agreed with the earlier grades on 227 of 231 answers. Four previously rejected answers passed. The original benchmark totals were 7, 8, 11 and 10.

## Results by evidence coverage

| Generator | Plain RAG | Original | v9 | v19 | All four together |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Complete evidence** | of 9 | of 12 | of 9 | of 12 | of 42 |
| Qwen3.5 9B | 6 | 8 | 7 | 8 | 29 |
| 120B | 9 | 12 | 9 | 12 | 42 |
| 284B | 9 | 12 | 8 | 11 | 40 |
| 552B | 9 | 12 | 9 | 12 | 42 |
| **At least one was missing** | of 11 | of 8 | of 11 | of 8 | of 38 |
| Qwen3.5 9B | 1 | 0 | 5 | 3 | 9 |
| 120B | 2 | 0 | 5 | 4 | 11 |
| 284B | 2 | 0 | 4 | 1 | 7 |
| 552B | 2 | 0 | 5 | 4 | 11 |

The last column counts the same 20 questions under four retrieval systems. These 80 cases share questions. Every remaining error by the 120B and 552B models occurred in a case with incomplete evidence.

## Interpreting the thresholds

The largest gains were four questions for plain RAG, four for the original, two for v9 and five for v19. None reached the preset threshold of six. Under the protocol this pointed to retrieval as the limiting factor. The breakdown above also shows 13 failures by the 9B on complete evidence. The protocol set no separate threshold for that breakdown.

The decision tier did meet its threshold of three. With v19, both the 120B and 552B passed four of five decisions against one for the 9B.

Using v19’s published score of 10 as the baseline would make 16 a gain of six. The comparison requires the same graders for both rows, so the baseline is 11 and the gain is five.

## Scores across retrieval systems

v9 had the highest total with the 9B generator. v19 had the highest total with the 120B and 552B generators. The two systems differed by only two questions with those models. v19 led the original by four and plain RAG by five. With the 284B generator, all four systems finished within one question of each other.

## Predictions and observations

| Prediction | Observation |
| --- | --- |
| All three larger models improve on complete evidence, including decisions | All four systems improved. |
| Scores change little when evidence is incomplete | Changes ranged from two fewer passes to one more. |
| All four systems improve overall | The largest gains ranged from two to five. v9’s total stayed the same with the 284B model. |
| v19 and the original gain the most | v19 gained five. The original and plain RAG each gained four. |

## Truncated and empty answers

These counted as failures. INTELLECT-4 returned 56 truncated or empty answers out of 240. Plain RAG accounted for 20, the original 9, v9 14 and v19 13. The 120B and 552B models returned none. The 9B returned 9 of 240, three with v9 and six with v19.

## Close calls

Each cell shows questions passed if graders reject all close calls, followed by the count if they accept all of them.

| Retrieval | 9B | 120B | 284B | 552B |
| --- | ---: | ---: | ---: | ---: |
| Plain RAG | 7 / 9 | 11 / 11 | 11 / 11 | 11 / 11 |
| Original | 8 / 11 | 12 / 12 | 11 / 12 | 12 / 12 |
| v9 | 11 / 12 | 13 / 14 | 12 / 13 | 13 / 15 |
| v19 | 10 / 13 | 15 / 16 | 12 / 15 | 14 / 16 |

Z403 is sensitive to grading. Several passing answers mention Feys’s healing but omit her shield. Graders treated the shield as a secondary detail.

## Limits

- The prompts were written for Qwen3.5 9B. v9 and v19 also used a different prompt from plain RAG and the original, so comparisons between those pairs include both prompt and retrieval changes.
- The larger models used reasoning and could generate up to 16,384 tokens. The 9B ran without reasoning and had a shorter output limit. These differences make the effect of parameter count hard to isolate.
- Nemotron 3.5 Super 120B also served as the RAGAS judge.
- Claude wrote the questions and graded the answers. Each tier contained only five questions.

