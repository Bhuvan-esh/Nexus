# NEXUS: English-to-Kannada Transliteration System

> **Document Control Version**: 2.0 (PRD) & 1.0 (Implementation Plan) | **Under the Guidance of**: Dr. Girish L

---

## 📌 Executive Summary & Scope Baseline

**NEXUS** is an NLP-driven English-to-Kannada transliteration system designed to convert English text written in the Latin alphabet into Kannada script while faithfully preserving the pronunciation of the source text.

```
       [ Latin-Script English Input ]
                     │
                     ▼
             ┌───────────────┐
             │  N E X U S    │
             └───────────────┘
                     │
                     ▼
    [ Kannada-Script Phonetic Rendering ]
```

### 🚨 Critical Scope Guardrail: Transliteration vs. Translation

NEXUS performs **phonetic transliteration**, **NOT semantic translation**:
* **Transliteration (In Scope)**: Representing source pronunciation in another script.
  * `"Hello"` $\rightarrow$ **`"ಹೆಲ್ಲೋ"`**
  * `"Computer"` $\rightarrow$ **`"ಕಂಪ್ಯೂಟರ್"`**
  * `"Good morning"` $\rightarrow$ **`"ಗುಡ್ ಮಾರ್ನಿಂಗ್"`**
* **Translation (Out of Scope)**: Converting meaning into target language vocabulary.
  * `"Hello"` $\rightarrow$ `"ನಮಸ್ಕಾರ"` *(Incorrect behaviour for NEXUS)*

---

## 🎯 Project Goals & Non-Goals

### Core Objectives
1. **Phonetic Fidelity**: Faithfully render spoken English sounds in Kannada script without substituting semantic equivalents.
2. **Context & Span Handling**: Process isolated words, multi-word phrases, and full sentences while preserving token sequence, spacing, punctuation, URLs, emails, and code spans.
3. **Structured Entity Grounding (STAIR)**: Consistently resolve proper nouns, personal names, geographical entities, and domain terms via a hierarchical Table of Contents (ToC) retrieval index.
4. **Disambiguation & Confidence Routing**: Combine rule-based phonetics, STAIR retrieval, and contextual scoring to auto-accept high-confidence outputs, surface alternatives, or flag low-confidence tokens.
5. **Safe Adaptive Learning (Kafka + 3-Gate Quarantine)**: Capture user corrections non-blockingly and validate them through phonetic sanity, multi-session consensus, and ToC slot resolution before hot-updating the lexicon.
6. **Unicode Normalization & Benchmarking**: Enforce render-safe Kannada NFC output and quantify performance using CER, WER, Top-1/Top-3 Accuracy, and p50/p95 Latency.

### Explicit Non-Goals
* Semantic English-to-Kannada translation.
* Speech recognition (ASR), text-to-speech (TTS), or image OCR transliteration.
* Unverified online learning directly from raw user inputs without quarantine validation.

---

## 💡 The Core Problem: Irregular English Orthography

English spelling does not map one-to-one to pronunciation. Letter combinations produce varying sounds, silent letters occur frequently, and word stress alters phonetics. Conversely, Kannada script is predominantly phonetic and syllabic (alphasyllabary/abugida).

| Challenge | Illustrative Pattern | Potential Failure / Risk | NEXUS Handling Strategy |
| :--- | :--- | :--- | :--- |
| **Multiple Pronunciations** | `"read"` (present /riːd/ vs. past /rɛd/) | Contextual mismatch | Sentence-level context modeling ($X(k, \text{ctx})$) |
| **Silent Letters** | `"know"`, `"write"`, `"psychology"` | Naive phonetic artifacts (`"ಕ್ನೋವ್"`) | Grapheme-to-Phoneme (G2P) analysis (CMUdict + `g2p-en`) & dictionary lookup |
| **Digraphs** | `"sh"`, `"ch"`, `"ph"`, `"th"` | Character-by-character distortion | Multi-character subword / phoneme tokenization |
| **Vowel Variations** | `"a"` in `"cat"`, `"car"`, `"call"`, `"about"` | Unintended vowel diacritics | Lexical and acoustic phonetic representation |
| **Proper Nouns & Names** | Non-standard or foreign spellings | Inconsistent or mangled renderings | STAIR ToC hierarchical entity retrieval & canonical aliases |
| **Protected Spans** | `https://example.com`, `user@domain.com` | Corrupted URLs or email addresses | Byte-exact protected span isolation before transliteration |

