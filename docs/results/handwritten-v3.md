# Hand-written Indian eval v3 (held-out, D9)

Set: `data/eval/handwritten_v3.txt`, 49 texts, 92 gold spans. Written by a separate AI agent
from a fresh prompt; it never saw the code, v1, v2 or their errors. The prompt stated the
address rule of ADR-0024. **Labels checked by the project owner.** Scored once with the code
as of PR #25 (ADR-0024); **no change was made after seeing these results.** The only edit was
removing copy artefacts (`\` at line ends, `\@`), which changes no text or label.
Strict exact span match; AADHAAR/PAN compared as GOV_ID (ADR-0012).

Run (model: `bohr2222/privacy-guardian-ner` @ `87b84e3`, cached in `data/eval/ner_cache_v3.jsonl`):

    python ml/scripts/eval_handwritten.py --gold data/eval/handwritten_v3.txt \
        --ner-cache data/eval/ner_cache_v3.jsonl --show-errors

| System | Precision | Recall | F1 |
| --- | --- | --- | --- |
| Rules only | 0.955 | 0.228 | 0.368 |
| NER only | 0.512 | 0.707 | 0.594 |
| Rules + NER (greedy baseline) | 0.558 | 0.783 | 0.652 |
| **Fusion (the app)** | **0.830** | **0.902** | **0.865** |

**0.865 is the honest held-out number** for the current code (it replaces v2's 0.795, which
was measured before the ADR-0024 fix).

## PRD success criterion 2

| Check | Target | Result |
| --- | --- | --- |
| Span F1 on a held-out set | ≥ 0.90 | **0.865: not met** |
| Precision on checksum types (Aadhaar, card; PAN too) | 1.0 | **1.0: met** (6 of 6 correct) |

## Is the data hidden?

Counting characters instead of exact spans (a secondary view):

| Gold items | Fully hidden | Partly hidden | Left visible |
| --- | --- | --- | --- |
| 92 | 84 | 4 | **4** |

- Left visible: four first names in casual Hinglish chat (`rohit`, `Asha`, `Kiran`, `Sikha`).
- Partly hidden: `House` before "16, Lake Road…", `No.` before "5, Krishna Villa…" (the
  model starts the address after the house word), `near` between two address parts, and the
  `, ` inside "Indiranagar, Bengaluru".

## Error groups (26 errors: 9 missed, 17 extra)

1. **Names in Hinglish chat (7).** First names next to Hindi words (`rohit`, `kal Asha se`,
   `Kiran ka`, `Sikha pls`) are missed; `Bro` and `Arey` are taken as part of a name. The model
   learnt from English text only. These are the only real leaks.
2. **Harmless numbers kept (8).** `INR` as a place, amounts (`750`, `560`, `INR 2,050`), 12-digit
   reference numbers, the PNR as a phone, and a 12-digit number that fails the Aadhaar check
   (the model calls it a generic GOV_ID; rules refuse it). Over-hiding, not a leak.
3. **Address start (8).** "House 16" and "No. 5": the model begins at the number, so the house
   word stays outside. "near City Mall" splits one address into two.
4. **Area + city (3).** `Indiranagar, Bengaluru` is one LOCATION in the gold set; the app gives
   two. Every letter is hidden.

## Limits

- 49 texts, 92 items: one item moves F1 by about 0.006.
- Written by an AI, so more regular than real documents. Some values repeat from v2 (one
  Aadhaar, one card, one PAN); rules are deterministic, so this does not help or hurt.
- The no-PII lines (6) carry most of the over-hiding errors; real documents may have fewer or
  more such numbers.

## With later code, 2026-12-30

The live-check fixes (PR #34: money after INR/Rs/₹ is not an ID, helplines are not IDs, the leak
check never cuts a token; and the cut-off `1800` fix) raise v3 to **0.878** (P 0.856, R 0.902).
Those fixes came from the live site, but money amounts were also one of v3's error groups, so
this is **not** a clean held-out number. The headline stays 0.865.

## Rule from here (D9)

Quote **0.865** (with "held-out, 49 texts"). Fixing any group above means v3 is seen too, and
a new set is needed before quoting a new number.
