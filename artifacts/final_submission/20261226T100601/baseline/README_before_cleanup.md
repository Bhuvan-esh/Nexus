# NEXUS: English-to-Kannada Transliteration System

> **Document Control Version**: 2.0 (PRD) & 1.0 (Implementation Plan) | **Date**: October 2026  
> **Under the Guidance of**: Dr.Girish L  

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
2. **Context & Span Handling**: Process isolated words, multi-word phrases, and full sentences while preserving token sequence, spacing, and punctuation.
3. **Specialized Vocabulary**: Consistently handle proper nouns, personal names, geographical entities, technical terms, and acronyms.
4. **Disambiguation & Fallback**: Resolve context-dependent pronunciations using surrounding evidence; provide graceful fallbacks and uncertainty indicators for low-confidence or out-of-vocabulary (OOV) inputs.
5. **Unicode Normalization**: Prevent broken combining sequences and ensure standard, render-safe Kannada Unicode output.
6. **Empirical Benchmarking**: Quantify performance against held-out test sets using standardized metrics (CER, WER, Exact Match).

### Explicit Non-Goals (Phase 1)
* Semantic English-to-Kannada translation.
* Kannada-to-English translation or transliteration.
* Romanized Kannada (Kanglish) to Kannada script conversion.
* Speech recognition (ASR), text-to-speech (TTS), or real-time voice translation.
* Image OCR transliteration.
* Automated unverified online learning from user inputs.

---

## 💡 The Core Problem: Irregular English Orthography

English spelling does not map one-to-one to pronunciation. Letter combinations produce varying sounds, silent letters occur frequently, and word stress alters phonetics. Conversely, Kannada script is predominantly phonetic and syllabic (alphasyllabary/abugida).

| Challenge | Illustrative Pattern | Potential Failure / Risk | NEXUS Handling Strategy |
| :--- | :--- | :--- | :--- |
| **Multiple Pronunciations** | `"read"` (present /riːd/ vs. past /rɛd/) | Contextual mismatch | Sentence-level context modeling ($X(k, \text{ctx})$) |
| **Silent Letters** | `"know"`, `"write"`, `"psychology"` | Naive phonetic artifacts (`"ಕ್ನೋವ್"`) | Grapheme-to-Phoneme (G2P) analysis & dictionary lookup |
| **Digraphs** | `"sh"`, `"ch"`, `"ph"`, `"th"` | Character-by-character distortion | Multi-character subword / phoneme tokenization |
| **Vowel Variations** | `"a"` in `"cat"`, `"car"`, `"call"`, `"about"` | Unintended vowel diacritics | Lexical and acoustic phonetic representation |
| **Proper Nouns & Names** | Non-standard or foreign spellings | Inconsistent or mangled renderings | Curated name lexicon & canonical spelling policy |
| **Loanword Conventions** | Established vs. phonetic place names | Discrepancy between phonetics & conventions | Documented canonical preference hierarchy |

---

## 📋 Illustrative Transliteration Matrix

| Input Type | English Input | Illustrative Kannada Output | Policy / Notes |
| :--- | :--- | :--- | :--- |
| **Common Word** | `Hello` | `ಹೆಲ್ಲೋ` | Phonetic rendering; strictly not `"ನಮಸ್ಕಾರ"` |
| **Technical Vocabulary** | `Machine learning` | `ಮಷೀನ್ ಲರ್ನಿಂಗ್` | Documented technical vocabulary policy |
| **Borrowed / Loanword** | `Computer` | `ಕಂಪ್ಯೂಟರ್` | Standard conventional borrowing |
| **Multi-Word Phrase** | `Good morning` | `ಗುಡ್ ಮಾರ್ನಿಂಗ್` | Preserves word sequence and spacing |
| **Full Sentence** | `The school is open.` | `ದ ಸ್ಕೂಲ್ ಈಸ್ ಓಪನ್.` | Punctuation and structure retained |
| **Proper Noun (City)** | `Bangalore` | `ಬ್ಯಾಂಗಲೋರ್` | Strict phonetic (vs. conventional `"ಬೆಂಗಳೂರು"`) |
| **Personal Name** | `Bhuvanesh` | `ಭುವನೇಶ್` | Dedicated name transliteration handling |
| **Protected Spans** | `https://example.com` | `https://example.com` | URLs, emails, and code spans preserved |