---

## 📋 Illustrative Transliteration Matrix

| Input Type | English Input | Illustrative Kannada Output | Policy / Notes |
| :--- | :--- | :--- | :--- |
| **Common Word** | `Hello` | `ಹೆಲ್ಲೋ` | Phonetic rendering; strictly not `"ನಮಸ್ಕಾರ"` |
| **Technical Vocabulary** | `Machine learning` | `ಮಷೀನ್ ಲರ್ನಿಂಗ್` | G2P + phoneme-to-Kannada mapping |
| **Borrowed / Loanword** | `Computer` | `ಕಂಪ್ಯೂಟರ್` | Standard conventional borrowing |
| **Multi-Word Phrase** | `Good morning` | `ಗುಡ್ ಮಾರ್ನಿಂಗ್` | Preserves word sequence and spacing |
| **Full Sentence** | `The school is open.` | `ದ ಸ್ಕೂಲ್ ಈಸ್ ಓಪನ್.` | Punctuation and structure retained |
| **Proper Noun (City)** | `Bangalore` | `ಬ್ಯಾಂಗಲೋರ್` | Strict phonetic (vs. conventional `"ಬೆಂಗಳೂರು"`) |
| **Personal Name** | `Bhuvanesh` | `ಭುವನೇಶ್` | Dedicated name transliteration handling |
| **Protected Spans** | `https://example.com` | `https://example.com` | URLs, emails, and code spans preserved verbatim |

---

## 🏗️ System Architecture & Pipeline

NEXUS uses a modular NLP architecture designed for independent unit testing, real-time streaming, benchmarking, and safe adaptive updates.

```mermaid
flowchart TD
    A[English Latin Input] --> B[Input Validation & Guardrails]
    B --> C[Preprocessing & Normalization]
    C --> D[Tokenizer & Protected Span Identifier]
    D --> E[Pronunciation Analysis / G2P]
    E --> F[Kannada Candidate Generator]
    F --> G[Lexicon / Exception Lookup]
    F --> H[Contextual Candidate Ranker]
    G --> H
    H --> I[Candidate Selection & Fallback Logic]
    I --> J[Post-Processing & Kannada Unicode Normalization]
    J --> K[Final Kannada Transliteration Output]
```

### Detailed Pipeline Stages (`app/pipeline/orchestrator.py`)

1. **Unicode Normalization & Guardrails (`KannadaNormalizer`)**: Cleans whitespace, removes orphan zero-width characters while preserving valid ZWJ sequences, and normalizes Unicode to NFC.
2. **Language & Script Detection (`LanguageDetector`)**: Classifies input as English (`en`), Romanized Kannada (`kn-Latn`), native Kannada (`kn`), or Code-Mixed (`mixed`), passing native Kannada through directly.
3. **Akshara & Protected Span Tokenization (`AksharaTokenizer`)**: Segments text into transliterable words, punctuation, whitespace, and non-transliterable protected spans (URLs, emails, code tokens).
4. **Tri-Branch Structural Intelligence (`TriBranchCoordinator`)**:
   * **Branch 1 — Rule-Based & Sandhi Engine**: Applies phonetic mapping rules, Kannada Sandhi transformations (Lopa, Aadesha, Aagama), and Akshara orthographic validation (`PhoneticValidator`).
   * **Branch 2 — STAIR Retrieval (`STAIRRetriever` & `StructuredToCTree`)**: Queries a hierarchical Table of Contents (ToC) tree via an inverted alias index (`0.98` confidence on exact alias match, `0.85` on prefix match), supporting zero-downtime hot updates (`register_verified_node`).
   * **Branch 3 — Contextual Attention Engine**: Disambiguates polyphonic/context-dependent tokens and exposes the inference hook (`models/checkpoints/`) for upcoming neural model weights.
