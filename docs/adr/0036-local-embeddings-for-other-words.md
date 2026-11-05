# 0036. Local embeddings for other words: one small model in the process, filling what the words leave empty

- Status: Accepted (A-95, 2026-11-04; merged once its memory reading on `try/vectors` passes, ADR 0027)
- Amended: 2026-11-05 (A-101): Gemini's free `gemini-embedding-001` is the default embedder, the local model the fallback (`embedding_model`)
- Date: 2026-11-04
- Deciders: founder
- Refines: [0026](0026-sealed-per-user-retrieval-index.md), [0021](0021-sealed-memory-store-and-in-app-retrieval.md)

## Context

ADR 0026 plans sealed int8 vectors in each person's index segment and leaves the model to be chosen by measurement.
Retrieval today is lexical with phonetic keys, the person's own facts first and a table of everyday words for the same thing (`try/own-facts`); it misses every question in words the facts do not use, ten of ten on the benchmark's `meaning` questions ([report 46](../research/46-embeddings-for-other-words.md)).
Measured on the founder's laptop (report 46): Granite R2 97M (Apache-2.0) finds 9 of those 10 among the person's own facts and 6 among 2,000 facts about other people, in about 5 ms a question and 3 ms a fact to index.
Loaded as shipped it adds about 350 MB to a process, most of it the tokenizer's vocabulary; its tokenizer is a pruned o200k, and `tiktoken` (already installed with pydantic-ai) gives the same ids on 20,103 strings, which brought the parts, measured apart, to about 177 MB; built on `try/vectors` and measured in a process holding the API's code, the whole is about 215 MB.
Plain rank fusion of the two lists halved the rank of answers the words already find; letting the vector side only fill the places the lexical ranking leaves empty changed none of them.
The API process holds about 215 MB today, and the founder's standing bar is low memory.

## Options considered

1. No vectors: the model searches again when retrieval finds nothing; zero memory, a slower and less sure turn for these questions.
2. A provider's embedding API: rejected, nothing personal leaves for this (ADR 0021), and the free routes train on what they get.
3. multilingual-e5-small (MIT, Nepali listed): 8 of 10 alone, 6 of 10 in the crowd; about 235 MB with SentencePiece.
4. Granite R2 97M (Apache-2.0, Nepali not listed but the best measured): 9 of 10 alone, 6 of 10 in the crowd; about 215 MB with `tiktoken` (measured on `try/vectors`).
5. A larger model (bge-m3, Qwen3-Embedding-0.6B): better cited scores, over 550 MB.

## Decision

Proposed: option 4.
- The int8 AVX2 ONNX file of `ibm-granite/granite-embedding-97m-multilingual-r2`, pinned by its revision and checksum, run by onnxruntime on the CPU, with `tiktoken` built from its vocabulary as the tokenizer; no PyTorch, no `tokenizers`, no Pillow.
- A fact is embedded when it is written, on the person's memory queue, and its 384 int8 values are kept in the person's sealed index segment beside its tokens, never in Postgres in the clear; a deleted fact's vector goes with the segment as its tokens do.
- A question is embedded in the turn; its nearest facts only fill the places among the eight that the lexical ranking leaves empty, four at most (no similarity floor separates answers from other facts, and every answer it found was among its first four), never a highly sensitive fact (those show only for their own words), and for a question in the first person only the person's own facts.
- Built on a `try/` branch with a memory reading (ADR 0027); the benchmark's `meaning` floor is raised to what it finds.

## Consequences

- Questions in other words find their facts without a second search; romanised Nepali still rests on the phonetic keys (one of two found).
- Each API process holds about 215 MB more, measured on `try/vectors` in a process holding the API's code: 29 MB for numpy and onnxruntime, 66 MB for the tokenizer (its vocabulary read in a child process), about 110 MB for the session once the heap loading freed is given back, and about 10 MB more after indexing 2,000 facts and asking 200 questions; report 46's 177 MB added up parts measured apart, and its 73 MB for the session was 125 MB here.
- The first question after a start loads the model, about 1.2 s from a warm disk.
- Indexing 20,000 facts takes about a minute on two threads, off the request path; a model change re-embeds everyone's facts on the memory queue.
- A segment is sealed again for its vectors only after 100 new ones, or half the person's facts if fewer; until then a process keeps the newest in its cache, and a cold one makes them again in milliseconds.
- onnxruntime and numpy join the API's dependencies, both under licenses ADR 0014 allows; the model file is reviewed as a file, as ADR 0014 asks for weights.
- A cloud machine without AVX2 would need the generic int8 file, measured again.

## Amendment, 2026-11-05 (A-101)

The founder allowed the free embedding endpoints, with no restrictions of the app's own, so option 2 is taken as the default: `memory.embed.Gemini` embeds facts as `RETRIEVAL_DOCUMENT` and questions as `RETRIEVAL_QUERY` with `gemini-embedding-001` at 384 dimensions, on the free keys with the key pool's rests; `embedding_model = "local"` or no Google key gives the local model above, unchanged.
On the recall benchmark among 2,000 other people's facts it finds 7 of 10 `meaning` questions (MRR 0.53) against Granite's 6 (0.34), and 3 of 10 `when` questions against 6 ([report 50](../research/50-google-free-models-and-keys.md) section 8, measured 2026-11-05).
It costs no memory in the process; a question is sent only when the words left places empty, and takes 0.7 to 0.9 s at the median.
A highly sensitive fact is still never embedded, as its ranking never shows one by meaning, and a provider's data is never sent, which is Google's policy (report 47), not the app's.
Merged, as before, only once the memory reading passes (ADR 0027).
