# Ledger Review · Product case study

*Portfolio prototype built with AI assistance, based on Kushaal’s purchase-to-ledger workflow.*

**Problem.** Purchase evidence is scattered across checkout screenshots, EMI schedules and posted bank charges. A fast extractor creates extra work if it treats an estimated total as a debit, fills in a missing date, or counts an overlapping screenshot twice.

**Decision.** Make the AI assist with transcription, not decide what enters the ledger. Local neural OCR produces the text. Rules suggest candidate rows, attach the line they came from and keep posting status explicit. The reviewer can edit, confirm or exclude before copying Markdown. Missing facts stay unknown. No integration writes directly to a ledger.

**Test.** Ten fictional English/INR screenshots, 15 candidate rows. The OCR and parser saw the images and OCR text only; the scorer opened a separate answer key after predictions. Compared the same OCR output under two rule sets: a deliberately simple total/charge heuristic with a document-date fallback, and review-first rules for evidence type, date provenance and duplicate candidates.

| Measure | Simple heuristic | Review-first |
|---|---:|---:|
| Exact candidate rows (amount, type, date, duplicate state) | 4/15 | 15/15 |
| Wrong amounts | 0 | 0 |
| Unsupported or wrong dates | 9 | 0 |
| Non-posted amounts mislabeled as posted | 3 | 0 |
| Duplicate posted charges not blocked | 1 | 0 |
| Candidate net posted outflow (key: ₹4,884.03) | ₹16,022.48 | ₹4,884.03 |

**Iteration.** The baseline showed why adding a generic document date to each row was unsafe. The revised rules preserve the source role of a date, separate estimates from posted entries, and put likely duplicates into a blocked review state. An elapsed-time control supports a future review-time study, but OCR runtime is not human time saved.

**Stress retest.** The first release matched 3 of 5 candidates on four additional fictional screenshots. It missed a posted debit without a currency marker and falsely blocked one of two equal debits without references. The next iteration recovers a clearly labeled value as a candidate without assuming the currency, and requires the reviewer to verify INR before export. Equal debits in a single statement remain individually reviewable; a similar payment in a different screenshot asks for an explicit overlap check.

| Synthetic set | First release | Reliability update |
|---|---:|---:|
| Core, 10 screenshots | 15/15 | 15/15 |
| Original stress, 4 screenshots | 3/5 | 5/5 |
| New holdout, 10 screenshots | 4/7 | 7/7 |

The stress set was used to guide the fix and is now a regression test. The new holdout was specified before the rule changes: it checks foreign-currency lookalikes, unrelated decimals, repeated references with conflicting evidence, and cross-screenshot matches without a reference. Row scores count amount, type, date and duplicate state; the browser test separately verifies that an unresolved currency cannot enter the INR export.

**Limits and next decision.** This is a small synthetic pilot, not a real-world accuracy or savings claim. A Chromium smoke test verified actual image upload, review and Markdown download. No real bank data was included and no human time comparison was measured. Recheck on redacted, unseen screenshots from multiple real apps. Run a manual versus OCR-plus-review crossover using comparable screenshots. Launch only if there are no critical errors in the reviewed output and total review time falls. Use missed rows and edit counts to decide what to improve first.
