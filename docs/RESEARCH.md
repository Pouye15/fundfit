# Research digest and ranked plan (2026-12-14)

Public pages only, no login. Every fact has a URL and the date it was read (2026-12-14). Facts
seen only in a search-result summary, not on the page itself, are marked **[search summary]**.
Anything else not checked is marked **[unverified]**.

## R1. The contest

Pages: https://ai-agents-founders-hetic-26.devpost.com/ (overview),
https://ai-agents-founders-hetic-26.devpost.com/rules, `/resources`, `/updates`,
`/project-gallery`, `/forum_topics`. Automated download is refused (HTTP 403); the pages were
read in a normal browser.

What the jury asks for (overview page, "What to build" and "What to submit"):
- One clearly identified founder task; at least one human checkpoint before any decision or
  external action; reasoning or sources shown so the user can check.
- Runtime models free for any participant; paid credits, plans and subscriptions are not allowed.
  No secrets in the repository, video or workflow export. Judges may ask for a live demo.
- Submit: an English project page; a video of **3 minutes maximum** showing a complete run
  **including the human checkpoint**; a way for judges to test **at no cost** (link, test
  environment or export with setup steps); a **public code repository** with installation steps;
  an **architecture diagram**; an **AI Disclosure Statement** (every model, provider and tool,
  its role, its plan, and an estimate of tokens or calls per run); a **Time-Saved Report** (before
  and after, measured or reasonably estimated); a **Human Judgment** section; a **Responsible AI**
  section (data, privacy, limits, bias, failure cases).

Rules page:
- Submission until 18 Dec 2026, 17:00 Paris; judging 19 Dec to 8 Jan; winners the week of 11 Jan.
- **Teams of 2 to 4 members**; participants must be enrolled in higher education.
- Projects made during the period; pre-existing libraries and open-source components allowed
  **if declared**.
- No personal data of third parties without a legal basis; synthetic or public data recommended.
- **No infringement of third-party intellectual property.**
- Criteria and weights as known (25/20/20/15/10/10). Prizes 600 / 250 / 150 EUR (Critical
  Thinking by Design Award); one prize per team.
- Disqualification for undeclared paid AI or a false AI Disclosure Statement.

Resources page: suggests Hugging Face, Ollama, Google AI Studio, Groq, Mistral, OpenRouter;
LangGraph among frameworks; GitHub, Excalidraw (diagrams), YouTube or Vimeo.

Updates: one welcome post; it stresses "critical thinking at the heart of innovation".
Gallery: **not published yet** ("The hackathon managers haven't published this gallery yet").
Discussions: two team-finding posts. So no other project could be studied.

What this means for FundFit:
- Every submission item above is a checklist. Missing today: public repository, licence and
  declared components, architecture diagram (only ASCII), AI Disclosure Statement with tokens per
  run, Responsible AI section in the repository.
- The jury explicitly wants the checkpoint visible in the video and a no-cost test path: sample
  mode answers the second point if it is the obvious first action.
- "Critical thinking" is the theme of the third prize and of the welcome post: the features that
  show evidence, abstention and the human's role are the ones to sharpen.

## R2. Market and users

Evidence on where time goes (none of it is about African or French early-stage founders):
- A poll of grant writers by Instrumentl: about 40% spend 10 to 20 hours on one application
  **[search summary]**, https://instrumentl.com/blog/how-long-to-find-grants
- A Westpac survey of 500 Australian small businesses: 78% find the grant process hard to navigate
  **[search summary]**, https://uatcdn.smartcompany.com.au/?p=167094
- Skip survey of 534 micro and small business owners: 83.7% say grants are extremely important
  **[search summary]**,
  https://helloskip.com/blog/where-entrepreneurs-want-grants-to-go-next-and-how-they-plan-to-use-ai-skip-survey

No source found that times the eligibility read alone. FundFit's own measure (6.7 min by hand on a
2,000-character FAQ) stays the only number for that step.

Existing tools (descriptions are the vendors' own claims **[search summary]**; what they do *not*
do was not verified and is not claimed):

| Tool | What it says it does | Source |
| --- | --- | --- |
| Joltoo | grant discovery, eligibility checks and AI writing for founders; free and paid plans | https://www.g2.com/sellers/joltoo |
| Grantify | matching engine that checks a business against program eligibility rules, then an AI drafting assistant | https://grantify.io/us |
| GrantWatch | AI grant finder and AI grant-writing tool in a paid membership; says it cannot guarantee eligibility | https://www.grantwatch.com/grantnews/grantwatch-launches-ai-grant-writing-tool-inspired-by-the-queen-of-grants/ |
| GrantMatch AI+ | matching by mission, location and eligibility, plus proposal support | https://forum.simpler.grants.gov/t/introducing-grantmatch-ai-simplifying-grant-discovery-for-nonprofits-startups-innovators/107 |
| OpenGrants | eligibility chatbot and access to grant consultants | https://opengrants.io/grants-for-startup-business/ |

Positioning (FundFit side is checked in this repository; competitor side is not checked):

