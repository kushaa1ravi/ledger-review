# App stress test

Stress harness and findings for Ledger Review. Run on 2026-11-30 on Linux (4 CPUs, Python 3.13, Pillow 13, Tesseract 5.3.4 built with OpenMP, headless Chromium through Playwright 1.63). Synthetic inputs only. **Not run on Windows**, so the Windows-specific paths (launcher, Tesseract installer build) are untested.

Each script starts its own `app.py` on a free port, generates its fixtures at run time and writes PASS/FAIL checks to `results/`. A FAIL is a defect found under stress. Re-run after a fix to see it flip to PASS.

| Script | What it covers | Runtime here |
|---|---|---|
| `accuracy_stress.py` | parser edge cases; 576 rendered screenshots through `/ocr` and `/extract`; UPI, statement and scrolling layouts | ~2 min |
| `server_stress.py [--quick]` | malformed uploads, Tesseract misconfiguration, concurrency, amplification, stalled clients, soak | ~6 min (`--quick` skips the timeout-bound phases) |
| `browser_stress.js` | UI in Chromium at 390 px width: error messages, large batches, races, injection, keyboard focus, two tabs | ~4 min |

## What holds up

- The existing evaluation reproduces exactly: 15/15 on the benchmark and 3/5 on `eval/stress.py`. The port of `eval/browser_test.py` passes (B0).
- DNS-rebinding `Host` headers and cross-site `Origin`s get 403 (H13). Hostile file names and OCR text don't execute script, and the Markdown table keeps its columns (B8).
- Clearing or loading the demo while OCR is in flight leaves no stale rows (B10).
- No thread, file-handle or Tesseract-process leaks after timeouts, stalled connections or a 150-request soak (L5, L8).
- `/extract` on realistic text is fast: about 830 requests/s sequentially, with a 1 ms median (L1). Over-10 MB uploads show the 413 message in the browser (H14, B2). Images over 40 MP are refused (H6).

## Findings, most severe first

IDs point to checks in `results/*.json`.

### High

1. **Amounts written with ₹ are never captured from screenshots.** Tesseract's English model reads ₹ as `7`, `4`, `#`, `$`, `%` or `=`, or drops it, so the `INR/Rs/₹` prefix never matches. 0 of 192 rendered ₹ amounts were captured across DejaVu Sans, Roboto and Noto Sans, and a typical UPI "Payment successful" screen yields no rows (O1, O4). Most Indian payment and shopping apps show ₹, not INR.
2. **Silent wrong amounts.** `RE_AMOUNT` (`ledger.py:8`) takes the longest prefix that is not followed by a digit or a period. So `INR 1,540.00.` becomes ₹1.00, and 140 of 144 grouped amounts in sentences ending with a period were truncated (O2). OCR slips also become confident posted rows: `1,540,00` → ₹1,54,000, `1,54O.00` → ₹154, `1 540.00` → ₹1 (R1–R6). In the matrix, a phone-quality JPEG read `INR 499.00` as `499,00`, which became a **₹49,900.00 posted debit** (O3).
3. **Concurrent OCR collapses.** This Tesseract build uses OpenMP, and parallel processes oversubscribe the CPU. One request takes 0.2 s. Across three runs, two concurrent requests ranged from a 15 s median to every request hitting the 40 s timeout. At four, 75–100% of requests timed out (L3). Two browser tabs each extracting five screenshots took 99 s, and 3 of the 10 screenshots failed with a message telling the user to check their Tesseract install. The posted bank debit was lost in both tabs (B13). Setting `OMP_THREAD_LIMIT=1` for the Tesseract subprocess fixes it: one, two and four concurrent requests all succeed at a median of about 0.19 s, and the two-tab run takes 1.2 s (L4, B14).
4. **Not-yet-settled wording is labelled "posted".** On a statement, `Not yet posted`, `yet to be posted`, `Refund initiated`, `Payment processing`, `Upcoming payment`, `will be debited` and `blocked` all become posted rows (R8–R14). A `Cr` suffix becomes a debit (R7). The vocabulary is at `ledger.py:68-71`.
5. **Multi-transaction statements produce false duplicates.** Document-level `Transaction ID` and `Merchant` are copied onto every row (`ledger.py:83`, `ledger.py:94`). The duplicate key that uses the reference ignores the date (`ledger.py:104`). On a phone-size statement with 30 distinct debits, OCR read all 30 amounts correctly, yet 11 were blocked as duplicates, all carrying reference `ST-0001` (O5, R19). Eight of those 11 are same-day repeats of an amount, so adding the date to the key is not enough on its own.

### Medium