---

## 🏗️ System Architecture & Pipeline

NEXUS combines three independent engines. Each one contributes evidence that is kept, with its provenance, all the way to the API response.

```mermaid
flowchart TD
    A[English Latin Input] --> B[Validation, NFC normalization, protected spans]
    B --> C[Tokenizer: words / punctuation / URLs / numbers / Kannada]
    C --> E1["Engine 1 - Phonetic<br/>CMUdict -> g2p-en -> rules (English reading)<br/>+ Indian-romanization reading, acronyms"]
    C --> E3["Engine 3 - STAIR<br/>verified lexicon + ToC entities<br/>attested corpus spellings, Kannada word frequencies"]
    E1 --> P[Candidate pool per word]
    E3 --> P
    P --> E2["Engine 2 - PRISM<br/>Kannada encoder-only MLM<br/>masked pseudo-log-likelihood in sentence context"]
    P --> F["Fusion: alpha*P + beta*L + delta*F + gamma*X<br/>(weights tuned on dev data)"]
    E2 --> F
    F --> O[Kannada output + ranked alternatives + confidence + provenance]
```

| Engine | Location | Responsibility | Never does |
| :--- | :--- | :--- | :--- |
| **1. Phonetic** | `app/pipeline/structural_intelligence/phonetic/` (+ `src/pronunciation.py`, `src/phoneme_mapping.py`) | Pronunciation (CMUdict, g2p-en, rules), alternative pronunciations, Indian names via a romanization reader, acronyms (DNA → ಡಿಎನ್ಎ), spelling variants | Use context or lexicons |
| **2. PRISM** | `../PRISM` (separate project), adapter `attention/prism_adapter.py` | Scores the pooled Kannada candidates in the Kannada sentence context (left context = already decided words, right context = provisional spellings) | Generate candidates or read English |
| **3. STAIR** | `retrieval/stair_retriever.py`, data in `data/stair/` | Verified spellings (team lexicon, ToC entities, adaptive-learning updates), spellings attested as `<Kannada> (<English>)` glosses in the PRISM training corpus, Kannada word frequencies | Override the strict-phonetic policy for exonyms |

If PRISM is unavailable (no checkpoint, `PRISM_ENABLED=0`, torch missing), NEXUS keeps working: the response reports `prism_available: false` and fusion renormalizes the remaining weights.

### Detailed Pipeline Stages

1. **Input Layer & Validation**: Verifies Latin-script input, checks boundary length limits, rejects empty inputs, and isolates protected spans (URLs, code, emails).
2. **Preprocessing & Normalization**: Strips excessive whitespace while preserving semantic casing metadata and punctuation.
3. **Tokenization / Segmentation**: Breaks input into sentences, words, subwords, and punctuation tokens.
4. **Pronunciation Analysis (G2P)**: Maps graphemic patterns into phonetic representations using CMU Pronouncing Dictionary and G2P engines (e.g., `g2p-en` / `Phonetisaurus`).
5. **Candidate Generation**: Generates viable Kannada-script representations combining lexicon lookups and phonetic rule synthesis.
6. **Candidate Ranking & Selection**: Evaluates candidate validity using weighted acoustic, lexical, and contextual scoring.
7. **Post-Processing & Output Normalization**: Enforces Unicode Kannada block consistency, handles virama / vowel-modifier rules, and reconstructs spacing and punctuation.

### 🖥️ End-to-End Pipeline Execution Trace

The CLI execution trace below illustrates how an English token flows through each modular stage of the pipeline in real-time:

