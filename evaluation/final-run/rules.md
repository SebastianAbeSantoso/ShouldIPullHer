# Benchmark protocol, 27 December 2026

The protocol below was written before the run, before the developers saw the questions. It retains the original file names. `soal_akhir.json` is now [questions.json](questions.json), and `beku-v19/kotak` is [v19/kotak](../../v19/kotak/).

**It starts only on Abe's own yes.** It needs the laptop with Chrome, one Colab T4 session, about two hours and roughly 2.5 units (estimate). No OpenRouter. *Added later the same night, still before the run: RAGAS and a possible new version, v19b. See "Added before the run" below, which also has the new time estimate.*

## What runs
Four systems on the same 20 locked questions (soal-akhir/soal_akhir.json, sha256 `c391f3741856e50c2fcdce9c513251ae40bd2e9a7592efac45108b489264a6b5`).

| Name | What it is |
| --- | --- |
| Plain RAG | FAISS only, the original's prompt, commit be150c2 |
| Original | The system in the repository, commit be150c2, with Gemma's steps |
| v9 | v9 with the new prompt, as a reference |
| v19 | Frozen on Dec 27, beku-v19/DAFTAR.md |

- One session, one machine: all four search there, because the small search model can order passages differently on another processor. Then one server with Qwen3.5 9B Q8 writes for all four.
- One search per question and system, then three tries at the answer: seeds 17, 18, 19, temperature 0.2, at most 2,048 tokens. Passages take at most 2,048 tokens in all four.
- Script: beku-v19/kotak/go_akhir.sh. It stops if a frozen file or the questions differ from their hashes. It first repeats two old questions with the original (F03, T04) and one old scoring check, to show that the setup still works.
- Plain RAG and the original keep their old prompt, since that is what they are. So a gap between them and v19 comes from search and prompt together. v9 has v19's prompt, so v9 against v19 shows the search alone.

## The tiers, five questions each
One link (a plain fact), two links, three links, decisions. The tier is the shortest number of links in the game data, counted by check.py.

## Grading
- 240 answers in one mix without names, brackets with sources removed, whole questions per grader, by separate Claudes that saw neither the code nor the earlier results. Grades are saved before the key is opened.
- Right: every "must" is met, no "fails" applies, no false game fact. "b", right with only an unasked side detail missing, counts as right and is reported. A bonus that needs a rank the player doesn't have is wrong unless the rank is named. A right pick without its deciding reason is wrong, for every system.
- An answer that has only one of two things asked for is wrong.
- Cut, empty or failed answers are wrong. An answer that asks back counts by what it says. If the app would have held an answer back for a bad source, its text is still graded, and the number is reported.
- A question is right when at least two of its three tries are.

## How it's read
- **A system's limit is the first tier where it gets fewer than 3 of 5.**
- Within a tier only a gap of 3 or more is called clear.
- Over all 20, a lead of 6 or more questions is called clear, 3 to 5 a lead that can be luck, less than 3 no difference. The questions won and lost are listed one by one.
- Also reported per tier: how often every needed passage reached Qwen, so that a search limit and a reading limit can be told apart, and seconds per question. A missing passage is looked at by hand first, because another passage may say the same.

Expected, written down now: plain RAG drops at tier 2, the original and v9 at tier 3, v19 at tier 3 with more right in tier 2 than v9, and all four fail tier 4. If it comes out differently, it is reported as it is.

## After it
No version changes because of this result, and no question is taken out after its answers are seen. If the checker or a grader finds a wrong reference, the question is reported and left out for all four. If the session breaks, the same files run again and finished answers are kept.

## Added before the run (Dec 27, 2026, about 2:40 AM)
Written after the freeze, before anyone on the code has read a question and before any final answer exists. The lecturer asked for RAGAS, and the rules above didn't have it.

### RAGAS
Done the same way as the table in the report, so the numbers can stand next to it.

- **Which answers:** tiers 1 to 3 (15 questions), all four systems, seed 17. That is 60 answers. Decisions stay out, as in the report: they are graded by the rules above only.
- **What is scored:** the question, the answer the player sees without source brackets, and the text Qwen got to read. For v9 and v19 that text is their cards, one card per item.
- **Metrics:** context relevance, faithfulness and answer relevancy, one mean per system and metric. An answer that is empty or that the judge can't score is left out of the mean, and the count is reported.
- **Judge:** Nemotron 3.5 Super 120B (`nvidia/nemotron-3.5-super-vl-120b-a12b`) through NVIDIA NIM, reasoning off, ragas 0.2.15, with MiniLM for answer relevancy. The scoring script is the one from commit be150c2, unchanged. This judge took no part in making the graph's data. If the 120B vote is used, that is another model (Nemotron 3 Super 120B, from the same maker).
- **Cost:** no OpenRouter credit. NVIDIA's key is free to use within its request limits. About 420 calls to the judge, 7 per answer as in the earlier benchmark.
- **Script:** `siap-v19b/ragas_akhir.py`. It ran on the rehearsal's answers up to the point where the judge is called.

How to read it: RAGAS doesn't compare with a reference answer. A high faithfulness says that the answer follows from the passages, even if the right passage never arrived. So right or wrong comes from the grading above, and RAGAS is reported beside it. Context relevance reads only the first 7,000 characters of the passages. With 15 answers per system, a gap under 0.05 is called no difference.

No version is chosen or changed because of these scores.

### v19b in place of v19
Abe wants no person in the step that settles the 28 texts where the two extraction models differ. If the 120B vote is run and passes its checks (`siap-v19b/LANGKAH.md`), v19b takes v19's place in the table above. It is v19 with other team effects and nothing else changed. v9 then reads the same new effects, so v9 against v19b still shows the search alone. Plain RAG and the original don't use these effects.

The expectations above stay as they were written.

**Decided on Dec 27, 12:27 PM, before the run started:** the vote got 83 of 96, under the 85 it needed. Abe kept v19's data, so v19 runs as frozen and the count on the 79 used questions is skipped.

### New estimate
| Part | Where | Time | Cost |
| --- | --- | --- | --- |
| 120B vote, 28 texts | Colab, CPU | 5 min | under 1 US cent |
| Facts found on the 79 used questions, v19 against v19b | T4 | 12 min | about 0.3 units |
| The final run, 240 answers | T4 | 2 h | about 2.5 units |
| RAGAS, 60 answers | Colab, CPU | 20 to 40 min | nothing |

So about 2 hours 45 minutes with the laptop on, and roughly 3 units. The grading comes after that and needs no laptop. Without the vote it is about 2 hours 30 minutes and 2.5 units. All of it is an estimate: v19 hasn't run with the Q8 file on a T4 yet.

## What it can't show
Five questions a tier is few, and one question is 20 points. The questions, the checks and the grades all come from Claude, not from players. The questions share a catalogue of 621 passages with about 200 earlier ones, and two of them (Z102, Z203) rest on the same passages as an earlier one, asked differently.
