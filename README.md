# NEXUS: English-to-Kannada Phonetic Transliteration

NEXUS converts English (Latin-script) text, optionally mixed with Kannada, into **Kannada script while preserving the English
pronunciation**. It combines three engines: a phonetic engine, a retrieval engine for attested spellings (STAIR) and a Kannada masked language model
trained from scratch (PRISM). It is served by a FastAPI backend (REST + WebSocket) and a React web interface.

- **Version:** 1.0 (mini-project submission, December 2026)
- **Team:** J Bhuvanesh, S. Md. Naqeeb, Nitin S. Department of AI & ML / AI & DS
- **Guide:** Dr. Girish L

> NEXUS performs **transliteration** (sound → script), **not translation** (meaning → Kannada words):
> `Computer` → **ಕಂಪ್ಯೂಟರ್**, not a Kannada word meaning “computer”.

> **Note:** NEXUS V1 currently supports direct access for local academic demonstration. Authentication and Google OAuth are deferred for a future version.
> (The login code is kept behind the `VITE_AUTH_ENABLED` flag. See [`DEMO_AUTH_CHANGES.md`](DEMO_AUTH_CHANGES.md).)

---

## 0. The Story Behind NEXUS (From Idea to Production)

NEXUS started from a simple everyday problem: when writing or reading technical content in Kannada, English words like *Computer*, *laptop*, *algorithm*, or *Googleನಲ್ಲಿ* appear right in the middle of Kannada sentences. Standard translation tools replace those words with dictionary meanings instead of how they sound, while naive phonetic scripts break URLs, numbers, emails, and Kannada case suffixes. We wanted a system that behaves the way a bilingual Kannada writer actually thinks—preserving every non-Latin span byte-for-byte while rendering English pronunciation naturally in Kannada script.

### How the System Evolved (A to Z)

1. **Starting with Sound (Engine 1 — Phonetic):**
   We began with English grapheme-to-phoneme conversion (CMUdict → `g2p-en` → deterministic rules) mapped to Kannada aksharas. We quickly hit two real-world gaps: Indian names (*Bhuvanesh*, *Rahul*) failed under American English pronunciation rules, and acronyms (*DNA*, *ISRO*) were read as garbled syllables instead of letters. Adding an Indian-romanization reader, spelling-informed vowel restoration, and letter-name acronym expansion brought our baseline to **26.58% Top-1** on the development set.

2. **Learning from Real Kannada Writers (Engine 3 — STAIR):**
   Phonetic rules alone cannot capture established loanword conventions in Kannada prose. Instead of hardcoding thousands of exceptions, we mined `<Kannada> (<English>)` parenthetical glosses from real Kannada text—extracting **11,367** attested English word types and **737,919** Kannada word frequencies. Combining this 3-tier retrieval (`verified`, `attested`, `exonym`) with phonetic scoring jumped dev Top-1 from **26.58% to 74.43%**.

3. **Training Our Own Kannada Language Model from Scratch (Engine 2 — PRISM):**
   When multiple spellings sound plausible (like *Mendel* → ಮೆಂಡಲ್ vs. ಮೆಂಡೆಲ್), only sentence context can decide. Rather than pulling in a heavy multilingual Transformer, we cleaned and deduplicated Kannada Wikipedia and AI4Bharat Sangraha (**198,754** training documents, **109.56M** tokens), trained a 16k SentencePiece Unigram tokenizer, and pre-trained **PRISM-S** (a 7.47M-parameter BERT-style masked language model) from scratch on a laptop CPU. Scoring pooled candidates in a two-pass left-to-right context via masked pseudo-log-likelihood lifted dev Top-1 to **76.46%** (+2.03 points).

