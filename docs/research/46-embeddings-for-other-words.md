# 46. Embeddings for other words: what a small local model adds to retrieval, and what it costs

Written 2026-11-04 by Claude, overnight, for report 45's I14 ("a local embedding model, measured for memory and latency before it is chosen, benchmark first").
Read first: [report 45](45-context-memory-and-latency.md) (sections 8 and 9), [ADR 0026](../adr/0026-sealed-per-user-retrieval-index.md) (the sealed index and its planned vectors), [ADR 0021](../adr/0021-sealed-memory-store-and-in-app-retrieval.md) (nothing searchable in Postgres), [ADR 0014](../adr/0014-dependency-license-policy.md) (licenses).
It changes no code; the experiment ran outside the repository in a throwaway environment.

Method.
Each claim is marked "measured" (on the founder's laptop, a Ryzen 5 6600H with AVX2 and no AVX-512, on 2026-11-04), "sourced" (a link, checked 2026-11-04) or "my reading".
The questions are the retrieval benchmark's (`python -m pa_sakha_evals.recall`, [evals README](../../evals/README.md#retrieval-recall-report-45-i12-to-i15)): 44 facts about one synthetic person and 53 questions.
Ten of them (`meaning`, m1 to m10) were written for this report before any model was tried: about the person or her family, naming nobody, in words their facts do not use ("When do I exercise?" for "walks in Jawalakhel at 6", "Mero bihe kosanga bhayo?" for her husband).
Lexical retrieval misses all ten, on `main` and on `try/own-facts`.
The lexical ranking used is `try/own-facts`'s (the person's own facts first, everyday words for the same thing), exported to 30 places for each question; each model embedded the 42 facts retrieval searches (the two replaced values left out) and each question, and the two lists were combined three ways.

## 1. The answer

A small multilingual model finds most of what the words cannot: with the best of the four tried, 9 of the 10 `meaning` answers are among its eight nearest facts, and 6 of the 10 when 2,000 facts about other people sit around them (measured).
Used only to fill the places the lexical ranking leaves empty, and only from the person's own facts for a question in the first person, it changes nothing the benchmark already finds: every other kind of question keeps its recall and its MRR exactly (measured).
It costs about 5 ms a question and 3 ms a fact to index, and memory: loaded as its makers ship it, most of the cost is the tokenizer's vocabulary rather than the model, but Granite R2's tokenizer is a pruned o200k and `tiktoken`, already installed with pydantic-ai, gives the same ids in a quarter of the memory, so the whole of it is about 215 MB in each API process (measured, section 3; corrected 2026-11-04 from 177 MB).
The API process holds 215 MB today, so the memory is the price, and the founder's standing bar is low memory; the next step is a decision on that, not a build (my reading).

## 2. What was measured

| Model (license) | `meaning` alone, recall@8 / MRR, vector only | `meaning` with own-facts fill, alone | same, among 2,000 others | Query p50 | Index, per fact | Memory a load adds |
|---|---|---|---|---|---|---|
| ibm-granite/granite-embedding-97m-multilingual-r2, int8 AVX2 (Apache-2.0) | 0.90 / 0.72 | 0.90 / 0.44 | 0.60 / 0.33 | 3.5 ms (5.2 ms among 2,042) | 2.8 ms | 310 MB, about 140 MB with `tiktoken` |
| intfloat/multilingual-e5-small, int8 (MIT) | 0.70 / 0.45 | 0.80 / 0.47 | 0.60 / 0.35 | 2.8 ms (4.3 ms) | 2.1 ms | 415 MB, about 235 MB with SentencePiece |
| sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, int8 AVX2 (Apache-2.0) | 0.70 / 0.63 | 0.80 / 0.36 | 0.60 / 0.35 | 2.9 ms (3.9 ms) | 2.3 ms | about 500 MB (peak 573 MB) |
| minishlab/potion-multilingual-128M, static (MIT) | 0.50 / 0.38 | not run | not run | 0.1 ms | under 0.1 ms | about 1,880 MB (peak 1,944 MB) |

All rows measured; memory is the process's RSS less the 67 MB that Python, numpy and onnxruntime hold before a model is loaded.
Two threads for onnxruntime; batches of 64 when indexing; texts cut at 64 tokens.

How the lists were combined, with Granite R2 (the others behave alike):

