# Generator size and answer quality

On 27 December 2026 we tested whether larger generators could answer correctly with the same evidence as Qwen3.5 9B. We set the criteria before the run. The app still uses Qwen3.5 9B.

A model had to pass all 15 development decisions with the required facts supplied, then every benchmark question for which v19 retrieved all required passages. A pass required two correct answers in three attempts. The pick column counts the main choice regardless of the explanation.

## Development decisions with all required facts

INTELLECT-4 (284B) passed 14 of 15 decisions. All four models of 120B or larger picked the right option on every decision with reasoning enabled. Their remaining errors involved missing conditions or misread numbers.

| Size | Model | Thinking off | Thinking on | Correct picks (best setting) | Correct answers (best setting) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 9B | Qwen3.5 9B | **6** | not run | 13 | 15 of 45 |
| 26B | Inkling 2 Mini | 0 (see below) | **10** | 12 | 26 of 45 |
| 30B | Nemotron 3.5 Lightning | 2 | **5** | 13 | 16 of 45 |
| 33B | Laguna XS 2.1 | 2 | **3** | 12 | 13 of 45 |
| 35B | Qwen4 35B | **11** | 9 | 13 | 30 of 45 |
| 120B | Nemotron 3.5 Super | 9 | **11** | 15 | 34 of 45 |
| 284B | INTELLECT-4 | can't be switched off | **14** | 15 | 36 of 45 |
| 552B | DeepSeek V4.1 Flash 1214 | 9 | **13** | 15 | 35 of 45 |
| 1,020B | MiMo V2.6 Pro | not run | **13** | 15 | 35 of 45 |

The 30B and 33B models scored at or below the 9B. The 26B model passed 10 with reasoning enabled. The preset threshold for this set was three questions. The 35B, 120B, 284B, 552B and 1,020B models cleared that threshold against the 9B. The 284B also cleared it against the 35B and 120B.

### Why every model missed K05

K05 asks which Motive to use for Gratia. Most models chose the right one and correctly compared 4.5% with 5%. The rubric also required them to explain that Heart Rate needs healing and Gratia’s kit provides none. That condition cost INTELLECT-4 its only miss. Accepting the percentage comparison would give it 15 of 15, but the issue surfaced after grading. The recorded score remains 14.

### Grading and availability

In table order, accepting every close call gives 9, 11, 9, 7, 11, 11, 14, 13 and 13 for each model’s better configuration. Rejecting all of them gives 4, 8, 4, 0, 9, 8, 12, 12 and 10.

Truncated and empty responses counted as failures. Inkling continued to reason with thinking disabled and lost 43 of 45 attempts. It lost 12 with thinking enabled. INTELLECT-4 lost 6. Other models lost 0 to 3.

The graders reviewed saved 9B and 35B answers again alongside the new answers. The scores were 6 and 11, compared with 6 and 10 in the earlier test. The 120B model also served as the RAGAS judge.

Eight models returned no answers. The table excludes GLM 5.3 Flash 320B, MiniMax M3.1 Flash 428B, Nemotron 3 Ultra 550B, Inkling 2 Small 594B, Step 5 600B, GLM 5.3 753B, Kimi K3.1 Pro 2,800B and Nemotron 3.5 Bolt E4B 8B. Three other 8B models had scored 0, 1 and 2 of 15 in earlier tests.


## Benchmark questions with v19 retrieval

Every model received the prompts from the [final run](results.md), including irrelevant passages. v19 retrieved all required passages for 12 of 20 questions.

| Size | Model | Of 20 | One link, two, three, decisions | With every passage, of 12 | Cut or empty, of 60 |
| ---: | --- | ---: | --- | ---: | ---: |
| 9B | Qwen3.5 9B | 11 | 4, 5, 1, 1 | 8 | 6 |
| 26B | Inkling 2 Mini, thinking | 15 | 5, 5, 1, 4 | **12** | 12 |
| 30B | Nemotron 3.5 Lightning, thinking | 14 | 5, 5, 1, 3 | 11 | 4 |
| 33B | Laguna XS 2.1, thinking | 12 | 5, 5, 1, 1 | 10 | 4 |
| 35B | Qwen4 35B, no thinking | 15 | 5, 5, 2, 3 | 11 | 1 |
| 120B | Nemotron 3.5 Super, thinking | 16 | 5, 5, 2, 4 | **12** | 0 |
| 284B | INTELLECT-4, thinking | 12 | 5, 5, 1, 1 | 11 | 13 |
| 552B | DeepSeek V4.1 Flash 1214, thinking | 16 | 5, 5, 2, 4 | **12** | 0 |
| 1,020B | MiMo V2.6 Pro, thinking | 16 | 5, 5, 2, 4 | **12** | 0 |

The 26B, 120B, 552B and 1,020B models passed all 12 questions with complete evidence. The 30B, 33B, 35B and 284B models each missed one or two decisions.

The highest total was 16. No model passed Z301, Z302, Z303 or Z402. Each prompt lacked a required passage.

The same graders scored the 9B at 11 in this comparison. Its published result remains 10. The largest overall gain was five questions, below the threshold of six. In the decision tier, the 26B, 120B, 552B and 1,020B models passed four questions against one for the 9B. That difference met the tier threshold of three.

The 35B model ran through NVIDIA for this test and OpenRouter for the development decisions.

## Did any model meet both criteria?

No model passed all 15 development decisions. Four passed the second test on complete evidence. Even the largest model tested, at 1,020B, missed questions when v19 omitted required passages.