4. **Phonetic-Gated Fusion, ZWNJ & Production Hardening:**
   Early fusion experiments showed a subtle trap: a high-frequency or fluent Kannada word could outscore a valid transliteration if it sounded nothing like the English word. We solved this with **phonetic-gated fusion** (`Score(k) = α·P + β·L + δ·(F·P) + γ·(X·P)`), multiplying frequency and PRISM scores by phonetic plausibility `P`. We also added a `U+200C` (ZWNJ) guard so English stems ending in virama don't fuse into wrong conjuncts before Kannada suffixes (*Rahulನ* → ರಾಹುಲ್‌ನ), built a **64 MB byte-budgeted LRU cache**, added bounded concurrency (`4` active + `32` queued, fast `503`), exposed multi-page **PDF transliteration** (`POST /api/v1/transliterate/pdf`), ensured cross-platform Linux/Windows support (`metrics.py` + `prism_adapter.py`), and wrapped everything in a React + Vite interface.

5. **Honest Held-Out Evaluation & Research Paper:**
   To avoid tuning bias, we froze all weights, lexicons, and SHA-256 hashes and ran a single-shot evaluation on **455** unseen held-out sentences through the live API: **76.92% Top-1**, **83.30% Top-3**, **0.8013 MRR**, and **7.56% CER** with **100%** non-Latin span preservation. We also report our negative findings transparently: PRISM's +2.03 pp dev Top-1 gain did not repeat on the held-out test set (+0.00 pp Top-1), though it lowered Character Error Rate from **8.17% to 7.56%** by moving near-misses closer to the reference. The complete system, equations, and benchmarks are documented in [`docs/paper/NEXUS_IEEE_Research_Paper_2026.pdf`](docs/paper/NEXUS_IEEE_Research_Paper_2026.pdf).

---

## 1. Problem statement

English spelling is irregular (silent letters, digraphs such as *sh/ph/th*, vowels that change with context, names with no fixed rules),
while Kannada is an almost phonetic alphasyllabary. The task is: given English or mixed English–Kannada text, produce Kannada
script that a Kannada reader pronounces like the English original. The system must handle names, acronyms and technical terms,
leave URLs, numbers, punctuation and spacing untouched, and report how confident it is.

## 2. Objectives

1. Phonetic fidelity: render the English pronunciation, never a semantic equivalent.
2. Handle words, phrases and full mixed-script sentences, preserving everything that is not a Latin-script word.
3. Handle Indian names, technical vocabulary and acronyms consistently.
4. Rank alternatives using context and expose calibrated confidence for uncertain words.
5. Produce valid Kannada Unicode (NFC, virama and ZWNJ handling).
6. Measure accuracy on held-out data, separately from the development data used for tuning.

## 3. Features

- Three-engine candidate generation and ranking, with per-word provenance (which engine proposed or supported each spelling, and its scores).
- Mixed Kannada/English input: only Latin-script word spans are replaced, and all other text is preserved byte for byte
  (whitespace, newlines, punctuation, numbers, URLs, e-mails, emoji, Kannada text).
- Indian-romanization reader for names (Bhuvanesh → ಭುವನೇಶ್) and acronym reading (DNA → ಡಿಎನ್ಎ).
- Confidence tiers (high / medium / low) with ranked alternatives.
- REST (single, batch, and PDF upload) and WebSocket streaming APIs; liveness/readiness probes; JSON and Prometheus metrics (no user text is logged).
- Bounded concurrency (fast `503 busy` on overload), request timeouts, sanitized error responses.
- Response cache keyed by a pipeline fingerprint (model, tokenizer, weights, lexicon).
- User feedback goes to a quarantine buffer and a 3-gate validation before any lexicon update.
- React frontend: Chat, Lab (pipeline and token inspector) and Evaluation pages; optional accounts, history and saved phrases.
- Graceful degradation: if PRISM cannot load, Phonetic + STAIR keep working, and responses carry a `prism-unavailable` warning.

## 4. System architecture