5. **Candidate Fusion (`CandidateFusion`)**: Merges outputs across all three branches using Weighted Reciprocal Rank Fusion (RRF) with cross-branch consensus bonuses.
6. **Confidence Calibration & Verification Routing (`ConfidenceScorer`, `VerificationRouter`)**:
   * **High ($\ge 0.85$)**: `accept` — auto-resolved primary output.
   * **Medium ($0.50 \le c < 0.85$)**: `alternatives` — primary output with top-3 ranked alternatives.
   * **Low ($< 0.50$)**: `manual_verification` — flagged for user inspection.
7. **Post-Processing & Output Reconstruction**: Reconstructs spacing, punctuation, and protected spans with final Kannada NFC normalization.

### 🖥️ End-to-End Pipeline Execution Trace

```text
Enter English text: hello

INPUT:                  hello
VALIDATION:             Input accepted
NORMALIZATION:          hello
TOKENIZATION:           ['hello']
PRONUNCIATION ANALYSIS: hello -> [CMUdict / G2P phoneme sequence]
CANDIDATE GENERATION:   hello: dictionary, phonetic rules -> ಹೆಲ್ಲೋ
CANDIDATE SELECTION:    hello -> ಹೆಲ್ಲೋ
POST-PROCESSING:        ಹೆಲ್ಲೋ
FINAL OUTPUT:           ಹೆಲ್ಲೋ
```

---

## 🧮 Hybrid Algorithmic Formulation

### 1. Candidate Generation
For any English token $w$, let $D(w)$ denote candidates from the curated lexicon / STAIR ToC and $R(w)$ denote candidates synthesized by phonetic rules:

$$C(w) = D(w) \cup R(w)$$

If $C(w) = \emptyset$, the token is routed to the unknown-word fallback module.

### 2. Candidate Scoring & Selection
Each candidate $k \in C(w)$ is evaluated using a weighted multi-factor objective:

$$\text{Score}(k \mid w, \text{ctx}) = \alpha \cdot P(k, w) + \beta \cdot L(k, w) + \gamma \cdot X(k, \text{ctx})$$

Where:
* $P(k, w) \in [0, 1]$: Phonetic correspondence score between source sound units and candidate $k$.
* $L(k, w) \in [0, 1]$: Lexical evidence score based on dictionary/STAIR frequency and verified status.
* $X(k, \text{ctx}) \in [0, 1]$: Contextual fit score given surrounding tokens $\text{ctx}$.
* $\alpha, \beta, \gamma \ge 0$: Non-negative weights (context-free baseline: $\alpha = 0.5, \beta = 0.5, \gamma = 0.0$).

### 3. Selection & Fallback Decision
$$k^* = \arg\max_{k \in C(w)} \text{Score}(k \mid w, \text{ctx})$$

$$\text{Output}(w) = \begin{cases} k^* & \text{if } \text{Score}(k^* \mid w, \text{ctx}) \ge \tau \\ \text{Fallback}(w) & \text{if } \text{Score}(k^* \mid w, \text{ctx}) < \tau \end{cases}$$

---

## ⚙️ Backend Architecture (`app/` & `src/`)

NEXUS runs a production FastAPI backend (`app/main.py`) with dual route mounting (`/api/v1/*` and `/api/*`) alongside the `src/` G2P engine (`src/api.py`, `src/pronunciation.py`, `src/phoneme_mapping.py`) and `nexus/` standalone stdlib CLI prototype.

### 1. API & Real-Time Streaming (`app/api/v1/endpoints/`)
* **Transliteration (`transliterate.py`, `stream.py`)**: REST single/batch endpoints and real-time WebSocket streaming (`/ws/transliterate`) emitting stage progress, token candidates, and completion events.
* **Authentication (`auth.py`, `app/core/security.py`)**: JWT + bcrypt authentication, email verification flow, Google login auto-provisioning, and profile updates.
* **Persistence (`history.py`, `phrases.py`, `user_settings.py`, `feedback.py`)**: Chat history, saved phrasebook CRUD, display preferences, and user correction logging.
* **Evaluation (`evaluation.py`)**: Serves live benchmark reports and metrics to the frontend dashboard.

