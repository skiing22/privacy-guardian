# ADR-0026: A private, short-lived account for each demo visitor

- Status: Proposed (needs owner approval: adds two public endpoints)
- Date: 2026-12-29
- Requirements: P21.3, PRD 14 (one public demo), PRD 15.1; NFR-04, FR-16, FR-22, FR-34

## Context
Recruiters and reviewers should try the real app without asking for an account. Visitors may
paste real text even when told not to, and they do not know each other. PRD 14 rules out email
and password reset, so there is no normal sign-up. P21.3 planned one seeded `demo` user.

## Options
1. **One shared `demo` login** - simplest. But every visitor would see every other visitor's
   documents, which is the exact thing this app exists to prevent.
2. **Sample documents only** - nothing private can be entered, but nobody can test the app on
   their own text.
3. **A new private account per visitor, deleted after 2 hours** - the owner scoping, encryption
   and retention that already exist do the work. Costs two public endpoints and limits.

## Decision
Proposed: option 3, off unless `DEMO_ENABLED=true`.
- `POST /auth/demo` creates `visitor-<random>@demo.invalid` with role `user` and a random
  password nobody sees. `.invalid` is reserved, so it is never a real address. No schema change.
- The account, session and scans share one fixed end. Activity never extends it.
- Review answers go to an in-memory belief store for that visitor, so a stranger can never
  change how the app treats other people's documents.
- Limits: 5 starts per hour per IP, 100 visitors at once, 5,000 characters or 1 MB per scan.
- Retention runs every 15 minutes while the demo is on.

## Consequences
- Files, scans and accounts are gone within 15 minutes of the 2 hour end. Encrypted vault rows
  stay up to a day longer (DATABASE 10.3), and daily backups keep them 7 days. The privacy page
  says so.
- The audit log keeps `user_created` records for visitors (an id and a role, nothing else).
- Visitor learning is lost on restart. Fine for a 2 hour account.
- People on one shared IP (a campus) can hit the 5 per hour limit.
