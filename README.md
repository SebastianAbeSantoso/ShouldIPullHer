# Should I Pull Her?

Ask questions about Silver Palace teams, skills, Psyche upgrades, equipment and pull decisions. Answers cite passages from a dated English catalog. You can inspect the passages and the graph paths that brought them into the answer.

## Run in Google Colab

Open either notebook in Colab and select a GPU runtime. Cell 2 downloads a pinned revision of the application and the [22 December 2026 catalog](data/2026-12-22/). The first run downloads MiniLM, a prebuilt CUDA version of llama.cpp and two quantized models. The notebook checks the downloads and loads one language model at a time.

| Notebook | How to use it |
| --- | --- |
| [ShouldIPullHer.ipynb](ShouldIPullHer.ipynb) | Run all cells, then edit and rerun cell 6. Enable `show_evidence` to inspect sources and planner actions. Enter `/reset` for a new conversation. |
| [evaluate.ipynb](evaluate.ipynb) | Choose `hard` for six cases or `full` for all 21. Run through cell 5 to inspect the planner in `planner.csv`. Continue for answers and save the results ZIP. Rerun an interrupted cell within the same runtime to resume. |

Try asking “How does Red Rose's passive help Cinderella's Thermal Contact?” or “Which four-star Motive fits P2 Rex?” For pull advice, include your roster, goal, available pulls and what the banner counter says.

Recommendations assume farmable upgrades are complete at each character's current level unless you specify otherwise. Character level, equipped Motive and Attunement are separate. Suggested gear does not establish ownership.

### Psyche and copies

Initial acquisition starts at P0. Each of the first six duplicates supplies a Trait for the next Psyche upgrade. Applying one duplicate Trait unlocks P1. Applying two unlocks both P1 and P2. Some [Traits](https://silverpalace.gg/materials/cynthias-trait/) have other sources, so rank alone cannot establish duplicate count. See the [duplicate conversion guide](https://gamemarket.gg/news/silver-palace/is-silver-palace-a-gacha-game-rates-pity-and-banners).

The app uses the ranks you provide. It cannot read your inventory. Mention any equipped Motives and their Attunement if you want a recommendation for your account.

## How an answer is built

The English catalog contains 20 characters, 100 skills, 120 Psyche upgrades, 71 Motives and 291 supporting records. [The source manifest](data/curated/manifest.json) lists the sources for roles, stats, equipment, banners and event rules. Pydantic and pandas check IDs and relationships before indexing.

[MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) runs through ONNX Runtime. It embeds passages of up to 256 tokens into 384-dimensional vectors. FAISS searches the 618 passages by inner product over normalized vectors. Each passage retains its parent record and source URL.

Python routes the question by wording. [Gemma 4 E4B IT](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF) extracts the roster, planned acquisitions and goal. Python validates the result and gathers relevant records from a NetworkX graph. For example, a four-star Motive search checks rarity and Identity. Matching Identity activates the Motive skill. Its base stats apply across Identities.

For general questions or an empty selection, Gemma can request more passages or follow graph links. The default evidence budget is 2,048 MiniLM tokens. The planner can stop after three searches and must stop at twelve. [Qwen3.5-9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) receives the question, player state and selected evidence. It writes the answer and chooses which passages to cite.

For example, Cinderella owns Thermal Contact, which deals Ignis damage. Following incoming team bonuses from Ignis finds Red Rose's passive. The [passive description](https://silverpalace.life/database/skills/#skill-15045) supplies the trigger and stacking limit. Graph construction uses catalog links and deterministic damage patterns. New wording can escape those patterns. The source passages remain searchable and the build writes unmatched candidates to `review.jsonl`.

## Evaluation

The [question set](evaluation/questions.json) contains 16 reference questions and five decisions for manual review. In the [saved comparison](evaluation/experiments.md), Qwen answered 15 of 16 reference questions correctly with the original instructions. Only one of 15 attempts on the five decisions met every grading criterion. Check the evidence before using a recommendation to spend pulls or choose a reward.

The evaluation ZIP includes the planner's decisions in `planner.csv`, evidence changes in `actions.csv`, and answer text and scores in `review.csv`. A valid citation ID means the passage was available to the model. You still need to check whether it supports the claim.

[RAGAS scores](evaluation/ragas.csv) for the 16 saved reference answers averaged 0.9688 for context relevance, 0.9514 for faithfulness and 0.7899 for answer relevancy. The five decision questions were graded manually.

To reproduce the scoring, open [ragas.ipynb](evaluation/ragas.ipynb) in Colab on CPU, add `NVIDIA_API_KEY` to Colab Secrets and run all cells. The notebook sends the saved questions, answers and passages to Nemotron 3.5 Super 120B through NVIDIA NIM. It skips retrieval and generation.

For new runs, `evaluate.ipynb` offers separate optional scoring through OpenAI. Set `score_with_api` to true and grant access to `JUDGE_API_KEY` in Colab Secrets. The default judge is GPT-4.1 and charges may apply.

## Local use

Use Python 3.12. The first build downloads MiniLM and its tokenizer. Subsequent builds can use `--offline`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py main.py verify --snapshot 2026-12-22
py main.py build --snapshot 2026-12-22
py main.py ask --snapshot 2026-12-22 --preview "What does P2 Rex do?"
```

Preview shows initial evidence without calling a language model. For a conversation, configure the two Chat Completions endpoints in [.env.example](.env.example) using a local `.env` file. The defaults expect Gemma on port 19875 and Qwen on port 19876. Run `py main.py ask --snapshot 2026-12-22`. Use `/exit` to quit.

Use the saved 2026-12-22 snapshot to reproduce the evaluation. The [reviewed tables](data/curated/) now include three additional team rules. To include them, run `py main.py consolidate --base 2026-12-19 --snapshot YYYY-MM-DD` with a fresh date and update the dataset snapshot. After publishing changes, update the pinned revision in cell 2 of both notebooks.

## Research behind the implementation

| Reference | Application |
| --- | --- |
| [Sentence-BERT](https://aclanthology.org/D19-1410/) and [The Faiss Library](https://arxiv.org/abs/2401.08281) | Independent question and passage embeddings with exact similarity search over this catalog. |
| [H-RAG](https://arxiv.org/abs/2605.00631) | Adapted hierarchical retrieval by linking short search passages to complete records. |
| [KG²RAG](https://aclanthology.org/2025.naacl-long.449/) | Adapted graph expansion with game-specific relationships, reverse traversal and a constrained planner. |
| [RAGAS](https://arxiv.org/abs/2309.15217) | Optional automated assessment of context relevance, faithfulness and answer relevancy. |

The catalog is a snapshot. Confirm event eligibility and live banners in game. Missing enemy data, rotations and measured damage prevent a reliable DPS ranking from skill descriptions alone.