6. **The server drops the connection without any HTTP response** for truncated or corrupt images (`OSError` from `ledger.py:30`). The same happens when `TESSERACT_CMD` points to a missing file or to the install folder (`FileNotFoundError`/`PermissionError` from `ledger.py:35`), which is the README's step-4 situation. `app.py:42-43` catches only some exception types, so the UI shows just "Failed to fetch" (H1–H4, M1–M2, B1, B12).
7. **One long screenshot sinks the whole batch.** A 19.7 MP scrolling statement, inside the stated limit, OCRs to about 23,600 characters. `/extract` then rejects the entire batch: the per-document limit is 20,000 characters (`app.py:39`), and the error says "Use PNG, JPEG or WebP under 20 megapixels". Rows from the other screenshots are lost too (O6, H11, B4).
8. **Confirm silently fails after a manual row.** First confirm a manually added posted row. Then confirm an OCR posted row with the same amount and date and no reference. This throws `TypeError: Cannot read properties of undefined (reading 'toLowerCase')` at `web/app.js:38`, because manual rows have no `merchant`. Nothing happens on screen (B7). This is the documented equal-value-debits case.
9. **Work per `/extract` request is unbounded.** Each row copies the whole OCR line and everything before the amount (`ledger.py:65`, `ledger.py:84`). One 20,000-character single-line document returns about 150 MB in 7.5 s, with a server peak of about 510 MB RSS (L7). The largest batch the validator accepts, 12 such documents (240 KB), returned 1.8 GB after 86 s with a server peak of 5.2 GB RSS (measured separately; not part of the harness). Only local processes can send this, because the Origin check blocks websites, but the input caps don't bound the work.

### Low

10. The "under 20 megapixels" limit is effectively 40 MP: Pillow only warns between 1× and 2× `MAX_IMAGE_PIXELS` (`ledger.py:7`) (H5).
11. PNGs with a transparent background OCR as blank, because the alpha channel is dropped onto black (H7).
12. Misleading messages:
    - a 0-byte file → "Choose an image under 10 MB"
    - deeply nested JSON → "OCR unavailable"
    - `application/json; charset=utf-8` → 404
    - every `/extract` validation error talks about image formats

    (H8–H12, B3)
13. Stalled uploads are never timed out, and each one holds a server thread. The stdlib listen backlog of 5 resets some connections in a 64-client `/extract` burst (L2, L6). Only local clients can do this, so it matters little in practice.
14. Every Confirm or Exclude click re-renders all rows: 154 ms per click at 360 rows and about 0.9 s at 2,280 rows (B5, B6). Focus returns to `<body>` after Confirm, so keyboard users start again from the top (B11).
15. OCR text can carry a `[text](javascript:…)` link into the exported Markdown (B9). Dates other than ISO and `28 Nov 2026` stay "Unknown", including `28/11/2026` (R18). The README already notes limited date formats.

The case study's "0 wrong amounts" still holds on its 10-image benchmark. The stress set shows how wrong amounts reach the review list, so that result shouldn't be generalised.

## Suggested fixes, smallest first

- `ledger.py:35`: pass `env={**os.environ, 'OMP_THREAD_LIMIT': '1'}` to `subprocess.run`, and cap concurrent OCR with a semaphore.
- `app.py:42-43`: map `OSError` and `SyntaxError` from image decoding to the 400 message, and `OSError` from launching Tesseract to the 503 setup message.
- `web/app.js:38`: compare `(q.merchant||'')` instead of `q.merchant`.
- `RE_AMOUNT`:
  - accept only valid Indian or Western digit grouping;
  - require the amount to end at whitespace, the end of the line or sentence punctuation;
  - flag glued characters instead of silently taking a prefix.
- Posting status:
  - extend the non-posted vocabulary;
  - read `Cr`/`Dr` suffixes;
  - require an explicit posted cue, not just a generic settlement word.
- Multi-transaction statements: when a document has several amount lines, don't copy document-level references onto them, and include the date in the duplicate key.
- Validate the 20,000-character limit per document and name the file. Truncate `label` and `source`, and cap rows per document.
- ₹: no packaged Tesseract model fixes this. Measured separately on the same fixtures (not part of the harness), `eng` read 0/48, `Latin` 0/48, `eng+hin` 1/48 and `hin` 9/48, and `hin` garbled the English text. A fix needs a different OCR engine, a trained model or a ₹ glyph detector, verified on real screenshots. Until then, the README should say ₹ is not read from images.

## Reproduce

```bash
python eval/app-stress/accuracy_stress.py
python eval/app-stress/server_stress.py
node eval/app-stress/browser_stress.js
```

Requirements:

- **Accuracy and server scripts:** Tesseract with English data, and Pillow.
- **Browser script:** also Node 18+ and Playwright with Chromium: `npm install --no-save playwright` from the repository root, then `npx playwright install chromium`. Set `PYTHON` if `python3`/`python` isn't the interpreter that has Pillow, and `CHROMIUM_PATH` to reuse an existing Chromium.
- **Fonts:** DejaVu Sans, Roboto and Noto Sans are used when present (Debian/Ubuntu packages `fonts-dejavu`, `fonts-roboto-unhinted`, `fonts-noto-core`). On Windows the scripts look for Segoe UI, Nirmala UI and Arial.

OCR concurrency results depend on the CPU count and on whether your Tesseract build uses OpenMP.