```text
Enter English text: hello

INPUT:
hello

VALIDATION:
Input accepted

NORMALIZATION:
hello

TOKENIZATION:
['hello']

PRONUNCIATION ANALYSIS:
hello: no configured multi-letter pattern; individual-letter rules will be used

CANDIDATE GENERATION:
hello: dictionary, phonetic rules -> ಹೆಲ್ಲೋ

CANDIDATE SELECTION:
hello -> ಹೆಲ್ಲೋ (score 150, dictionary, phonetic rules)

POST-PROCESSING:
ಹೆಲ್ಲೋ

FINAL OUTPUT:
ಹೆಲ್ಲೋ
```

---

## 🧮 Proposed Hybrid Algorithmic Formulation

NEXUS employs a hybrid architecture pairing a high-precision lexicon dictionary with an adaptable phonetic rule engine.

### 1. Candidate Generation Formula
For any English token $w$, let $D(w)$ denote candidates from the curated dictionary and $R(w)$ denote candidates synthesized by phonetic rules:

$$C(w) = D(w) \cup R(w)$$

If $C(w) = \emptyset$, the token is routed to the unknown-word fallback module.

### 2. Candidate Scoring & Selection Formula
Each candidate $k \in C(w)$ is evaluated using a weighted multi-factor objective:

$$\text{Score}(k \mid w, \text{ctx}) = \alpha \cdot P(k, w) + \beta \cdot L(k, w) + \gamma \cdot X(k, \text{ctx})$$

Where:
* $P(k, w) \in [0, 1]$: Phonetic correspondence score between source sound units and candidate $k$.
* $L(k, w) \in [0, 1]$: Lexical evidence score based on dictionary frequency and approved status.
* $X(k, \text{ctx}) \in [0, 1]$: Contextual fit score given surrounding tokens $\text{ctx}$.
* $\alpha, \beta, \gamma \ge 0$: Non-negative weights tuned on validation data (for context-free baseline: $\gamma = 0, \alpha + \beta = 1$).

### 3. Selection & Fallback Decision
$$k^* = \arg\max_{k \in C(w)} \text{Score}(k \mid w, \text{ctx})$$

$$\text{Output}(w) = \begin{cases} k^* & \text{if } \text{Score}(k^* \mid w, \text{ctx}) \ge \tau \\ \text{Fallback}(w) & \text{if } \text{Score}(k^* \mid w, \text{ctx}) < \tau \end{cases}$$

Where $\tau$ is the empirically calibrated confidence threshold.

---

### 4. Implemented Fusion (`app/pipeline/postprocessor/fusion.py`)

The implemented score extends the formulation above with a corpus-frequency term and phonetic gating:

$$\text{Score}(k) = \alpha P_k + \beta L_k + \delta\,(F_k \cdot P_k) + \gamma\,(X_k \cdot P_k)$$

* $P_k$ – phonetic score relative to the best phonetic candidate (STAIR-only candidates get partial credit from character similarity).
* $L_k$ – STAIR retrieval confidence (verified > attested > exonym; fuzzy matches discounted).
* $F_k = \log(1+c_k)/\log(1+\max c)$ – corpus frequency of the spelling (0 for unseen spellings; exonyms get none).
* $X_k = \exp((s_k - s_{\max})/T)$ – PRISM evidence from the summed masked pseudo-log-likelihood $s_k$ in context.
* Gating by $P_k$ stops a frequent or fluent but phonetically unrelated Kannada word from winning.

Weights, $T$ and the confidence temperature are tuned only on the dev split by `eval/fusion_eval.py tune` and stored with their provenance in `app/core/fusion_weights.json`. The confidence is a softmax over fused scores whose temperature minimizes the dev negative log-likelihood of the correct spelling.

## 💻 Repository Structure