### 2. Caching & Storage (`app/db/`)
* **Hot Cache (`cache.py`)**: Async Redis cache (`REDIS_CACHE_TTL=86400`) with automatic in-memory LRU fallback when Redis is unavailable or in test mode.
* **Database (`database.py`)**: Unified persistence supporting PostgreSQL (Supabase via `asyncpg`/`psycopg2`) with automatic local SQLite (`nexus.db`) fallback.

### 3. Kafka Quarantine & 3-Gate Adaptive Learning (`app/adaptive_learning/`)
User corrections are never written directly into the live dictionary. Instead, they flow through an asynchronous quarantine pipeline:
* **Non-Blocking Producer (`QuarantineProducer`)**: Publishes raw user corrections (`<1ms`) to the Kafka topic `raw-corrections-quarantine` (with an in-memory buffer fallback for offline/dev environments).
* **3-Gate Validation Worker (`QuarantineValidator`)**:
  1. **Gate A — Phonetic & Orthographic Sanity**: Verifies legal Kannada Unicode/Akshara structure via `PhoneticValidator` and checks consonant skeletal overlap (`>= 0.35` or matching initial consonant) to reject spam or vandalism.
  2. **Gate B — Multi-User Consensus**: Tracks distinct `session_id` confirmations and requires `consensus_threshold >= 2` before promotion.
  3. **Gate C — STAIR ToC Slot Resolution**: Classifies verified terms into hierarchical paths (e.g., `geography/places/verified`, `culture/festivals/verified`, `lexicon/general/user_verified`).
* **Knowledge Updater (`KnowledgeUpdater` & `stair-toc-sync`)**: Hot-updates the live `STAIRRetriever` ToC tree without restarting the server.

---

## 📱 Frontend Architecture (`frontend/`)

Built with **React 18**, **Vite 6**, **Tailwind CSS 3**, and **Lucide Icons** around the **"Warm paper, living voice"** design system (`#F5F1EA` tactile paper canvas, strict 60/30/10 token discipline, and 1px borders at 8% ink).

* **Chat Workspace (`pages/Chat.jsx`, `components/Orb.jsx`, `components/ChatMessage.jsx`)**:
  * Connects to `/ws/transliterate` for live stage-by-stage token resolution.
  * Features the 4-state **NEXUS Orb** (Idle, Typing, Thinking, Resolved), interlinear English-above-Kannada alignment, and protected-span integrity badges.
* **Interactive Lab (`pages/Lab.jsx`)**:
  * Live transliteration playground inspecting the fail-closed confidence threshold $\tau$ against backend pipeline weights ($\alpha=0.5, \beta=0.5, \gamma=0.0$).
* **Evaluation Dashboard (`pages/Evaluation.jsx`)**:
  * Displays CER, WER, Top-1/Top-3 Accuracy, and p50/p95 Latency pulled from backend benchmark runs.
* **Features & Inspector Panel (`components/FeaturesPanel.jsx`, `components/TokenInspector.jsx`)**:
  * **Proof**: Displays pipeline stage trace and candidate ranking scores.
  * **Batch**: Multi-line batch transliteration with instant results.
  * **Token Inspector**: Click any token to inspect its phonetic source, candidate list, and submit corrections.
* **Navigation, Auth & Productivity (`pages/Auth.jsx`, `components/Sidebar.jsx`, `components/CommandPalette.jsx`, `components/SettingsModal.jsx`)**:
  * Email/Google authentication, searchable/pinnable chat history, saved phrasebook, display preferences, and a `Ctrl+K` Command Palette.
* **Design Specifications**: See [docs/frontend_design.md](docs/frontend_design.md) and [docs/NEXUS_Frontend_Design_Specification.md](docs/NEXUS_Frontend_Design_Specification.md).

---

## 💻 Repository Structure