| Property | FundFit (verified here) | Listed tools |
| --- | --- | --- |
| Works on any call the founder brings (text, PDF, URL) | yes | mostly their own database **[unverified]** |
| Exact quote for every requirement, checked against the text | yes, 170/170 | not stated |
| Says `unknown` instead of guessing, enforced in code | yes | not stated |
| Human decision required before drafting and before export | yes, two checkpoints | not stated |
| Free runtime, no account needed to try | yes (sample mode) | several have paid plans |

Safe message: FundFit does not compete on finding grants. It shortens the reading of one call and
shows its evidence. Do not claim that others lack a feature.

## R3. Techniques worth borrowing

| Technique | Source | What to take | Cost | Fits 4 days? |
| --- | --- | --- | --- | --- |
| Indirect prompt-injection defences: constrain the role in the system prompt, separate untrusted data, enforce an output schema, treat output as untrusted, human approval for decisions, adversarial tests | OWASP LLM01:2025, https://genai.owasp.org/llmrisk/llm01-prompt-injection/ **[search summary]**; OWASP says no fool-proof prevention is known | FundFit already has schema validation, quote checks and human gates. Add: delimiters, "the call is data" rule, a deterministic detector of instruction-like sentences, an adversarial test set | 3 h, a few live calls to measure | yes |
| Span-level evidence (cite exact passages, verify them) | already in FundFit (`fundfit/citations.py`) | show it more: click from a verdict to its passage and to the fact | 2 to 3 h | optional |
| Abstention | already enforced in `fundfit/match.py` | turn each `unknown` into the missing question (F1) | 3 h | yes |
| Cheap faithfulness check | already deterministic (`fundfit/checks.py`) | add a flag for claims about the call when the drafter never saw the call (F-07) | 1 h | yes |
| Human-in-the-loop log | already in the export | export the log even after "do not apply" (F-20) | 1 h | yes |
| Free-tier engineering | Groq limits per model (30 requests/min, 1,000 requests/day, 8,000 tokens/min, 200,000 tokens/day for `openai/gpt-oss-120b`) **[search summary]**, https://console.groq.com/docs/rate-limits; limits apply per organisation **[search summary]**. A third-party guide says the daily request limit drops on 14 Dec 2026 **[unverified]**: check the console. OpenRouter free models: 50 requests/day without a credit purchase **[search summary]**, https://openrouter.ai/docs/api/reference/limits | add the daily token window (F-04); fail early with a clear message | 1 h | yes |

## R4. Candidate features

Scoring, each 1 to 5 (5 is best): uplift per criterion (0 to 5) weighted by the jury weights,
U = (25 BV + 20 HJ + 20 AD + 15 FA + 10 UX + 10 DOC) / 100; then demo-ability in 3 minutes (D),
low effort (E), low risk (R), low quota cost (Q). **Total = 2 U + D + E + R + Q** (max 30).
Uplift is weighted twice because it is what the jury scores.

| Item | BV | HJ | AD | FA | UX | DOC | U | D | E | R | Q | Total |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F1 Missing-facts questions and readiness checklist (deterministic, from `unknown` verdicts) | 4 | 4 | 1 | 1 | 3 | 0 | 2.45 | 5 | 4 | 4 | 5 | **22.9** |
| H1 Hosted-demo hardening (F-01 to F-05, F-11, F-12, F-22) | 0 | 0 | 4 | 2 | 4 | 1 | 1.60 | 4 | 5 | 5 | 5 | **22.2** |
| F2 Deadlines by code: date parser on the quote, days left, `.ics` | 3 | 1 | 3 | 3 | 3 | 0 | 2.30 | 4 | 3 | 4 | 5 | **20.6** |
| F5 Injection defences and visible red-team samples | 0 | 2 | 5 | 0 | 1 | 3 | 1.80 | 5 | 3 | 4 | 4 | **19.6** |
| F6 Application pack (Markdown with requirements, quotes, log, checklist) | 2 | 2 | 0 | 0 | 2 | 1 | 1.20 | 3 | 4 | 5 | 5 | 19.4 |
| N1 Flag draft claims about the call (F-07, short fix) | 1 | 1 | 3 | 0 | 0 | 1 | 1.15 | 3 | 5 | 4 | 5 | 19.3 |
| F9 Frugality table (from existing results, docs only) | 0 | 0 | 1 | 4 | 0 | 2 | 1.00 | 2 | 5 | 5 | 5 | 19.0 |
| F7 Evidence click-through | 1 | 3 | 1 | 0 | 3 | 0 | 1.35 | 4 | 3 | 3 | 5 | 17.7 |
| F11 Time-study protocol for independent reviewers | 4 | 0 | 0 | 0 | 0 | 2 | 1.20 | 1 | 4 | 5 | 5 | 17.4 |
| F10 Accessibility pass (keyboard scroll, caption contrast, warning on mobile) | 0 | 0 | 0 | 4 | 2 | 0 | 0.80 | 2 | 4 | 4 | 5 | 16.6 |
| N2 Filter for non-conditions (over-extraction) | 3 | 1 | 3 | 1 | 3 | 0 | 2.00 | 3 | 3 | 2 | 2 | 14.0 |
| F8 Reliability report (repeated runs, p50/p95, stability) | 0 | 0 | 4 | 1 | 0 | 4 | 1.35 | 2 | 3 | 5 | 1 | 13.7 |
| N3 Drafts grounded in the call ("call facts" the drafter may cite) | 3 | 1 | 4 | 0 | 1 | 1 | 1.95 | 3 | 2 | 2 | 2 | 12.9 |
| F12 MCP tool `check_eligibility` | 0 | 0 | 1 | 0 | 0 | 0 | 0.20 | 1 | 2 | 4 | 5 | 12.4 |
| F3 Several calls, one founder, side by side | 4 | 2 | 1 | 0 | 2 | 0 | 1.80 | 4 | 1 | 2 | 1 | 11.6 |
| F4 French calls and UI | 2 | 0 | 1 | 4 | 2 | 0 | 1.50 | 3 | 1 | 2 | 2 | 11.0 |

