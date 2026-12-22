# Should I Pull Her?

Ask questions about Silver Palace teams, skills, Psyche upgrades, equipment and pull decisions. Answers cite passages from a dated English catalog. You can inspect the passages and the graph paths that brought them into the answer.

## Run in Google Colab

Open [presentation.ipynb](https://colab.research.google.com/github/SebastianAbeSantoso/ShouldIPullHer/blob/main/notebooks/presentation.ipynb), select a GPU runtime and run both cells. The Gradio interface opens inside Colab. It loads the shared code from the `main` branch.

**Chat** starts with the [22 December 2026 catalog](data/2026-12-22/). Choose **Prepare models** under **Pipeline** before presenting to download MiniLM, llama.cpp, Gemma and Qwen. The models take turns on the GPU. Each answer includes citations, retrieved passages and planner actions.

**Pipeline** lets you collect data, merge reviewed rules, build the graph and FAISS index, evaluate answers and run RAGAS. The diagram highlights the current operation and shows its Python function. **Run all** performs a fresh extraction through scoring. Repeating a run number resumes saved cases for that catalog and mode. Increase it for a new run. **Use saved catalog** switches back to the evaluation snapshot.

**Report results** shows the saved metrics. **Score graded** uses the 16 graded answers and their original evidence. **Score latest** uses the most recent evaluation of the active catalog. Scoring sends reference questions, passages and answers to Nemotron on NVIDIA NIM. Grant access to `NVIDIA_API_KEY` in Colab Secrets before launch to enable it. Chat needs no key.

## Experiment notebooks

The [separate notebooks](notebooks/experiments/) preserve the individual steps used for evaluation. They are independent of the presentation launcher.

| Notebook | Runtime | Purpose |
| --- | --- | --- |
| [01_extract.ipynb](notebooks/experiments/01_extract.ipynb) | CPU | Collect the English records and download `extracted.json`. |
| [02_transform.ipynb](notebooks/experiments/02_transform.ipynb) | CPU | Combine the saved base or uploaded extraction with reviewed data. Download `catalog.json`. |
| [03_index.ipynb](notebooks/experiments/03_index.ipynb) | CPU | Build FAISS and the graph, inspect a query and export the index. |
| [04_evaluate.ipynb](notebooks/experiments/04_evaluate.ipynb) | GPU | Run six cases in `hard` mode or 21 in `full` mode. Rerun an interrupted cell to resume. |
| [05_ragas.ipynb](notebooks/experiments/05_ragas.ipynb) | CPU | Score the 16 manually graded reference answers with NVIDIA NIM. |
| [06_demo.ipynb](notebooks/experiments/06_demo.ipynb) | GPU | Chat with the saved catalog. Run this notebook on its own. |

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

On the same 16 graded answers (original instructions, seed 17), [RAGAS](evaluation/ragas.csv) averaged 0.9063 for context relevance, 0.9792 for faithfulness and 0.7639 for answer relevancy. The five decision questions use separate manual rubrics.

The [scoring notebook](notebooks/experiments/05_ragas.ipynb) joins [graded answers](evaluation/results.csv) to [saved passages](evaluation/contexts.json) by question ID. It verifies the inputs before sending them to Nemotron 3.5 Super 120B through NVIDIA NIM. It skips retrieval and generation.

For scoring, add `NVIDIA_API_KEY` to Colab Secrets and grant the notebook access. To score a fresh run in notebook 04, set `score_with_api` to true.

## Refresh the catalog

Notebook 02 defaults to the [saved base](data/2026-12-19/). The [reviewed tables](data/curated/) include three additional team rules that were added after the evaluation. To index new records, enable uploads in notebooks 02 and 03 and use a separate snapshot date. The demo and evaluation continue to use the saved snapshot so the original results remain reproducible.

## Research behind the implementation

| Reference | Application |
| --- | --- |
| [Sentence-BERT](https://aclanthology.org/D19-1410/) and [The Faiss Library](https://arxiv.org/abs/2401.08281) | Independent question and passage embeddings with exact similarity search over this catalog. |
| [H-RAG](https://arxiv.org/abs/2605.00631) | Adapted hierarchical retrieval by linking short search passages to complete records. |
| [KG²RAG](https://aclanthology.org/2025.naacl-long.449/) | Adapted graph expansion with game-specific relationships, reverse traversal and a constrained planner. |
| [RAGAS](https://arxiv.org/abs/2309.15217) | Optional automated assessment of context relevance, faithfulness and answer relevancy. |

The catalog is a snapshot. Confirm event eligibility and live banners in game. Missing enemy data, rotations and measured damage prevent a reliable DPS ranking from skill descriptions alone.