```mermaid
flowchart TD
    A[Input text] --> B[Validation, cache lookup, concurrency gate]
    B --> C[Normalization, language routing: en / mixed / kn-Latn]
    C --> D[Tokenizer: Kannada spans, Latin words, punctuation, URLs, numbers, whitespace]
    D --> E1[Engine 1 - Phonetic: CMUdict, g2p-en, rules, romanization reader, acronyms]
    D --> E3[Engine 3 - STAIR: team lexicon, corpus-attested spellings, word frequencies]
    E1 --> P[Candidate pool per word, up to 18]
    E3 --> P
    P --> E2[Engine 2 - PRISM: masked pseudo-log-likelihood in sentence context]
    E2 --> F[Fusion: aP + bL + d F.P + g X.P, softmax confidence]
    F --> R[Reconstruction: original text with only word spans replaced]
    R --> O[Response: output, alternatives, confidence, provenance, latency]
```

| Stage | Code |
|---|---|
| REST / WebSocket endpoints | `app/api/v1/endpoints/transliterate.py`, `stream.py` |
| Shared service (validation, cache, gate, timeout) | `app/services/transliteration_service.py` |
| Normalization, language detection | `app/pipeline/preprocessor/` |
| Tokenizer | `app/pipeline/extraction/tokenizer.py` |
| Engines | `app/pipeline/structural_intelligence/{phonetic,retrieval,attention}/` |
| Pipeline controller (two-pass context) | `app/pipeline/orchestrator.py` |
| Fusion, confidence | `app/pipeline/postprocessor/fusion.py`, `confidence_scorer.py` |

## 5. The three engines

| Engine | Role | Does not |
|---|---|---|
| **1. Phonetic** (`structural_intelligence/phonetic/`) | English pronunciation via CMUdict → g2p-en → rules; phoneme-to-akshara mapping (virama clusters, vowel signs, anusvara); an Indian-romanization reading for names; letter-name readings for acronyms. Produces ranked candidates with a phonetic score **P**. | use context or lexicons |
| **2. PRISM** (adapter `attention/prism_adapter.py`; model in the separate `../PRISM` project) | Scores every pooled candidate inside the Kannada sentence. Left context = words already decided, right context = provisional spellings. The score is the masked pseudo-log-likelihood (each sub-word token of the candidate masked in turn, log-probabilities summed) → context score **X**. | generate candidates or read English |
| **3. STAIR** (`retrieval/stair_retriever.py`, data in `data/stair/`) | Team-curated lexicon, spellings attested as `<Kannada> (<English>)` glosses in the corpus **train** split (11,367 English words), and Kannada word frequencies (737,919 types) → lexical score **L** and frequency **F**. | override the strict-phonetic policy for exonyms |

**Fusion** (`app/pipeline/postprocessor/fusion.py`):

```
Score(k) = α·P + β·L + δ·(F·P) + γ·(X·P)        confidence = softmax(Score / T_conf)
α = 0.00   β = 0.80   δ = 0.15   γ = 0.05   PRISM temperature T = 2.0   T_conf = 0.075
```
Multiplying F and X by P (phonetic gating) prevents a frequent or fluent but phonetically unrelated Kannada word from winning. The weights were tuned
on the **development split only** (`eval/fusion_eval.py tune`) and are stored, with their provenance, in `app/core/fusion_weights.json`.

## 6. PRISM model specifications

| Item | Value |
|---|---|
| Architecture | Encoder-only Transformer (BERT-style), preset PRISM-S |
| Layers / hidden / heads / FFN | 4 / 256 / 4 / 1,024 |
| Max positions / trained sequence length | 512 / 128 |
| Parameters | 7,468,928 |
| Tokenizer | SentencePiece Unigram, 16,000 pieces, byte fallback (`prism_kn16k.model`) |
| Checkpoint used by NEXUS | step 9,000 (`artifacts/prism-s-v1/best.pt`, sha256 `d53df1b0…`) |
| Validation (masked LM) | loss 4.07 · perplexity 58.3 · masked-token accuracy 33.7% · top-5 49.3% |