| Combination | Every kind but `meaning` | `meaning`, alone | `meaning`, among 2,000 others |
|---|---|---|---|
| Lexical only (today) | as the benchmark's floor | 0.00 | 0.00 |
| Reciprocal rank fusion, k = 60 | recall unchanged, MRR lower (direct 1.00 to 0.46 among 2,000 others) | 0.90 | 0.70 |
| Fill: lexical first, then vector hits in the empty places | unchanged | 0.90 | 0.50 |
| Fill from the person's own facts for a first-person question | unchanged | 0.90 | 0.60 |

Fusion found one more crowded `meaning` answer than fill, and lowered the rank of every answer retrieval already finds: among other people's facts the vector side's first hit is often someone else's, and it ties the lexical side's first hit (measured).
Fill keeps the lexical order whole, which is the rule `try/own-facts` already follows for its table of words: a word some fact holds asks only for itself (my reading).
A caveat on the crowded columns: the lexical lists there are the ones exported without the other people's facts, so in a real crowd the lexical side would fill more of the eight places itself and leave the vector side fewer (my reading).

No forbidden fact was shown by any combination, because highly sensitive facts were kept out of the vector side altogether: retrieval shows one only for its own words, and a near meaning is not its own words (measured; the rule is `retrieve.retrieve`'s).

## 3. Where the memory goes

For e5-small, measured part by part in one process, the `tokenizers` library holding the 250,000-word vocabulary of `tokenizer.json` took 289 MB and the onnxruntime session 138 MB (measured).
The same model ships `sentencepiece.bpe.model`; the `sentencepiece` library (Apache-2.0) loads it in 97 MB and gave the same token ids as `tokenizer.json` on six strings in English, romanised and Devanagari Nepali, once the usual offset of XLM-R's ids is applied (measured).
Turning the memory arena or the graph optimizer off changed little (482 MB to 484 MB at load, measured).
Granite R2 already prunes its vocabulary to 180,000 tokens ([its blog](https://huggingface.co/blog/ibm-granite/granite-embedding-multilingual-r2), sourced) and loads in 310 MB above the empty process (measured).
Pruning a vocabulary further to the scripts this app sees is a known technique and might halve that again; it was not tried (not verified).

Granite R2's own split is the same: its `tokenizer.json` adds 267 MB and the int8 session 73 MB (measured).
That tokenizer is byte-level BPE with o200k's split pattern (the encoding gpt-oss uses), 179,934 tokens, and merges ignored for a whole word in the vocabulary, which is how `tiktoken` encodes.
A `tiktoken.Encoding` built from its vocabulary (each token's bytes ranked by its id) and its split pattern gave the same ids as `tokenizer.json` on 20,103 strings: the benchmark's facts and questions, 20,000 random strings of Latin and Devanagari letters, digits and punctuation, and a few edge cases (measured).
It adds 66 MB (measured), and `tiktoken` 0.14.0 is already in the lockfile and the API's environment as a dependency of pydantic-ai, so it brings nothing new.
With numpy (19 MB) and onnxruntime (19 MB) imported, the parts measured each on its own in a fresh process added up to about 177 MB, against about 350 MB loaded with `tokenizers`.
Corrected 2026-11-04: built into the API on `try/vectors` and measured in one process holding the API's code, the whole is about 205 MB at load and 214 to 217 MB after indexing 2,000 facts and asking 200 questions; the session alone took about 125 MB there (110 MB after `malloc_trim` gives back the heap loading freed), not 73 MB.

## 4. Romanised Nepali

Of the two romanised `meaning` questions, only Granite R2 found one ("Ma kati baje hidna janchhu?", its first hit), and none found "Mero bihe kosanga bhayo?" (measured).
The research agrees: on one card's 92 machine-romanised Nepali queries, multilingual-e5-base found an answer in the top ten for none and bge-m3 for 8 ([nepali-e5-base-v1](https://huggingface.co/Ganu000/nepali-e5-base-v1), sourced), and no public benchmark uses romanised Nepali typed by people (sourced in the research notes below).
So the phonetic keys keep carrying romanised words, and the vector side is for meaning, not for script (my reading).

## 5. Candidates and licenses

From the research notes (each line sourced there, checked 2026-11-04):
- Allowed by ADR 0014 and worth measuring: multilingual-e5-small and e5-base (MIT, Nepali listed), Granite R2 97M and 311M (Apache-2.0, Hindi tuned, Nepali not listed, released 2026-04-29), Snowflake arctic-embed-m-v2.0 (Apache-2.0, Nepali listed, 311 MB int8), paraphrase-multilingual-MiniLM (Apache-2.0, Nepali not listed), potion-multilingual-128M (MIT, static).
- Needs an ADR first: EmbeddingGemma-300m (Gemma Terms of Use, with a prohibited-use policy passed downstream, [terms](https://ai.google.dev/gemma/terms)); harrier-oss-v1-270m is labelled MIT but is a Gemma 3 architecture, and whether its weights come from Gemma's is not verified.
- Banned: jina-embeddings-v3 and v5 (CC BY-NC 4.0, [v3](https://huggingface.co/jinaai/jina-embeddings-v3)).
- Too large for the API process at this stage: Qwen3-Embedding-0.6B (614 MB int8) and bge-m3 (568 MB int8), the best cited scorers.
- Runtimes: onnxruntime 1.31.1 (MIT) with `tokenizers` or `sentencepiece` and numpy needs no PyTorch; `fastembed` imports Pillow (`from PIL import Image` through `fastembed.image`), which the API process must never import (A-48); `sentence-transformers` requires PyTorch even with its ONNX backend ([PyPI](https://pypi.org/pypi/sentence-transformers/json)).
- Cited retrieval scores, comparable only within one table: on Granite R2's card, 60.3 for the 97M model against 50.9 for e5-small ([card](https://huggingface.co/ibm-granite/granite-embedding-97m-multilingual-r2)); on MMTEB's Indic retrieval column, which holds Nepali tasks, e5-small 76.8 and MiniLM 48.8 ([MMTEB, Table 2](https://arxiv.org/html/2502.13595)).
- Fusion elsewhere: reciprocal rank fusion with k = 60 comes from Cormack, Clarke and Buettcher, who found the choice "not critical" ([SIGIR 2009](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf)); Elasticsearch uses 60 by default ([docs](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion)) and Qdrant 2 with zero-based ranks ([docs](https://qdrant.tech/documentation/concepts/hybrid-queries/)).

## 6. What a build would be

My reading, for when the founder decides the memory is worth it:
- The model is Granite R2's int8 AVX2 file run by onnxruntime, with `tiktoken` as its tokenizer (section 3); nothing else is added but onnxruntime and numpy.
- The vectors live where the facts' tokens live: in the user's sealed index segment, 384 int8 values a fact (neither e5-small nor Granite R2 was trained for 256 dimensions, so ADR 0026's 256 would need a model that was), written by `retrieve.store_index` and never in Postgres in the clear.
- A fact is embedded when it is written, on the memory queue, so a turn embeds only its question (3 ms to 5 ms here).
- The vector side fills only empty places, only from facts retrieval may show for that question (no highly sensitive fact, the person's own facts for a first-person question), and the benchmark's `meaning` floor is raised to what it finds.
- It changes what the model is given, so it goes on a `try/` branch with a memory reading (ADR 0027), after an ADR names the model.

## 7. Not verified

- Any figure on the cloud machine the app will run on, which may have AVX-512 and different memory.
- Recall with 20,000 other facts, and with the lexical side ranked among the same crowd.
- Whether a pruned vocabulary keeps the same answers.
- Arctic-embed-m-v2.0 and e5-base, which were shortlisted but not run.
- Ten questions are few: one question is 0.10 of the `meaning` recall.

## Research notes

The candidate table, runtime notes, romanised-text sources and fusion sources were gathered by a research agent on 2026-11-04 and checked by the writer against the measurements above; the sources it cites for each row include [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), [potion-multilingual-128M](https://huggingface.co/minishlab/potion-multilingual-128M), [arctic-embed-m-v2.0](https://huggingface.co/Snowflake/snowflake-arctic-embed-m-v2.0), [bge-m3](https://huggingface.co/BAAI/bge-m3), [Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B), [EmbeddingGemma's ONNX port](https://huggingface.co/onnx-community/embeddinggemma-300m-ONNX), [onnxruntime on PyPI](https://pypi.org/pypi/onnxruntime/json), [model2vec](https://github.com/MinishLab/model2vec) and [the Script Gap paper](https://arxiv.org/html/2512.10780v2), which finds Nepali has the largest drop from native to romanised script for language models (not embeddings).