```
NEXUS/
├── app/                     # Production Modular FastAPI Engine & Services
│   ├── api/                 # API routers, dependency injection & REST endpoints
│   │   └── v1/endpoints/    # auth, transliterate, stream, history, phrases, feedback, evaluation
│   ├── core/                # System settings, security (JWT/bcrypt), constants, telemetry
│   ├── db/                  # SQLite fallback + Supabase PostgreSQL session management & caching
│   ├── pipeline/            # 7-stage transliteration & tri-branch structural engine
│   │   ├── extraction/      # Akshara segmentation & entity tokenization
│   │   ├── preprocessor/    # Normalization, language detection, base phonetics
│   │   ├── postprocessor/   # Weighted RRF Candidate Fusion, confidence scorer, verification
│   │   └── structural_intelligence/ # phonetic/ (Engine 1), attention/prism_adapter.py (Engine 2),
│   │                                # retrieval/ (Engine 3: STAIR), coordinator.py, rule_based/ (legacy)
│   ├── adaptive_learning/   # Kafka quarantine buffer, 3-gate validation worker, knowledge updater
│   └── main.py              # Application entrypoint & WebSocket handler
├── frontend/                # Production React + Vite Single Page Application
│   ├── src/                     # Phonetic library (G2P, phoneme mapping) + legacy CLI pipelinecomponents/      # Orb, CommandPalette, FeaturesPanel, Sidebar, Navbar, Settings
│   ├── src/pages/           # Chat, Lab (Interactive Transliteration), Evaluation (Benchmark metrics)
│   ├── src/services/api.js  # Unified API client bridging backend endpoints & WebSockets
│   └── tailwind.config.js   # "Warm paper, living voice" design tokens
├── eval/                    # Automated Benchmarking Harness & Evaluation Dataset
│   ├── run_eval.py          # Team gold set (eval/dataset.json): exact match, CER (--engine nexus|legacy)
│   ├── build_transliteration_sets.py # Mines dev/test sets + STAIR lexicons from the PRISM corpus
│   ├── fusion_eval.py       # Tunes fusion weights on dev, reports ablations on test
│   ├── export_prism_ranking.py # Candidate-ranking files for the PRISM-only evaluation
│   ├── benchmark.py         # CER, WER, Top-1/Top-3 accuracy & p50/p95 latency profiler
│   ├── data/                # Kannada transliteration evaluation pairs (dev/test/train JSONL)
│   └── results/             # Generated JSON evaluation reports
├── tests/                   # 63 unit, integration, and live smoke test suites
│   ├── smoke_test_live.py   # Live end-to-end service verification script
│   └── test_*.py            # Modular test cases covering all pipeline components
├── data/                    # Corpus datasets, IndicCorp subsets & lexicons
│   └── stair/               # attested_lexicon.json, kannada_word_frequencies.tsv.gz (STAIR)
├── docs/                    # Design specifications & system architecture guides
├── Dockerfile               # Containerization definition for backend
├── docker-compose.yml       # Full stack local orchestration (Postgres, Redis, Kafka, API)
├── main.py                  # CLI execution trace runner
├── run_tests.py             # One-click test runner
├── requirements.txt         # Merged backend and evaluation dependencies
└── README.md                # Comprehensive documentation
```

---

## 📱 User Interface (Frontend)

NEXUS features a tactile, responsive UI designed around the **"Warm paper, living voice"** design system:
* **Tactile Paper Canvas**: `#F5F1EA` paper background with procedural grain texture, strict 60/30/10 token discipline, and 1px borders at 8% ink.
* **The Living Voice (NEXUS Orb)**: Primary interactive control with 4 distinct states (Idle breathing, Typing ripple, Thinking with orbiting stage particles, and Resolved emerald pulse).
* **Interactive Lab & Playground**: Dedicated live testing playground with real-time stage inspectability and token resolution.
* **Evaluation Dashboard**: Live benchmark visualization showing CER, WER, accuracy metrics, and latency percentiles.
* **Batch Transliteration**: Multi-line and tabular transliteration processing with instant export.
* **Protected-Span Integrity**: Visual `#EFEBE2` badge with lock glyph and verified SHA-256 byte-exact match for URLs, emails, and code snippets.
* **Full Specification**: See [docs/frontend_design.md](docs/frontend_design.md) and [docs/NEXUS_Frontend_Design_Specification.md](docs/NEXUS_Frontend_Design_Specification.md).


---

## 🛠️ Technology Stack

