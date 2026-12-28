# Privacy Guardian Agent v2 — Software Requirements Specification

> **Superseded, kept for history.** `docs/PRD.md`, `docs/DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md` and `docs/API.md` are the source of truth. See ADR-0021 and ADR-0022.
> Requirement IDs (FR-xx, NFR-xx) from this document are used in commits, tests and ADRs.

2026-11-02 · Shubham Ramola

## 1. Introduction

Privacy Guardian Agent v2 is a web app that finds personal data (PII) in text and files, decides what to do with each item, and returns a safe copy plus a tamper-proof audit report. It is a full rebuild of v1, done from scratch.

### 1.1 Why v2 (feedback to fix)

v1 was called "just agents running one after another, one episode at a time". v2 fixes this in four ways:

- **Real graph, not a chain.** A LangGraph state graph with branches, loops, parallel steps and a human review pause.
- **Memory across sessions.** The system learns from user feedback and keeps that learning between runs.
- **More engineering depth.** Span merging, checksum validators, Bayesian learning, risk scoring, streaming, async jobs.
- **Crypto layer.** HMAC for stable pseudonyms and a tamper-proof audit log.

### 1.2 Scope

In scope: text, TXT, PDF (text-based), DOCX and CSV input; English and Indian PII types; web app, REST API, Docker deploy.

Out of scope (v2): scanned images (OCR), audio, languages other than English, real-time chat plug-ins.

### 1.3 Terms

| Term | Meaning |
| --- | --- |
| PII | Data that can identify a person (name, phone, Aadhaar, email) |
| Span | One found PII item: text, start, end, type, score |
| Action | What we do to a span: keep, mask, redact, pseudonymize, generalize |
| Pseudonym | A stable fake token, e.g. `PERSON_7f3a9c` |
| HMAC | Keyed hash. Same input + same key = same output; no key = cannot forge |
| Vault | Encrypted store mapping pseudonym back to the real value |
| HITL | Human-in-the-loop: the graph pauses for a person to check |
| ADR | Architecture Decision Record, one entry in the decision log |

## 2. Overall description

A user uploads a file, watches the agents work live, reviews unsure items, and downloads a cleaned file with a signed report.

### 2.1 Users

| User | What they do |
| --- | --- |
| End user | Scans text/files, reviews flagged items, downloads safe output |
| Admin / compliance officer | Sets privacy policy, views and verifies audit log, approves re-identification |
| Developer | Calls the REST API with an API key |

### 2.2 Main use cases

1. **Scan and clean** a resume, medical note, or CSV before sharing.
2. **Review** low-confidence items and correct the system (it learns from this).
3. **Consistent pseudonyms** across many files, so "Rahul Sharma" is `PERSON_7f3a9c` in all of them.
4. **Re-identify** a pseudonym back to the real value, only for admins, and always logged.
5. **Prove integrity** of the audit log: one click shows if any record was changed.

### 2.3 Constraints

- Runs on CPU only (no GPU at deploy time).
- Raw PII must never leave the server. Any LLM call gets masked text only, or runs locally.
- Free or student-tier hosting.
- Built by a team of two; all choices go into the decision log.

### 2.4 Assumptions

- Input text is mostly English.
- A labelled dataset is available for NER training/eval (e.g. public PII datasets + our own synthetic Indian PII data).
- Secret keys are supplied by environment variables, not in code.

## 3. System architecture

The core is a LangGraph state graph, not a chain: detectors run in parallel, unsure items pause for a human, leaks loop back, and feedback becomes memory.

The agent graph (11 nodes, 2 decisions, 1 loop) is drawn in `docs/ARCHITECTURE.md`.

The main path runs top to bottom. The left line is the leak loop; the right side is how human feedback updates the stored beliefs.

### 3.1 How this fixes "just sequential agents"

- **Parallel:** three detectors run at the same time, then merge (fan-out / fan-in).
- **Branching:** conditional edges decide "review or not" and "leak or not".
- **Loop:** the verifier sends the scan back, up to 3 rounds.
- **Pause and resume:** LangGraph interrupt + checkpointer; a scan can wait days for review.
- **Memory:** beliefs live in Postgres and change the next run's choices.

