# Live app check, 2026-12-30

The deployed app (0.5.0, trained model), used as a demo visitor with invented data: 9 documents
(text, DOCX, PDF, CSV), refused inputs, two visitors at once, and the screens at desktop and
phone size. Admin screens were not checked.

## Works
Scans took 0.5 to 1.4 s. Tokens stay the same across files, visitors cannot open each other's
scans (404), admin routes refuse visitors (403), wrong file types and long text are refused,
HTTP redirects to HTTPS, delete and log out work.

## Fixed here, each with a test
| Found | Fix |
| --- | --- |
| Demo started from `/` opened the empty scan list | It opens the new scan page |
| `INR 2,499` became `INR 2,GOV_ID_…` | Money after INR, Rs or ₹ lowers the model score |
| `1800 123 4567` hidden as a government ID | Helpline numbers are not IDs |
| Leak check cut two tokens: `ADDRESS_GOV_ID_…_…` | Spans are trimmed to the text outside tokens |
| Helpline cut by the model: `Helpline 1800 PHONE_…` (found while recording the README demo) | A cut-off `1800 `/`1860 ` is joined back, so the number is a phone and stays visible |

Fusion F1 with the saved model outputs: v1 0.975 before and after, v2 0.922 before, 0.928 after.
v2 already guided earlier fixes, so 0.928 is **not** a held-out score; that stays 0.795.

## Still open (model limits)
- Missed: the name "Asha" in a Hinglish sentence, a name in Devanagari, the street part of
  "House 22, MG Road, Indiranagar", and companies such as "Infosys" (ORG has no training data).
- Wrongly flagged: employee ids (E102) as addresses, the label "Tenant" as a name, and the year in
  "14 March 1998" as an address.
- The risk level only counts what was found, so it can say Low when a name was missed.