| Domain | Tool / Library | Purpose |
| :--- | :--- | :--- |
| **Backend Framework** | FastAPI, Uvicorn, WebSockets | Async REST endpoints and keystroke streaming |
| **Frontend Framework** | React 19, Vite, Tailwind CSS, Lucide | Modern, performant UI with custom design system |
| **Language** | Python 3.10+ | Core language for development and evaluation |
| **Text & Unicode** | `unicodedata`, `regex` | Unicode normalization (NFC) & Akshara syllabic token handling |
| **Data & Storage** | SQLAlchemy, PostgreSQL (Supabase), SQLite | Unified fallback persistence for auth, history, and phrases |
| **Caching & Streaming**| In-memory LRU, Redis, Kafka | Real-time keystroke caching and quarantine learning queue |
| **Contextual Model** | PyTorch (CPU), SentencePiece, PRISM | Kannada masked LM for candidate scoring (Engine 2) |
| **Evaluation Metrics** | `editdistance`, `jiwer`, Custom Levenshtein | Character Error Rate (CER), Word Error Rate (WER), Latency |
| **Testing** | `unittest`, `pytest`, `httpx` | Automated unit, integration, and live smoke test suites |
| **Containerization** | Docker, Docker Compose | Reproducible production and local deployment |

---

## 🚀 Getting Started

### 1. Clone the Repository
```bash
git clone https://github.com/Bhuvan-esh/Nexus.git
cd Nexus
```

### 2. Set Up a Virtual Environment & Install Dependencies
```bash
# Set up Python virtual environment
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\Activate.ps1

# Linux / macOS
source venv/bin/activate

# Install dependencies (CPU build of PyTorch first, for PRISM)
pip install --upgrade pip
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

# Optional: pre-download NLTK data used by g2p-en for offline use
python -m nltk.downloader averaged_perceptron_tagger_eng cmudict
```

### 2b. Connect PRISM (Engine 2)

PRISM lives in its own project next to NEXUS (`../PRISM`). NEXUS imports it from `$PRISM_HOME/src` and loads:

| Variable | Default |
| :--- | :--- |
| `PRISM_HOME` | `../PRISM` |
| `PRISM_CHECKPOINT` | `$PRISM_HOME/artifacts/prism-s-v1/best.pt` |
| `PRISM_TOKENIZER` | `$PRISM_HOME/artifacts/tokenizer_v2/prism_kn16k.model` |
| `PRISM_ENABLED` | `1` (set `0` to run without PRISM) |
| `PRISM_THREADS` | `4` |

Check the engines with `curl http://127.0.0.1:8000/api/engines`. See [docs/PRISM_INTEGRATION.md](docs/PRISM_INTEGRATION.md) for the scoring method, fallback behaviour and how to retrain or re-tune.

### 3. Start the FastAPI Backend Server
```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
API docs available at: `http://127.0.0.1:8000/docs`

### 4. Start the React Frontend
```bash
cd frontend
npm install
npm run dev
```
Open your browser at: `http://localhost:5173`

### 5. Run the Test Suites
```bash
# Unit, integration and end-to-end tests (pytest disables the real PRISM by
# default and uses a deterministic fake; tests/test_prism_integration.py uses
# the real checkpoint and is skipped when it is missing)
python -m pytest tests --ignore=tests/smoke_test_live.py

# unittest runner
python run_tests.py

# Run live smoke tests against running server
python tests/smoke_test_live.py
```

### 6. Run the Evaluations
```bash
# Team gold set (94 items) through the full product pipeline
python eval/run_eval.py --engine nexus

# Rebuild dev/test sets and STAIR lexicons from the PRISM corpus (needs ../PRISM/data/processed_v2)
python eval/build_transliteration_sets.py

# Tune fusion weights on dev, then report all ablations on test
python eval/fusion_eval.py tune
python eval/fusion_eval.py report      # writes eval/results/fusion_report.json

# Latency profiler of the legacy benchmark
python eval/benchmark.py
```

---