Example of the arithmetic, F1: U = (25×4 + 20×4 + 20×1 + 15×1 + 10×3 + 10×0) / 100 = 2.45;
Total = 2×2.45 + 5 + 4 + 4 + 5 = 22.9.

Notes per item:
- F1: value is direct (66% of verdicts are `unknown`); no model call needed: the question is
  built from the requirement text. Evidence that users want it: none sourced beyond R2.
- H1: closes the two P0 demo risks; invisible when things go well, decisive when a judge hits
  the quota.
- F2: dates are computable; the model only finds the quote. Measurable without quota on the five
  stored calls (dates found by hand vs by parser).
- F5: matches the OWASP guidance in R3 and the "critical thinking" theme. Live behaviour needs a
  few calls (about 10) to measure; the deterministic detector needs none.
- F4: worth one live test on a French call (both models), not a full UI switch in 2 days.
- F3: high value but every extra call costs a full analysis of quota; too risky this week.

## R5. Third-party pages in `samples/calls/`

Read 2026-12-14.

| Source | robots.txt | Terms or notice | URL |
| --- | --- | --- | --- |
| Google for Startups Accelerator Africa | `User-agent: *` / `Allow: /` | Google terms; no content licence | https://startup.google.com/robots.txt, https://policies.google.com/terms |
| Tony Elumelu Foundation | only `/wp-admin/` disallowed | terms are programme rules; no reuse clause; "All Rights Reserved" | https://www.tonyelumelufoundation.org/terms-conditions |
| Villgro Africa | no disallow; `Crawl-Delay: 20` | no terms page; "All Rights Reserved" | https://villgroafrica.org/robots.txt |
| Y Combinator | `/faq` allowed | terms forbid copying, reproducing and scraping without authorisation | https://www.ycombinator.com/legal |
| Seedstars | no rules | no general site terms found; event terms protect Seedstars content | https://www.seedstarsworld.com/event-terms-conditions |

Open alternative: European Commission web content is reusable under CC BY 4.0 with credit and
indication of changes, unless stated otherwise (https://commission.europa.eu/legal-notice_en).
The reuse terms of the EU Funding & Tenders portal could not be read (page rendered by script),
and the French public licence page redirected: both **[unverified]**.

## R6. Hosting facts

From https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app,
`/share-your-app`, `/deploy-your-app/secrets-management`, `/deploy-your-app/deploy`, `/status`:
- Resources "approximately" 0.078 to 2 cores and 690 MB to 2.7 GB memory, stated "as of February
  2024" and subject to change.
- Apps without traffic for 12 hours go to sleep.
- One private app at a time; an app from a private repository is private; it can be made public
  in its sharing settings.
- Secrets are pasted in "Advanced settings" at deploy time and edited later in the app settings.
- Python version chosen in "Advanced settings".
- Pushing to the repository updates the app almost in real time; apps are hosted in the United
  States.

## Plan proposed for Tue 15 and Wed 16 (to be approved)

Rule: close the weaknesses of the evidence before adding visible features.

| Order | Item | Hours | Live calls |
| --- | --- | --- | --- |
| 0 | Fixes that need no decision: F-08 claim wording, F-01, F-03, F-10 (once the owner picks a licence), F-15, F-16, F-17, F-18 | 2 | 0 |
| 1 | H1 hosted-demo hardening | 3 | 0 |
| 2 | F5 injection defences, adversarial samples, tests; measure on the real models | 3 | about 10 |
| 3 | F1 missing-facts questions and checklist (in the UI and the export, with F-20) | 3 | 0 |
| 4 | F2 deadlines by code, days left, `.ics` | 3 | 0 |
| Thu | docs only: architecture diagram, `docs/RESPONSIBLE_AI.md`, frugality table (F9), AI disclosure numbers, demo script | - | 0 |

Dropped this week: F3, F4 (beyond one French test), F7, F8, F10 beyond the small fixes, F11 code,
F12, N2, N3. F-09 (third-party texts) needs the owner's decision before the repository is public.