## 7. Training data and methodology

- **Corpus:** Kannada Wikipedia (2023-11-01 dump) and AI4Bharat Sangraha (verified Kannada, shard 0).
- **Preparation** (`prism prepare-corpus` in the PRISM project): HTML/boilerplate removal, corruption and script filters, exact and MinHash
  near-duplicate removal, round-robin interleaving, a **document-level** 98/1/1 split, leakage removal between splits, and a provenance manifest with SHA-256 hashes.

| Split | Documents | Paragraphs | Characters |
|---|---:|---:|---:|
| Train | 198,754 | 1,860,129 | 476.6 M |
| Validation | 2,062 | 18,401 | 5.1 M |
| Test | 2,033 | 17,383 | 4.7 M |

- **Tokenizer** trained on 1,000,000 sampled training paragraphs only.
- **Transliteration evaluation sets** (`eval/build_transliteration_sets.py`) are English words that real Kannada sentences gloss in brackets;
  the Kannada spelling is the (silver) label and the surrounding sentence is the context. Train → STAIR lexicon (18,726 pairs);
  validation → `translit_dev.jsonl` (395); test → `translit_test.jsonl` (455).

## 8. Training configuration (PRISM)

| Setting | Value |
|---|---|
| Objective | Masked language modelling, 15% masking |
| Training tokens | 109,563,450 |
| Batch | 64 × 2 gradient-accumulation steps, sequence length 128 |
| Optimizer | AdamW, learning rate 7e-4, 5% warm-up, decay to 10% of peak, weight decay 0.01 |
| Steps | 9,000 (checkpoint every 500) |
| Seed | 13 |
| Hardware | CPU only (Intel i7-1270P laptop) |

## 9. Evaluation results

Metrics are computed by `eval/pipeline_eval.py` through the **public `POST /api/v1/transliterate` path** with the real PRISM checkpoint.
A prediction is correct when the output for the target word equals the reference spelling. The labels are silver (mined from the corpus,
not expert-verified).

| Metric | Development (395)<br>*used for tuning* | **Held-out test (455)**<br>*evaluated once, after freezing* |
|---|---:|---:|
| Top-1 | 76.46% | **76.92%** (95% CI 73.0–80.9%) |
| Top-3 | 82.03% | **83.30%** |
| Top-5 | 82.03% | **83.96%** |
| MRR | 0.790 | **0.801** |
| Top-1, word in STAIR lexicon | 89.58% | **88.73%** |
| Top-1, word not in lexicon | 41.12% | **39.45%** |
| PRISM effect on top-1 (on − off) | +2.03 pts | **+0.00 pts** |
| Character error rate, PRISM on / off | n/a | **7.56% / 8.17%** |
| Correct spelling among candidates (ceiling) | 82.0% | 84.4% |

- The test accuracy is consistent with dev, so there is no sign of overfitting from tuning on dev.
- **PRISM's top-1 gain on dev did not carry over to the test set.** On the test set, PRISM changed 22 outputs. All were wrong both with and without PRISM, but it reduced
  the character error rate. Details: [`FINAL_HELDOUT_EVALUATION_REPORT.md`](FINAL_HELDOUT_EVALUATION_REPORT.md).
- Latency (held-out run, CPU, single process): P50 124 ms, P95 464 ms per sentence. Throughput is about 6 requests/s
  (`artifacts/production_readiness/v1.0/PERFORMANCE_REPORT.md`).

## 10. Technology stack

| Area | Tools |
|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic, WebSockets |
| NLP / ML | PyTorch (CPU), SentencePiece, NLTK CMUdict, g2p-en, NumPy |
| Storage / cache | SQLite (accounts, history, phrases), in-process LRU, optional Redis |
| Frontend | React 19, Vite, Tailwind CSS, Lucide icons |
| Security | JWT, bcrypt, input-size limits, sanitized errors |
| Testing | pytest, unittest, httpx TestClient |
| Deployment | Docker (CPU image, non-root), Docker Compose |

