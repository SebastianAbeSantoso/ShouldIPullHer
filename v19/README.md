# Running v19 in Colab

Open [presentation.ipynb](../notebooks/presentation.ipynb), select a T4 GPU and choose **Runtime > Run all**. The notebook includes `kotak/`, `etl/` and `pullapp/`. It uses the versions of PyTorch, Transformers and Tokenizers installed in Colab.

Wait for all four status dots to turn green. The app retries a failed download twice. If a dot stays red, rerun cell 2. To switch to the original app, select `original` in cell 2 and rerun it. Colab stops v19 before loading commit `be150c2`.

Chat works without a key. Grant access to `NVIDIA_API_KEY` in Colab Secrets to score an answer with RAGAS or extract effects live with Qwen4 35B. Without a key, the extraction demo shows saved responses. Anyone with the public link can use the enabled services until you stop the app.

## What runs

At startup, [engine.py](pullapp/engine.py) checks the [manifest](kotak/SHA256SUMS) and its 159 files. It copies `kotak/` to a working directory because the loader removes a temporary tokenizer module. The checksums cover the copy distributed here after comment removal. The benchmark prompts, data and saved answers are unchanged.

Each question starts a new search. Qwen3.5 9B streams the answer at temperature 0.2 with seed 17, 18 or 19 and a limit of 2,048 output tokens. v19 doesn’t ask follow-up questions or validate citation IDs.

[ui.py](pullapp/ui.py), [views.py](pullapp/views.py) and [look.css](pullapp/look.css) define the interface. [jobs.py](pullapp/jobs.py) runs the Pipeline checks and RAGAS scoring.

## Reproducing the search

The app uses FAISS `IndexFlatIP` to compare each query with every passage. The benchmark used NumPy for the same inner products. On a T4, `faiss-cpu` 1.16.1 and NumPy returned the same passages in the same order for all 20 benchmark questions and 79 practice questions.

Question order can still affect the result. The benchmark cached earlier query vectors. Changing the batch can shift MiniLM’s output enough to reorder close matches. In benchmark order, all 20 prompts matched the saved prompts. With the cache cleared before each question, as in the app, 19 matched. Z402 differed.

To run the [benchmark script](kotak/go_akhir.sh) on Colab, copy `kotak/` to `/content/kotak/` and [questions.json](../evaluation/final-run/questions.json) to `/content/soal_akhir.json`. Run `bash go_akhir.sh` from `/content/kotak/`. Start each run with a fresh copy of `kotak/`. The script checks both the files and the questions before retrieval.

## T4 checks on 27 December 2026

| Operation | Observed result |
| --- | --- |
| Cold start | 8 to 10 minutes |
| Answer | 11 to 33 seconds, including 4 to 11 seconds for retrieval |
| Check v19 itself | 159 files matched. Reranker scores differed by at most 0.005 against a tolerance of 0.01. |
| Rebuild the data | All 10 outputs matched in 36 seconds. |
| Read three texts with Qwen4 35B | All three readings matched the saved data in 5 seconds. |
| Score one answer with RAGAS | 88 seconds on the first call and 14 seconds after that |
| Switch versions | The original app started and v19 restarted. |
