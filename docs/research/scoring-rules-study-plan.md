# Study plan: When the Scorer Is Wrong

**Author:** Faraz Mubeen Haider. **Version 1, 24 December 2026.** Written before any model was run on the test questions below.

**Question:** When AI writes a database query, how much does its score depend on small scoring rules? Do those rules make the score more correct, or only higher?

**Why:** In QueryLens, the same 60 answers scored 33 with one scorer and 53 with another. That test was small, and the rules were changed after seeing the failures. It is the reason for this study, not evidence in it.

## Test
- **Questions:** BIRD Mini-Dev, SQLite, 2026 version (500 questions, 11 databases, dataset commit `5b256b5`). Use BIRD's own prompts unchanged.
- **Models:** `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`. Temperature 0, default reasoning setting, one answer per question. Add a fourth model only before the runs start.
- **Order:** Shuffle the questions once with seed 2027. Every model gets the same order. Stop on 11 January and use the questions that all models finished. At least 300 are needed.
- **Failures:** Retry only when the service fails. A query that does not run, or takes over 30 seconds, counts as wrong.

## Scoring rules
Start from the official BIRD scorer. It ignores row order and repeated rows, but needs the same columns in the same order. Change **one rule at a time**, then all together.

| Rule | Change | Effect |
|---|---|---|
| 1 | Columns may be in a different order | Easier |
| 2 | Extra columns are allowed | Easier |
| 3 | Text `'2021'` equals number `2021` | Easier |
| 4 | Numbers are rounded to 2 decimals | Easier |
| 5 | Repeated rows must match | Stricter |
| 6 | Row order must match if the question asks for it. Tied rows may swap. | Stricter |
| 7 | Row order must match whenever the answer key sorts, as in the old QueryLens scorer | Stricter |

Rules 6 and 7 are never used together. "All together" means rules 1 to 6. For rule 6, mark which questions ask for an order **before** seeing any model answer. Do not add special answer keys for single questions.

## Check by hand
1. Take every answer whose result changes under any rule. If there are more than 200, pick 200 at random.
2. Add 50 random answers that did not change.
3. Two people judge each one alone, without seeing the model name or the score: **correct**, **wrong**, or **question or answer key is faulty**.
4. Report how often they agree (Cohen's kappa). Then settle the differences together.

## What we will report
- **Main result:** for each rule, how many answers changed, and how many of those changes were right according to the hand check.
- **Second result:** the score change for each model, with 95% ranges (bootstrap over questions), and whether the model order changes. Three models are too few for a strong claim about ranking.
- **We expect:** rules 1 and 2 fix the most unfair failures, but rule 2 also lets some bad answers pass.
- **A change matters** if it moves a model's score by 3 points or more. If no rule does, we report that as the result.

## Limits
One dataset, one database type, three models, two from the same family. BIRD's 2026 update made many questions clearer, so the effects may be small. We saw BIRD's published scores and counted question types before writing this plan.

## Changes and AI use
Do not edit this plan after the runs start. Write any change below, with date and reason. Claude (Anthropic) helped write this plan and will help with code. People make the hand judgements.

**Changes:** none.