## 11. Installation (Linux / Windows, CPU only)

Requirements: Python 3.10–3.13 (tested on 3.12 and 3.13), Node.js with npm, ~2 GB free RAM, and ~1 GB disk.
NEXUS supports both the **in-repo `PRISM/`** model (`PRISM/artifacts/checkpoints/checkpoint-10.pt` + `PRISM/artifacts/tokenizer/prism.model`) and an external sibling **`../PRISM`** directory (`artifacts/prism-s-v1/best.pt` + `artifacts/tokenizer_v2/prism_kn16k.model`). `prism_adapter.py` automatically adapts to both `PrismScorer` signatures.

### Linux / macOS
```bash
git clone https://github.com/Bhuvan-esh/Nexus.git
cd Nexus
python3 -m venv .venv
source .venv/bin/activate

# 1. CPU build of PyTorch first (the default index downloads CUDA wheels)
pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.4,<3"
# 2. Runtime + test dependencies
pip install -r requirements-dev.txt
# 3. NLTK data for g2p-en
export NLTK_DATA="$PWD/.venv/nltk_data"
python -m nltk.downloader -d "$NLTK_DATA" averaged_perceptron_tagger averaged_perceptron_tagger_eng cmudict
# 4. Point NEXUS at the in-repo PRISM model (or ../PRISM if using external prism-s-v1)
export PRISM_HOME="$PWD/PRISM"
export PRISM_CHECKPOINT="$PRISM_HOME/artifacts/checkpoints/checkpoint-10.pt"
export PRISM_TOKENIZER="$PRISM_HOME/artifacts/tokenizer/prism.model"
# 5. Check the environment
python scripts/check_env.py        # prints "environment OK"
```

### Windows (PowerShell)
```powershell
git clone https://github.com/Bhuvan-esh/Nexus.git
cd Nexus
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 1. CPU build of PyTorch first
pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.4,<3"
# 2. Runtime + test dependencies
pip install -r requirements-dev.txt
# 3. NLTK data for g2p-en
python -m nltk.downloader averaged_perceptron_tagger averaged_perceptron_tagger_eng cmudict
# 4. Point NEXUS at the in-repo PRISM model
$env:PRISM_HOME = "$PWD\PRISM"
$env:PRISM_CHECKPOINT = "$PWD\PRISM\artifacts\checkpoints\checkpoint-10.pt"
$env:PRISM_TOKENIZER = "$PWD\PRISM\artifacts\tokenizer\prism.model"
# 5. Check the environment
python scripts/check_env.py        # prints "environment OK"
```

Main environment variables: `PRISM_HOME`, `PRISM_CHECKPOINT`, `PRISM_TOKENIZER`, `PRISM_ENABLED` (0 disables PRISM),
`PRISM_REQUIRED` (1 makes readiness fail without PRISM), `PRISM_THREADS`, `NLTK_DATA`, `SECRET_KEY` (**set it outside local development**).
For the full list, see `artifacts/production_readiness/v1.0/INSTALLATION.md`.

## 12. Running the backend

**Linux / macOS:**
```bash
source .venv/bin/activate
export PRISM_HOME="$PWD/PRISM"
export PRISM_CHECKPOINT="$PRISM_HOME/artifacts/checkpoints/checkpoint-10.pt"
export PRISM_TOKENIZER="$PRISM_HOME/artifacts/tokenizer/prism.model"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

**Windows (PowerShell):**
```powershell
$env:PRISM_HOME = "$PWD\PRISM"
$env:PRISM_CHECKPOINT = "$PWD\PRISM\artifacts\checkpoints\checkpoint-10.pt"
$env:PRISM_TOKENIZER = "$PWD\PRISM\artifacts\tokenizer\prism.model"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
- Interactive API docs: http://127.0.0.1:8000/docs
- Readiness: `curl -s localhost:8000/api/v1/health/ready`
- Engine status: `curl -s localhost:8000/api/v1/engines`