```text
NEXUS/
├── app/                              # Modular FastAPI Backend & Adaptive Learning
│   ├── adaptive_learning/            # Kafka QuarantineProducer, 3-Gate QuarantineValidator, KnowledgeUpdater
│   ├── api/v1/endpoints/             # auth, transliterate, stream, history, phrases, feedback, evaluation, health
│   ├── core/                         # Config, constants (thresholds/Unicode), JWT/bcrypt security, telemetry
│   ├── db/                           # PostgreSQL/SQLite persistence & Redis/LRU hot cache
│   ├── pipeline/                     # 7-stage orchestrator: extraction, preprocessor, postprocessor, structural_intelligence (STAIR, Sandhi, Attention)
│   ├── schemas/                      # Pydantic request/response, auth, chat, and feedback models
│   ├── workers/                      # Background quarantine worker entrypoint
│   └── main.py                       # FastAPI app & WebSocket server
├── src/                              # Core G2P & Phoneme Mapping Engine
│   ├── pronunciation.py              # CMUdict + g2p-en + NLTK pronunciation analyzer
│   ├── phoneme_mapping.py            # ARPAbet-to-Kannada phonetic mapping
│   ├── candidate_generator.py        # Dictionary & phoneme candidate synthesis
│   ├── candidate_ranker.py           # Multi-factor candidate ranking
│   ├── transliteration.py            # Streaming pipeline orchestrator
│   └── api.py                        # FastAPI REST & normalized WebSocket server
├── nexus/                            # Standalone Python stdlib CLI prototype
├── frontend/                         # React 18 + Vite + Tailwind CSS SPA
│   ├── src/components/               # Orb, ChatMessage, FeaturesPanel, TokenInspector, Sidebar, CommandPalette, SettingsModal
│   ├── src/pages/                    # Chat, Lab, Evaluation, Auth
│   └── src/services/                 # api.js, stream.js, text.js
├── eval/                             # Automated Benchmarking Harness
│   ├── benchmark.py                  # CER, WER, Top-1/Top-3 Accuracy & p50/p95 Latency profiler
│   ├── run_eval.py                   # G2P dataset evaluation runner
│   ├── data/                         # kannada_benchmark.json
│   └── results/                      # Generated JSON benchmark reports
├── tests/                            # Unit, Integration & Live Smoke Tests
│   ├── smoke_test_live.py            # End-to-end live server smoke tests
│   └── test_*.py                     # Pipeline, STAIR, Kafka quarantine, G2P, API, Auth & WebSocket tests
├── data/                             # Corpus datasets & lexicons
├── docs/                             # Design specifications & architecture documentation
├── Dockerfile                        # Backend container definition
├── docker-compose.yml                # Full-stack local orchestration (API, Postgres, Redis, Kafka)
├── main.py                           # CLI execution trace runner
├── run_tests.py                      # Unified test runner
├── requirements.txt                  # Python dependencies
└── README.md                         # Project documentation
```

---

## 🛠️ Technology Stack

| Domain | Tool / Library | Purpose |
| :--- | :--- | :--- |
| **Backend API** | FastAPI, Uvicorn, WebSockets | Async REST endpoints and real-time keystroke streaming |
| **Frontend UI** | React 18, Vite 6, Tailwind CSS 3, Lucide | Responsive SPA with custom Warm Paper design system |
| **Phonetics & G2P** | `cmudict`, `g2p-en`, `nltk` | English grapheme-to-phoneme conversion & syllable mapping |
| **Unicode & Text** | `unicodedata`, `regex` | NFC normalization & Akshara syllabic tokenization |
| **Persistence** | SQLAlchemy, PostgreSQL (`asyncpg`/`psycopg2`), SQLite | Unified user, history, phrasebook, and feedback storage |
| **Caching & Streaming** | Redis, In-memory LRU, Kafka (`aiokafka`) | Low-latency caching, telemetry, and 3-gate quarantine queue |
| **Security** | JWT, `bcrypt` | Password hashing, token auth, and email/Google verification |
| **Evaluation & Testing** | `editdistance`, `jiwer`, `unittest`, `pytest`, `httpx` | CER/WER/Latency benchmarking and automated regression suites |
| **Containerization** | Docker, Docker Compose | Reproducible multi-service local and production deployment |

---

## 🚀 Getting Started

### 1. Clone the Repository
```bash
git clone https://github.com/Bhuvan-esh/Nexus.git
cd Nexus
```

### 2. Set Up a Virtual Environment & Install Dependencies
```bash
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\Activate.ps1

# Linux / macOS
source venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
```

*(Optional for offline G2P demos)* Pre-download NLTK corpora:
```bash
python -m nltk.downloader averaged_perceptron_tagger averaged_perceptron_tagger_eng cmudict
```