### 3.2 Layers

| Layer | Job |
| --- | --- |
| Presentation | React web app |
| API | FastAPI: auth, upload, SSE progress |
| Orchestration | LangGraph graph, state, checkpoints |
| Intelligence | Detectors, span fusion, beliefs, utility policy |
| Security | HMAC tokens, AES-GCM vault, audit hash chain, signed reports |
| Data | PostgreSQL |

### 3.3 The math in two lines

Sensitivity of a PII type is the mean of its Beta belief, s = α / (α + β). Each action a gets a utility score; the highest wins unless policy overrides it:

```latex
U(a) = w_p \cdot s \cdot \mathrm{PrivacyGain}(a) \; - \; w_u \cdot \mathrm{UsefulnessLoss}(a)
```

### 3.4 The HMAC angle

HMAC is used in three places, each with its own key (K1, K2, K3), so one leaked key does not break everything.

```latex
\mathrm{token} = \mathrm{TYPE} \,\|\, \mathrm{hex}_6\big(\mathrm{HMAC}_{K_1}(\mathrm{normalize}(v))\big)
```

```latex
\mathrm{mac}_i = \mathrm{HMAC}_{K_2}\big(\mathrm{hash}(\mathrm{record}_i) \,\|\, \mathrm{mac}_{i-1}\big)
```

- **Pseudonyms (K1):** same person gets the same token in every file, so data stays joinable. Why not plain SHA-256? A phone number has only 10^10 options, so a plain hash can be brute-forced; without the key, HMAC cannot.
- **Audit chain (K2):** change record i and its mac, and every mac after it, stops matching.
- **Signed reports (K3):** the JSON report carries an HMAC so edits are caught.
- HMAC is one-way, so getting the real value back uses the separate AES-GCM vault, admin only.

## 4. Functional requirements

Each requirement has an ID so commits, tests and decisions can point to it. Priority: Must / Should / Could.

### 4.1 Input and parsing

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-01 | Accept pasted text and TXT, PDF, DOCX, CSV files up to 10 MB | Must |
| FR-02 | Extract text and keep a char-offset map back to the original layout | Must |
| FR-03 | Split long text into overlapping chunks (e.g. 512 tokens, 64 overlap) and map spans back to global offsets | Must |
| FR-04 | For CSV, detect PII per column and sample rows to classify whole columns | Should |
|  |  |  |

### 4.2 Detection (parallel detectors)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-05 | Rule detector: regex for email, phone, PAN, Aadhaar, IFSC, card, IP, dates | Must |
| FR-06 | Checksum validators: Luhn (cards), Verhoeff (Aadhaar), PAN/IFSC format, to cut false positives | Must |
| FR-07 | NER detector: our own fine-tuned DistilBERT for PERSON, ORG, LOCATION, etc. | Must |
| FR-08 | Context detector: keyword windows ("DOB", "account no") raise or lower scores | Should |
| FR-09 | Optional LLM detector for hard cases; sees masked context only or runs locally | Could |
| FR-10 | Run detectors in parallel and merge results (fan-out / fan-in) | Must |

### 4.3 Fusion and reasoning

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-11 | Merge overlapping spans with an interval algorithm; resolve type conflicts by weighted vote | Must |
| FR-12 | Calibrate one final confidence per span from all detector scores | Must |
| FR-13 | Link mentions of the same entity across the document ("Rahul Sharma", "Rahul", "Mr. Sharma") | Should |
| FR-14 | Compute a re-identification risk score for the document from quasi-identifiers (age + pincode + gender etc.) | Should |

### 4.4 Belief and learning (memory)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-15 | Keep a sensitivity belief per PII type per user/org as a Beta(α, β) distribution | Must |
| FR-16 | Update beliefs from review feedback (accept → α+1, reject → β+1) and save them to the database | Must |
| FR-17 | Use updated beliefs in the next scan, so the system improves over time | Must |

### 4.5 Policy and actions

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-18 | Pick an action per span with a utility score: privacy gain minus loss of usefulness, weighted by policy | Must |
| FR-19 | Actions: keep, mask (`98******21`), redact (`[REDACTED]`), pseudonymize (HMAC token), generalize (age 27 → 25–30) | Must |
| FR-20 | Admin can set policy per PII type (e.g. Aadhaar always redact) that overrides the utility choice | Must |

