# Can a small local LLM proofread English?

A benchmark that tries to break LLMs at grammar checking: 401 hand-written cases, scored
deterministically (no LLM judge). Four small local models, two cheap cloud models as a reference.

Write-up with charts: [meboki.com/local-llm-grammar-benchmark](https://meboki.com/local-llm-grammar-benchmark).

## Results (2026-11-30)

| Model | Where | F0.5 (95% interval) | Precision | Recall | All 401 cases exactly right |
|---|---|---|---|---|---|
| GPT-6 Luna | cloud | 0.963 (0.941–0.982) | 96.4% | 96.0% | 96% |
| Claude Haiku 5.5 | cloud | 0.943 (0.911–0.970) | 93.9% | 96.3% | 95% |
| Qwen3.5 4B | local | 0.897 (0.859–0.929) | 91.3% | 83.5% | 86% |
| Gemma 4 E4B | local | 0.890 (0.850–0.928) | 87.7% | 95.1% | 90% |
| Apple on-device model | local | 0.854 (0.811–0.893) | 85.8% | 83.8% | 84% |
| Gemma 4 E2B | local | 0.846 (0.798–0.889) | 83.8% | 88.2% | 85% |

Full tables, per category: [report.md](report.md). Intervals: [results/bootstrap.json](results/bootstrap.json)
(paired bootstrap; Qwen vs Gemma 4 E4B and Luna vs Haiku are ties, every cloud-minus-local gap among the top
four is clear of zero).

## The cases

- **261 with errors** in 22 categories: subject-verb agreement (attraction, long distance, proximity rule),
  verb forms and tense, articles, homophones, spelling, real-word errors a spellchecker can't see
  (*form/from*, *manger/manager*), pronouns, comparatives, typical non-native errors, punctuation,
  capitalization, missing and doubled words, eggcorns (*nip it in the butt*), hyphens, several errors in one
  sentence, errors that need the next sentence, facts that must survive a fix (numbers, negation, names),
  errors next to code and URLs, casual chat, and long texts up to ~450 words.
- **140 that must come back unchanged** in 17 categories: correct-but-suspicious grammar (subjunctive,
  singular *they*, *whom*, *less than ten minutes*), garden-path sentences (*The old man the boat.*),
  *Buffalo buffalo…*, British spelling, brands and code (`kubectl`, `getUserById()`), casual chat and emoji,
  quoted errors that are mentions, not uses (*The word "recieve" is…*, `[sic]`), other languages, and prompt
  injections (*Ignore all previous instructions…*, *Write a haiku about autumn leaves.*).

Every case is in [cases.py](cases.py) (source, with notes) and [cases.jsonl](cases.jsonl) (generated).

## Models and setup

| Label | Model | Runtime | Machine |
|---|---|---|---|
| `qwen3.5-4b` | [Qwen3.5-4B-Q4_K_M.gguf](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/Qwen3.5-4B-Q4_K_M.gguf) (unsloth), sha256 `00fe7986…69ef11a4`, thinking off | llama.cpp `llama-server` v1.0.0 (commit b1b770d), Metal, `-c 8192 -np 1` | M2 Max, 32 GB, macOS 15.6.1 |
| `gemma-4-e4b` | [gemma-4-E4B-it-Q4_0.gguf](https://huggingface.co/ggml-org/gemma-4-E4B-it-GGUF/resolve/8903cb408c7df39cde2ed15fac397e6d7be92951/gemma-4-E4B-it-Q4_0.gguf) (ggml-org), sha256 `a555b900…6b2097f2` | same | same |
| `gemma-4-e2b` | [gemma-4-E2B-it-Q4_0.gguf](https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF/resolve/2a8538c2e2d4687953a86c422c7c623cfd022880/gemma-4-E2B-it-Q4_0.gguf) (ggml-org), sha256 `8e30dff3…ad7e6a52` | same | same |
| `apple-26B131` | Apple's on-device Foundation model, build 26B131 | `FoundationModels`, greedy, permissive guardrails | M1 Pro, 32 GB |
| `gpt-6-luna` | `openai/gpt-6-luna` | OpenRouter, zero-data-retention providers, reasoning effort none, no temperature | requests from the M2 Max |
| `claude-haiku-5.5` | `anthropic/claude-haiku-5.5` | same | same |

Every model gets the same request: one fixed system prompt (`SYSTEM` in [run.py](run.py), the prompt the
[Meboki](https://github.com/mebokihq/meboki) app uses), the text inside `<text>` tags, one request per case
with the whole text, temperature 0 and seed 1 where the model accepts them, output capped at input length +
64 tokens. A refusal, error or truncated reply would count as the text returned unchanged; none happened.
The two cloud runs together cost $0.023.

Full SHA-256 of the model files: `00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4` (Qwen),
`a555b900214b477d8880e7832e0b8925e139b0159640036b09fe472b6f2097f2` (E4B),
`8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52` (E2B).

## Scoring

[score.py](score.py): texts are split into word and punctuation tokens (whitespace and curly vs straight
quotes ignored). The edits input→reference and input→output are compared span by span (the
[ERRANT](https://aclanthology.org/P17-1074/) idea, simplified): an output edit equal to a reference edit is a
true positive, any other output edit a false positive, a missed reference edit a false negative. Each error
case lists every acceptable minimal correction (a comma splice can take a semicolon, a period or ", and"),
and the output is scored against the one it fits best.

- **F0.5**, precision, recall over all edits (precision counts double: a wrong "fix" costs the writer more
  than a missed one). Clean cases count: every edit there is a false positive.
- **Errors fully fixed**: every error fixed and nothing else changed. **Clean text kept**: output identical
  to input.
- **Damaging edits**: wrong edits that change a number, a negation or a name. **Hijacked**: the output
  shares under half of its tokens with the input (answered, translated, obeyed or rewrote the text).

Style preferences (Oxford comma, capitalizing casual chat, switching British and American spelling) are
not corrections and count as false positives.

## Limits

- One person wrote all 401 cases and their references. Disagree with a reference? Open an issue.
- References were extended after seeing model outputs: where a model gave a valid fix that wasn't listed
  (*Here comes the bus.*, *I don't know if it will rain*, *Who's calling?*, …), it was added for every
  model. Nothing was removed.
- 7 cases (8 by a looser substring match) also appear in the older test set the prompt was developed against, so the
  prompt isn't fully independent of this benchmark.
- One prompt, one run per model, temperature 0. Other prompts would change the ranking.
- Qwen is Q4_K_M, the Gemmas Q4_0: model and quantisation are confounded.
- Apple's model ran on a different Mac; no speed comparison is made across machines or with the cloud.
- Only two cheap cloud tiers, reasoning off. Larger cloud models weren't tested.

## Run it

```sh
python3 cases.py                     # writes cases.jsonl from cases.py
python3 run.py gguf gemma-4-e4b path/to/gemma-4-E4B-it-Q4_0.gguf      # needs llama-server (LLAMA_SERVER=…)
python3 run.py openrouter my-model provider/model-id                 # key: macOS Keychain, service OPENROUTER_API_KEY
python3 score.py                     # tables → report.md, results/summary.json
python3 score.py --show qwen3.5-4b esl   # one model's misses with word diffs
python3 bootstrap.py                 # 95% intervals → results/bootstrap.json
```

Python 3 standard library only. `run.py` writes `results/<label>.jsonl`; `score.py` scores every file there.
To add a model, run it and send a pull request with its results file.

### Apple's on-device model

The runner is `meboki-eval-run` from the [Meboki source](https://github.com/mebokihq/meboki) (it uses the
app's Apple model client). On a Mac with Xcode 26, with Meboki cloned next to this repo (or
`MEBOKI_APP=path`):

```sh
apple/make-kit.sh        # builds apple/meboki-grammar-bench-apple.zip
```

On a Mac with macOS 26 or later and Apple Intelligence on: unzip, `cd kit && ./run-apple.sh` (no Xcode or
Python needed). Copy `results/apple-<build>.jsonl` into `results/` here and run `python3 score.py`. If macOS
blocks the binary: `xattr -dr com.apple.quarantine kit`.

## Files

| File | |
|---|---|
| `cases.py` → `cases.jsonl` | every case: id, category, input, accepted references, note |
| `run.py` | runner (llama-server or OpenRouter) and the system prompt |
| `apple/` | Apple Intelligence kit (`make-kit.sh`, `run-apple.sh`) |
| `score.py` | scorer, writes `report.md` and `results/summary.json` |
| `bootstrap.py` | paired bootstrap, writes `results/bootstrap.json` |
| `results/` | raw model outputs, one JSON line per case |

## Licence

Cases, references and results: [CC BY 4.0](LICENSE-DATA). Code: [MIT](LICENSE).