### 3. Start the FastAPI Backend Server
```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Interactive API docs: `http://127.0.0.1:8000/docs`

### 4. Start the React Frontend
```bash
cd frontend
npm install
npm run dev
```
Open in browser: `http://localhost:5173`

### 5. Run with Docker Compose *(Optional Full Stack: API + Postgres + Redis + Kafka)*
```bash
docker compose up --build
```

### 6. Run Tests & Benchmarks
```bash
# Run unit & integration test suite
python run_tests.py

# Run pytest across all test modules
pytest tests/

# Run live smoke tests (requires backend running on port 8000)
python tests/smoke_test_live.py

# Run benchmark evaluation
python eval/benchmark.py
```

---

## 📊 Evaluation & Benchmarking Strategy

### Core Metrics
1. **Character Error Rate (CER)**: Normalized Levenshtein distance at character level:
   $$\text{CER} = \frac{S + D + I}{N}$$
2. **Word Error Rate (WER)**: Token-level substitution, deletion, and insertion rate.
3. **Top-1 & Top-3 Accuracy**: Exact match against reference Kannada renderings.
4. **Latency (p50 & p95)**: Inference responsiveness per token and per sentence.

### Evaluation Test Set Categories
* Common vocabulary with regular phonetic spelling.
* Words with silent letters and irregular English orthography (`"knife"`, `"doubt"`).
* Vowel digraphs and polyphonic consonants (`"ch"`, `"th"`, `"ph"`).
* Multi-syllable words, full sentences, punctuation, and protected spans.
* Personal, geographical, and organizational proper nouns (STAIR ToC entities).
* Out-of-vocabulary (OOV) and low-confidence test cases.

---

## 🔍 Error Taxonomy & Diagnostics

| Error Category | Root Cause | Diagnostic & Mitigation Strategy |
| :--- | :--- | :--- |
| **G2P Mismatch** | English spelling incorrectly mapped to phonemes | Review CMUdict/`g2p-en` transcription in `src/pronunciation.py` |
| **P2G Mismatch** | Correct phonemes rendered with wrong Kannada glyphs | Audit phoneme-to-Kannada mapping table in `src/phoneme_mapping.py` |
| **Syllabification Defect** | Misplaced consonant clusters or missing virama | Inspect conjunct formation and halant (`್`) validation in `PhoneticValidator` |
| **Lexicon / STAIR Divergence** | System overrides preferred conventional spelling | Adjust RRF fusion weights or register canonical node in `STAIRRetriever` |
| **Contextual Error** | Polyphonic word misclassified | Incorporate local context features in Attention Branch (`models/checkpoints/`) |
| **Unicode Malformation** | Malformed combining character sequence | Enforce NFC normalization via `KannadaNormalizer.normalize()` |

---

## 📅 Development Status & Roadmap

| Phase | Milestone | Status | Summary |
| :---: | :--- | :---: | :--- |
| **Phase 1–2** | Foundation & Core Engine | ✅ Done | Preprocessing, Akshara tokenizer, G2P, Sandhi & Phonetic rules, STAIR ToC retriever |
| **Phase 3–4** | Fusion, Streaming & Caching | ✅ Done | Weighted RRF fusion, confidence routing, Redis/LRU cache, WebSocket streaming |
| **Phase 5** | Adaptive Learning Loop | ✅ Done | Kafka quarantine producer, 3-gate validation worker, live STAIR ToC hot-updates |
| **Phase 6** | Full-Stack Bridge & Eval | ✅ Done | React 18 SPA (Chat, Lab, Evaluation, Batch, Auth), Postgres/SQLite DB, `eval/benchmark.py`, test suites |
| **Phase 7** | Custom ML Model Integration | 🔄 Next | Hook trained neural weights into `model_runner.py`, calibrate fusion weights, benchmark CER/WER |

---

## 👥 Project Team & Academic Governance

* **Project**: NEXUS
* **Authors / Developers**: J Bhuvanesh, S. Md. Naqeeb, Nitin S
* **Under the Guidance of**: Dr. Girish L
* **Department**: AI & ML, AI & DS