### 4.6 Verification loop and human review

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-21 | Verifier agent re-scans the cleaned output; if PII leaks, loop back to detection (max 3 rounds) | Must |
| FR-22 | Spans below a confidence threshold pause the graph for human review (LangGraph interrupt) | Must |
| FR-23 | Graph state is checkpointed, so a paused or crashed scan resumes from the last step | Must |

### 4.7 HMAC and security features

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-24 | Pseudonym = type + first 6 hex of HMAC-SHA256(key, normalized value); same value gives same token | Must |
| FR-25 | Vault stores token → original value encrypted with AES-GCM; HMAC alone cannot be reversed | Must |
| FR-26 | Audit log is a hash chain: each record holds HMAC(key, record + previous HMAC) | Must |
| FR-27 | "Verify log" walks the chain and reports the first changed record, if any | Must |
| FR-28 | Output report is signed with HMAC so anyone with the key can check it was not edited | Should |
| FR-29 | Key rotation: key ID stored with each token/record; old keys kept for verification | Could |

### 4.8 Output and access

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-30 | Download cleaned file in the same format, plus a JSON report of all spans and actions | Must |
| FR-31 | Stream agent progress live to the UI (Server-Sent Events) | Should |
| FR-32 | Login with roles (user, admin); API keys for developers | Must |
| FR-33 | Re-identification only for admin, needs a reason, and is written to the audit log | Must |

## 5. Non-functional requirements

These are targets to measure and report, so the project can show numbers in interviews.

| ID | Area | Target |
| --- | --- | --- |
| NFR-01 | Accuracy | Recall ≥ 0.95 on structured PII (Aadhaar, PAN, phone, email); F1 ≥ 0.85 on names/locations on our test set |
| NFR-02 | Speed | 1-page document (~500 words) cleaned in < 5 s on CPU, without LLM |
| NFR-03 | Scale | Long files handled as background jobs; UI stays responsive |
| NFR-04 | Privacy | Raw PII never written to logs; only spans' type, offset and HMAC token are logged |
| NFR-05 | Security | Keys from env vars; HTTPS; passwords hashed with bcrypt; JWT auth; rate limit on API |
| NFR-06 | Integrity | Any edit to an audit record or signed report is detected by verify |
| NFR-07 | Reliability | A scan resumes from its last checkpoint after a crash |
| NFR-08 | Quality | ≥ 70% test coverage; lint (ruff) and type check (mypy) pass in CI |
| NFR-09 | Observability | Each graph node logs time taken; optional LangSmith tracing |
| NFR-10 | Portability | Whole system starts with `docker compose up` |

## 6. Web app

A React front end talks to a FastAPI back end over REST, with live progress over Server-Sent Events.

### 6.1 Screens

| Screen | What the user sees |
| --- | --- |
| Login | Email + password; role decides menu |
| Dashboard | Recent scans, status, risk score, PII counts by type |
| New scan | Paste box or file upload; choose policy profile |
| Live run | Graph nodes light up as they run; loop count; time per node |
| Review | Text with coloured highlights per PII type; for each span: accept, reject, change type, change action |
| Result | Side-by-side original vs cleaned; download file + JSON report; signature status |
| Audit log | Table of events; "Verify chain" button shows OK or first broken record |
| Policy (admin) | Per PII type: default action, confidence threshold |
| Vault (admin) | Enter token + reason → real value; action is logged |
| Insights | How beliefs changed over time (sensitivity per type) |