## 📊 Evaluation & Benchmarking Strategy

### Core Metrics
1. **Character Error Rate (CER)**: Normalized Levenshtein distance at character level:
   $$\text{CER} = \frac{S + D + I}{N}$$
2. **Word Error Rate (WER)**: Token-level substitution, deletion, and insertion rate.
3. **Exact Match Accuracy (EMA)**: Proportion of predictions identical to the preferred reference.
4. **Qualitative Phonetic Accuracy**: Human inspection of pronunciation fidelity on ambiguous samples.
5. **Latency (Median & p95)**: Inference responsiveness per token and per sentence.

### Evaluation Test Set Categories
* Common vocabulary with regular phonetic spelling.
* Words with silent letters and irregular English orthography (`"knife"`, `"doubt"`).
* Vowel digraphs and polyphonic consonants (`"ch"`, `"th"`, `"ph"`).
* Multi-syllable and compound words.
* Full sentences with punctuation and contractions.
* Personal, geographical, and organizational proper nouns.
* Technical and academic vocabulary.
* Out-of-vocabulary (OOV) and low-confidence test cases.

---

## 🔍 Error Taxonomy & Diagnostics

| Error Category | Root Cause | Diagnostic & Mitigation Strategy |
| :--- | :--- | :--- |
| **G2P Mismatch** | English spelling incorrectly mapped to phonemes | Review phonetic transcription in pronunciation module |
| **P2G Mismatch** | Correct phonemes rendered with wrong Kannada glyphs | Audit Kannada orthographic synthesis mapping table |
| **Syllabification Defect** | Misplaced consonant clusters or missing virama | Inspect conjunct formation and halant (`್`) placement |
| **Lexicon Divergence** | System overrides preferred conventional spelling | Adjust lexical weight $\beta$ relative to phonetic weight $\alpha$ |
| **Contextual Error** | Polyphonic word misclassified | Incorporate local bi-gram / n-gram context features |
| **Unicode Malformation** | Malformed combining character sequence | Enforce NFC normalization via `unicodedata.normalize('NFC', text)` |

---

## 📅 Development Roadmap & Milestones

| Phase | Milestone | Duration | Target Deliverables |
| :---: | :--- | :---: | :--- |
| **Phase 1** | Scope & Setup | Week 1 | Repository setup, documentation, development environment |
| **Phase 2** | Data Audit & Acquisition | Week 2 | Transliteration corpus acquisition, licence review, data inventory |
| **Phase 3** | Data Preparation | Week 3 | Data cleaning, Unicode validation, train/val/test splits |
| **Phase 4** | Baseline Development | Week 4 | Simple rule-based G2P mapping, initial CER/WER benchmark |
| **Phase 5** | Core Modules | Weeks 5–6 | Pronunciation analyzer, candidate generator, ranking engine |
| **Phase 6** | Integration & Testing | Week 7 | Pipeline assembly, unit tests, edge-case and regression tests |
| **Phase 7** | Evaluation & Demo | Week 8 | Final evaluation report, held-out benchmarking, Streamlit prototype |

---

## 🔮 Future Enhancements (Phase 2)

Following successful validation of the core English-to-Kannada engine, NEXUS may be expanded to support:
* **Multilingual Input Handling**: Robust handling of code-mixed text and non-English Latin words.
* **Noisy Text Resolution**: Graceful handling of phonetic typos, SMS lingo, and informal spellings.
* **Cross-Script Normalization**: Support for reverse transliteration and Romanized Kannada (Kanglish).
* **Named Entity Recognition (NER)**: Automated entity detection for context-aware name vs. word disambiguation.
* **Low-Latency REST API**: Containerized microservice deployment for external integrations.

---

## 👥 Project Team & Academic Governance

* **Project**: NEXUS
* **Author / Developer**: J Bhuvanesh, S.Md.Naqeeb, Nitin S
* **Under the Guidance of**: Dr.Girish L  
* **Department**: AI & ML, AI & DS  
* **Date**: October 2026  
# Nexus-PRISM
# Nexus-PRISM
