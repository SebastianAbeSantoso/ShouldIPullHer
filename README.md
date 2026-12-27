# Should I Pull Her?

Ask a Silver Palace question in English and check the passages behind the answer. For example, “How does Red Rose’s passive help Cinderella’s Thermal Contact?”

The app uses a saved catalog. It can’t see your account or check live banners. Include your characters’ Psyche ranks, equipped Motives and Attunement levels.

A character starts at P0. Each of the first six duplicates gives a Trait for the next Psyche rank. Unless you say otherwise, the app assumes you’ve finished the upgrades you can farm at each character’s current level.

## Run in Google Colab

1. Open [presentation.ipynb](https://colab.research.google.com/github/SebastianAbeSantoso/ShouldIPullHer/blob/UAS/notebooks/presentation.ipynb) and select a T4 GPU.
2. Choose **Runtime > Run all**. The first run downloads about 12 GB of models. Startup took 8 to 10 minutes in the T4 test.
3. Wait for four green dots, then ask your question in Chat.

Chat works without an API key. For RAGAS or live effect extraction, grant the notebook access to `NVIDIA_API_KEY` in Colab Secrets. Anyone with the public link can use those services against your quota while the app runs.

The notebook includes v19. To compare it with the original, select `original` in cell 2 and rerun that cell. It loads commit `be150c2`. See the [app notes](v19/README.md) for startup checks and timings.

## Repository

| Folder | Contents |
| --- | --- |
| [v19/kotak](v19/kotak/) | Retrieval, prompts, data and checksums for v19 |
| [v19/etl](v19/etl/) | Scripts and inputs for rebuilding the catalog |
| [v19/pullapp](v19/pullapp/) | Gradio app and startup checks |
| [evaluation](evaluation/) | Experiment notes and the final 20-question benchmark |
| [documents](documents/) | Report and diagrams |
| [old](old/) | The previous checkout, including the original app, catalog, evaluation and notebooks |

## How v19 answers

1. MiniLM embeds the question. FAISS compares it with 621 passages.
2. Python follows up to five routes through the graph from those matches. It also looks up the characters and items named in the question.
3. `bge-reranker-v2-m3` scores the remaining passages. The highest scores fill the space left in the 2,048-token context budget for evidence.
4. Qwen3.5 9B reads the selected passages and writes the answer.

## Rebuild the data

Run these commands on Linux or in a Colab shell. On native Windows, the build compares backslash paths with forward slashes in the manifests and rejects matching files.

```bash
cd v19/etl
pip install -r requirements.txt
python build.py --twice
```

The [build](v19/etl/ETL.md) compares ten output files across two runs and against the v19 reference. It uses saved model responses, so you don’t need an API key. The original HTML isn’t in the repository. The earliest inputs are records parsed on 19 December 2026.

Qwen3.5 9B and Qwen4 35B disagreed about team effects in 28 of 291 descriptions. Both also missed Gratia’s team shield. Claude resolved [those 29 cases](v19/etl/Daftar_29_teks.md) and wrote the reference list used to check the effects.

## Benchmark on 20 new questions

All four systems ran on the same T4. Each retrieved passages once per question and generated three answers from the same evidence. A question passed if at least two answers met the rubric. Claude wrote the questions. Five separate Claude sessions graded anonymized answers.

| Correct per group of 5 | Plain RAG | Original | v9 | v19 |
| --- | ---: | ---: | ---: | ---: |
| One link | 4 | 5 | 5 | 4 |
| Two links | 2 | 2 | 4 | 5 |
| Three links | 1 | 1 | 2 | 1 |
| Decisions | 0 | 0 | 0 | 0 |
| Total out of 20 | 7 | 8 | 11 | 10 |

v19 answered all five two-link questions correctly. The original answered two. No overall gap met the [preset threshold](evaluation/final-run/rules.md) of six questions. **No system passed a decision question.** Check the in-game rules before spending pulls.

The [benchmark results](evaluation/final-run/results.md) include missed passages, grading notes and RAGAS scores. The [generator comparison](evaluation/final-run/stronger-writers.md) reuses the same passages with larger models. The [experiment log](evaluation/experiments.md) covers earlier runs.

## Original system

[presentation_original.ipynb](notebooks/presentation_original.ipynb) runs the [original app](old/app/). It routes questions by wording. [Gemma 4 E4B](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF) extracts the roster and goal and can follow graph links. [Qwen3.5 9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) writes the answer with citations. A response took about two minutes on a T4.

The archived notebooks below expect the layout at commit `be150c2`. Their setup cells clone the `UAS` branch. After cloning a checkout with the new layout, insert `root = root / "old"` before the `sys.path` check in the setup cell.

| Notebook | Runtime | Purpose |
| --- | --- | --- |
| [01_extract.ipynb](old/notebooks/experiments/01_extract.ipynb) | CPU | Collect the English records |
| [02_transform.ipynb](old/notebooks/experiments/02_transform.ipynb) | CPU | Combine them with the reviewed data |
| [03_index.ipynb](old/notebooks/experiments/03_index.ipynb) | CPU | Build FAISS and the graph |
| [04_evaluate.ipynb](old/notebooks/experiments/04_evaluate.ipynb) | GPU | Run the 21 older questions |
| [05_ragas.ipynb](old/notebooks/experiments/05_ragas.ipynb) | CPU | Score 16 graded answers with RAGAS |
| [06_demo.ipynb](old/notebooks/experiments/06_demo.ipynb) | GPU | Chat with the saved catalog |

The original passed 15 of 16 factual questions on its [earlier dataset](old/evaluation/questions.json). Its [RAGAS scores](old/evaluation/ragas.csv) were 0.9063 for context relevance, 0.9792 for faithfulness and 0.7639 for answer relevancy. The 20-question benchmark used different questions.

## Research

| Reference | Used for |
| --- | --- |
| [Sentence-BERT](https://aclanthology.org/D19-1410/), [The Faiss Library](https://arxiv.org/abs/2401.08281) | Vectors for questions and passages, with exact search |
| [H-RAG](https://arxiv.org/abs/2605.00631) | Linking short passages to complete records |
| [KG²RAG](https://aclanthology.org/2025.naacl-long.449/) | Extending the search over the graph |
| [RAGAS](https://arxiv.org/abs/2309.15217) | Context relevance, faithfulness and answer relevancy |