### 6.2 REST API (v1)

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/auth/login` | Get JWT |
| POST | `/api/v1/scans` | Start a scan (text or file); returns scan ID |
| GET | `/api/v1/scans/{id}` | Status and summary |
| GET | `/api/v1/scans/{id}/events` | SSE stream of node progress |
| POST | `/api/v1/scans/{id}/review` | Send review decisions; resumes the paused graph |
| GET | `/api/v1/scans/{id}/result` | Cleaned output + signed report |
| POST | `/api/v1/reports/verify` | Check a report's HMAC signature |
| GET / PUT | `/api/v1/policies` | Read / change policy (admin) |
| POST | `/api/v1/vault/reidentify` | Token → real value (admin, logged) |
| GET | `/api/v1/audit` | List audit events |
| POST | `/api/v1/audit/verify` | Verify the hash chain |
| GET | `/api/v1/health` | Health check for deploy |

## 7. Data model

PostgreSQL holds nine tables; raw document text is stored only encrypted and is deleted after a set time.

| Table | Key fields |
| --- | --- |
| users | id, email, password_hash, role, org_id |
| policies | id, org_id, pii_type, default_action, threshold |
| documents | id, owner_id, filename, format, encrypted_blob, expires_at |
| scans | id, document_id, status, risk_score, loop_count, started_at, finished_at |
| spans | id, scan_id, start, end, pii_type, confidence, sources[], entity_group, action, token |
| feedback | id, span_id, user_id, verdict (accept/reject/retype), new_type |
| beliefs | org_id, pii_type, alpha, beta, updated_at |
| vault | token, key_id, ciphertext, nonce, created_at |
| audit_log | seq, ts, actor, event, payload_hash, prev_mac, mac, key_id |

LangGraph checkpoints live in their own tables, managed by the Postgres checkpointer.

The core graph state (Python `TypedDict`) carries: `doc_id`, `chunks`, `candidate_spans` (per detector), `merged_spans`, `beliefs`, `decisions`, `output_text`, `leaks_found`, `loop_count`, `needs_review`, `events`.

## 8. Tech stack, repo and decision log

Python + LangGraph on the back end, React on the front end, Docker for deploy, GitHub for code and decisions.

### 8.1 Stack

| Layer | Choice |
| --- | --- |
| Agent graph | LangGraph (state graph, interrupts, Postgres checkpointer) + LangChain for tools/LLM wrappers |
| NER | Hugging Face Transformers, DistilBERT fine-tuned by us |
| LLM (optional) | Local model via Ollama, or API with masked text only |
| Back end | FastAPI, Pydantic, SQLAlchemy, Alembic |
| Database | PostgreSQL (SQLite for quick local tests) |
| Crypto | Python `hmac` + `hashlib` (HMAC-SHA256), `cryptography` (AES-GCM) |
| Front end | React + Vite + Tailwind |
| Testing | pytest, Hypothesis (property tests for span merging), Playwright (later) |
| CI/CD | GitHub Actions: lint, type check, tests, Docker build |
| Deploy | Docker Compose; back end on Hugging Face Spaces or Render, front end on Vercel (open decision) |

### 8.2 Repo layout

```
privacy-guardian/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routes
│   │   ├── graph/        # LangGraph nodes, edges, state
│   │   ├── detectors/    # regex, validators, ner, context, llm
│   │   ├── fusion/       # span merge, calibration, entity linking
│   │   ├── policy/       # beliefs, utility, actions
│   │   ├── crypto/       # hmac tokens, vault, audit chain
│   │   ├── parsers/      # pdf, docx, csv, txt
│   │   └── db/           # models, migrations
│   └── tests/
├── frontend/
├── ml/                   # NER training notebooks + eval scripts
├── data/                 # synthetic data generator (no real PII)
├── docs/
│   ├── SRS.md
│   └── decisions/        # ADR-0001-*.md …
├── docker-compose.yml
└── .github/workflows/
```

### 8.3 Git rules

- `main` is always deployable; work on `feature/<name>` branches, merge by pull request.
- Commit style: Conventional Commits, e.g. `feat(graph): add verifier loop (FR-21)`.
- Tag each milestone (`v0.1.0` …). `.env` and model weights never committed.

### 8.4 Decision log

Every real choice gets an ADR file in `docs/decisions/`: context, options, decision, reasons, consequences. They are written and updated as the project goes. Starting list:

| ADR | Decision | Status |
| --- | --- | --- |
| 0001 | Use LangGraph state graph instead of a fixed sequential chain | Proposed |
| 0002 | HMAC-SHA256 for pseudonyms; AES-GCM vault for reversal | Proposed |
| 0003 | Hash-chained HMAC audit log | Proposed |
| 0004 | Beta distribution for sensitivity beliefs | Proposed |
| 0005 | LLM optional, local by default; never sees raw PII | Proposed |
| 0006 | FastAPI + React + PostgreSQL | Proposed |
| 0007 | Synthetic Indian PII data for training and tests | Proposed |
| 0008 | Hosting target | Open |

## 9. Milestones and acceptance

Progress checklist. Ticked items are merged into `main`. Each milestone ends with a git tag.

1. **M0 Setup** (tag `v0.1.0`)
   1. Repo layout, `.gitignore`, `.env.example`
   2. Health endpoint and first test
   3. Docker Compose: backend + Postgres
   4. GitHub Actions CI: ruff, mypy, pytest, docker build
   5. Decision log, ADR-0001 to 0008
2. **M1 Detection core** (tag `v0.2.0`)
   1. Rule detector + Verhoeff, Luhn, PAN, IFSC validators (FR-05, FR-06)
   2. ai4privacy loader and label mapping (ADR-0009, 0010)
   3. NER trained on Colab: span F1 0.978 on synthetic data (ADR-0011)
   4. `NerDetector` in backend, runs offline on CPU (FR-07)
   5. Hand-written Indian test set: rules + NER F1 0.763 (ADR-0012)
3. **M2 Fusion + beliefs** (tag `v0.3.0`; goal beat F1 0.763, reached **0.976**)
   1. Source-aware fusion: a checksum beats a model guess (FR-11, FR-12). F1 0.777 → **0.976** (ADR-0013)
   2. Context keywords for numbers: OTP, order, room (FR-08)
   3. Merge split addresses; stopword filter
   4. Entity linking: "Rahul Sharma" = "Rahul" (FR-13), union-find, ambiguous names not linked (ADR-0014)
   5. Re-identification risk score (FR-14): estimated crowd size k (ADR-0015)
   6. Beta beliefs + feedback update (FR-15 to FR-17): sensitivity + precision per type (ADR-0016)
   7. Utility policy + actions (FR-18 to FR-20) with document risk loop (ADR-0017)
4. **M3 LangGraph** (tag `v0.4.0`; 2 items moved to later milestones)
   1. Parsers TXT, PDF, DOCX, CSV + chunking with offset map (FR-01 to FR-04) (ADR-0019)
   2. Graph state and nodes (ADR-0018)
   3. Parallel detectors, fan-out / fan-in (FR-10)
   4. Verifier leak loop, max 3 rounds (FR-21)
   5. Human review pause; a human verdict beats the verifier (FR-22)
   6. Real-model demo CLI on the laptop; first run found 5 bugs, all fixed with tests
   7. Resume after restart (FR-23) with in-memory saver. Postgres saver moved to M5
   8. Optional LLM detector (FR-09). Moved to after M7, only if time allows
5. **M4 Crypto** (tag `v0.5.0`; ADR-0020)
   1. HMAC pseudonyms + collision check (FR-24): same value, same token across files
   2. AES-GCM vault, admin re-identify with reason, always logged (FR-25, FR-33)
   3. Hash-chained audit log + verify (FR-26, FR-27): hand edit caught as "TAMPERED at record #0"
   4. External anchor for the chain (ADR-0003); catches a key thief's rebuilt chain and truncation
   5. Key IDs for rotation (FR-29)
6. **M5 API**
   1. SQLite schema + Alembic migrations, stores, repos (ADR-0023)
   2. Login: session cookies + roles (D14; API keys cut)
   3. Scan endpoints + progress by polling (D6), scan worker
   4. Review, result, policy, vault, audit endpoints
   5. Download cleaned file + JSON report (FR-30)
7. **M6 Web app**
   1. Login and dashboard
   2. New scan + live run screen
   3. Review screen
   4. Result + download
   5. Audit log + verify; policy and vault (admin)
   6. Insights: beliefs over time
8. **M7 Deploy + polish**
   1. Pick hosting (ADR-0008)
   2. Deploy backend and frontend
   3. README with diagram and results
   4. Demo video

### Open questions

1. Which hosting (ADR-0008)?
2. Which labelled dataset for NER training? ai4privacy open-pii-masking-500k (ADR-0009)
3. Is the optional LLM node worth it for v2, or keep it for v3?
