# Privacy Guardian Agent v2

[![CI](https://github.com/skiing22/privacy-guardian/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/skiing22/privacy-guardian/actions/workflows/ci.yml)
[![Live app](https://github.com/skiing22/privacy-guardian/actions/workflows/uptime.yml/badge.svg)](https://github.com/skiing22/privacy-guardian/actions/workflows/uptime.yml)

Finds personal data in Indian text and files (Aadhaar, PAN, phone numbers, names, addresses),
decides what to do with each item, and returns a safe copy with a tamper-evident audit log.

**[Try it live](https://privacy-guardian-shubham.indonesiacentral.cloudapp.azure.com/login)**:
choose **Open demo**. No sign-up; your scans are deleted after 2 hours. Use invented data only.

![Paste a hospital note, answer one question, get a cleaned copy](docs/media/demo.gif)

## Results

| | |
| --- | --- |
| Accuracy (span F1) | **0.865** on a held-out, hand-written Indian test set (49 texts, 92 items), scored once ([v3 results](docs/results/handwritten-v3.md)) |
| Checksum IDs (Aadhaar, PAN, card) | Precision **1.0**: a number that fails its checksum is never reported as one |
| Speed | 0.5 to 1.4 s per scan on the live server (CPU only) |
| Tests | 400+ automated: 311 backend (96% coverage), 86 frontend, 13 browser journeys with accessibility checks, all in CI |

## How it works

- **Detect:** regex rules with Verhoeff and Luhn checksums, plus a fine-tuned DistilBERT NER model,
  combined by source-aware span fusion (a passed checksum beats a model guess).
- **Decide:** a LangGraph agent picks keep, generalize (`34` to `30-34`), mask, token or redact per
  item; pauses for a human when unsure; re-checks its own output for leaks (up to 3 rounds);
  learns from review answers; resumes after a crash from encrypted checkpoints.
- **Protect:** HMAC-SHA256 tokens (same value, same token, in every file); originals in an
  AES-256-GCM vault that only an admin can open, with a reason; every action in an HMAC hash-chained
  audit log, so any edit is caught.
- **Stack:** Python, FastAPI, LangGraph, PyTorch, SQLite, React + TypeScript, Docker, Caddy (HTTPS),
  Azure VM, GitHub Actions.

![Original and cleaned text side by side, with the risk level and each item's reason](docs/media/compare.png)

| Admin: show a real value (reason required, logged first) | Admin: an edited audit record is caught |
| --- | --- |
| ![A real value shown with its token, logged as record 2](docs/media/reveal.png) | ![Verify log flags record 1 as changed after it was saved](docs/media/audit-tampered.png) |

## Limits

- Names in casual Hinglish chat (`kal asha se milna`) and in Devanagari are often missed: the model
  was trained on English text. These were the only real leaks in the test set.
- Some harmless numbers (reference numbers, PNRs) are hidden as IDs: safe, but over-cautious.
- Company names are not detected (no training data for organisations).
- One server and one worker (SQLite): built for a team, not for heavy traffic.

## Documents
| | |
| --- | --- |
| [Project page](https://privacy-guardian-site.vercel.app/) | Short overview with a small in-browser sample (source: [`docs/site`](docs/site)) |
| [Results](docs/results/) | Accuracy, QA and live checks, with data sets and limits |
| [PRD](docs/PRD.md) | What we build and why |
| [DESIGN](docs/DESIGN.md) | How it looks and reads |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | How it is built |
| [DATABASE](docs/DATABASE.md) | Data model |
| [API](docs/API.md) | API contract |
| [CONTRIBUTING](CONTRIBUTING.md) | Rules for every change |
| [Decisions](docs/decisions/) | Why each choice was made (ADRs) |

## Run with Docker
```bash
cp .env.example .env          # optional in dev
mkdir .secrets && echo hf_your_read_only_token > .secrets/hf_token   # never commit
# set MODEL_REPO, MODEL_REVISION, MODEL_SHA256 in .env (docs/API.md 8.2), then:
docker compose up --build
# no access to the model yet? try the app with a random model:
#   MODEL_SOURCE=fake docker compose up --build   (.secrets/hf_token may be empty)
# open http://localhost:8000      health: http://localhost:8000/health
```

**Model setup, once (P11.1):** create a private Hugging Face model repo, upload the
`ner-distilbert-v1` folder (safetensors weights), note the commit hash, and run
`python backend/scripts/model_fetch.py hash ml/models/ner-distilbert-v1` for `MODEL_SHA256`.
For CI on `main`, add secret `HF_TOKEN` and variables `MODEL_REPO`, `MODEL_REVISION`,
`MODEL_SHA256` in the repo settings.

## Develop without Docker
Two terminals. Windows: use `.venv\Scripts\activate` instead of `source .venv/bin/activate`.

**Backend** (http://127.0.0.1:8000)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # add ",ml" for the real NER model: ".[dev,ml]"
uvicorn app.main:app --reload
```

**Frontend** (http://localhost:5173, proxies `/api` and `/health` to the backend)
```bash
cd frontend
npm ci
npm run dev
```

## Checks (CI runs all of these; all must pass before merge)
```bash
# backend/
ruff check . && ruff format --check . && mypy app && python scripts/check_layers.py && pytest --cov=app
# frontend/
npm run format:check && npm run typecheck && npm run lint && npm test && npm run build
npm run gen:api                     # after any API change; commit src/api/schema.d.ts
```

## Server commands
```bash
cd backend                          # in Docker: docker compose exec app python -m app.manage ...
python -m app.manage create-user you@example.com --role admin   # asks for the password
python -m app.manage backup ../backups/today                    # see docs/runbooks/backup-restore.md
python -m app.manage audit-verify
```
Or set `ADMIN_EMAIL` and `ADMIN_PASSWORD` once: the first admin is created at first start.

## CLI demo (real model, no web app needed)
```bash
cd backend
python -m app.cli scan ../data/samples/patient_note.txt
python -m app.cli audit verify
```

## Repo rules
See [CONTRIBUTING.md](CONTRIBUTING.md). In short: branch per change, Conventional Commits with requirement ids
(`feat(graph): verifier loop (FR-21)`), green CI before merge, an ADR for every real decision.