## 13. Running the frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173
```
The frontend calls `http://localhost:8000` by default. To use another backend URL, set `VITE_API_URL` in `frontend/.env.local`.
The app opens directly, with no login. The chat box accepts Latin-script text only. Send mixed Kannada–English sentences through the API
(http://127.0.0.1:8000/docs → `POST /api/v1/transliterate`).

## 14. API usage

| Method | Path (also available under `/api/...`) | Purpose |
|---|---|---|
| POST | `/api/v1/transliterate` | Transliterate one text |
| POST | `/api/v1/transliterate/batch` | Several texts in one request |
| POST | `/api/v1/transliterate/pdf` | Extract and transliterate a multi-page PDF |
| WS | `/ws/transliterate`, `/api/v1/transliterate/ws` | Streaming transliteration while typing |
| GET | `/api/v1/health`, `/api/v1/health/ready` | Liveness / readiness |
| GET | `/api/v1/engines` | Engine status and fusion weights |
| GET | `/api/v1/metrics`, `/api/v1/metrics/prometheus` | Service metrics |
| POST | `/api/v1/feedback` | Submit a correction (goes to quarantine) |
| — | `/api/v1/auth/*`, `/history`, `/phrases`, `/settings`, `/evaluation/*` | Accounts, history, saved phrases, preferences, legacy benchmark |

Example:
```bash
curl -s -X POST localhost:8000/api/v1/transliterate \
     -H 'Content-Type: application/json' \
     -d '{"text": "ನಾನು laptop ಮತ್ತು mobile ಖರೀದಿಸಿದೆ"}'
```
Response (abridged):
```json
{
  "primary_output": "ನಾನು ಲ್ಯಾಪ್ಟಾಪ್ ಮತ್ತು ಮೊಬೈಲ್ ಖರೀದಿಸಿದೆ",
  "detected_language": "mixed",
  "confidence": 0.9997,
  "confidence_tier": "high",
  "words": [{"source": "laptop", "kannada": "ಲ್ಯಾಪ್ಟಾಪ್", "sources": ["phonetic", "prism", "stair"],
             "alternatives": [...], "provenance": {...}}, ...],
  "engines": {"prism_available": true, ...},
  "latency_ms": 23.6
}
```
Example (PDF upload):
```bash
curl -s -F "file=@sample_nexus_test.pdf" localhost:8000/api/v1/transliterate/pdf
```

Errors use the format `{"error": {"code": "...", "message": "...", "request_id": "..."}}`. Examples: 413 `input_too_large` (more than 5,000 characters),
422 `invalid_request`, 503 `busy`, 504 `timeout`.

## 15. Project structure

```
Nexus-main/
├── app/                          FastAPI backend
│   ├── api/v1/endpoints/         transliterate, stream, health, auth, history, phrases,
│   │                             feedback, user_settings, evaluation
│   ├── services/                 shared transliteration service
│   ├── core/                     config, security, metrics, telemetry, fusion_weights.json
│   ├── db/                       SQLite access, response cache
│   ├── pipeline/
│   │   ├── preprocessor/         normalizer, language_detector
│   │   ├── extraction/           tokenizer
│   │   ├── structural_intelligence/
│   │   │   ├── phonetic/         Engine 1
│   │   │   ├── attention/        Engine 2 adapter (PRISM)
│   │   │   └── retrieval/        Engine 3 (STAIR)
│   │   ├── postprocessor/        fusion, confidence, verification
│   │   └── orchestrator.py
│   ├── adaptive_learning/        quarantine → validation → knowledge update
│   └── main.py
├── frontend/                     React + Vite + Tailwind single-page app
├── data/stair/                   STAIR lexicon and Kannada word frequencies
├── data/evaluation/reviewed_v1/  proposed label corrections (pending expert review)
├── eval/                         evaluation scripts and dev/test sets
├── tests/                        automated tests (273)
├── artifacts/                    readiness reports, held-out results, integrity hashes
├── demo/                         demo dataset (inputs, outputs, evidence)
├── deploy/, Dockerfile, docker-compose.yml, scripts/
├── docs/                         architecture docs, presentation, and IEEE paper (`docs/paper/`)
├── src/, nexus/, main.py         legacy rule-based pipeline and CLI trace (python main.py "hello")
└── PRISM/                        in-repo PRISM package, checkpoints (`checkpoint-10.pt`), and tokenizer (`prism.model`)
```

## 16. Testing

```bash
TESTING=1 REDIS_PORT=1 python -m pytest -q tests/ --ignore=tests/smoke_test_live.py
# 273 passed, 111 subtests passed (PRISM replaced by a deterministic fake for speed)

PRISM_ENABLED=1 TESTING=1 REDIS_PORT=1 python -m pytest -q \
  tests/test_mixed_language.py tests/test_text_preservation.py tests/test_candidate_generation.py   # with the real model

python tests/smoke_test_live.py      # against a running server
```

Development evaluation: `python eval/pipeline_eval.py --data eval/data/translit_dev.jsonl --out <new dir>`.
The held-out test was evaluated once with `eval/final_heldout_eval.py`, which refuses to run again.

## 17. Docker (optional)

The local Python/Node workflow above is the primary way to run NEXUS. The CPU image mounts PRISM read-only at runtime:
```bash
export PRISM_HOST_DIR=../PRISM SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
docker compose -f deploy/docker-compose.cpu.yml up --build -d
```
The container runs as uid 1001, so the mounted checkpoint must be readable by it (`chmod a+r ../PRISM/artifacts/prism-s-v1/best.pt`).
Verification status (image built, container healthy, real PRISM loaded): [`DOCKER_VERIFICATION_REPORT.md`](DOCKER_VERIFICATION_REPORT.md).

## 18. Limitations

- The labels are silver (corpus glosses) and have not been checked by a Kannada expert. Some reported “errors” are acceptable variants.
- Candidate coverage caps top-1 at ~84% on the test set. Vowel-length and ಶ/ಷ variants, non-English foreign names and noisy labels are the main causes.
- STAIR can prefer a rare or misspelled attested form (e.g. Einstein → ಐನ್ಸೆನ್, hydrogen → ಹೈಡೋಜನ್). Some glosses are translations
  (hospital → ಆಸ್ಪತ್ರೆ).
- PRISM's contribution is small. It did not improve held-out top-1, only the character error rate.
- English heteronyms (*read*, *live*) are not disambiguated by English grammar.
- CPU-bound: about 6 requests/s per process.
- Romanised Kannada (“namaskara”) is handled only partially.

## 19. Future enhancements

Expert-reviewed gold labels; a neural character-level candidate generator; a larger PRISM trained on a GPU; INT8/ONNX inference;
heteronym disambiguation; reverse transliteration and other Indic scripts; browser and keyboard integrations.

## 20. License and usage

No open-source licence has been chosen for the NEXUS source code. It is an academic mini project. All rights are reserved by the authors,
and reuse requires their permission. Data used by NEXUS keeps its own licence:

- Kannada Wikipedia text: CC BY-SA 3.0 / GFDL (© Wikipedia contributors). Share-alike applies to redistributed derivatives.
- AI4Bharat Sangraha: CC BY 4.0 (Khan et al., 2024, *IndicLLMSuite*).
- Alar Kannada–English dictionary (`data/alar/`): ODbL, © V. Krishna.
- `data/stair/` files are derived word lists and counts. Keep the attribution in `data/stair/README.md` with any copy.
