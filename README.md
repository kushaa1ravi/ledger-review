# Ledger Review

An AI-assisted portfolio prototype that runs locally for **Purchase Screenshot to Ledger (Markdown Handoff)**. It reads English-language INR purchase screenshots using Tesseract's OCR, then uses explicit rules to suggest ledger rows. No paid API, hosted model, account connection or external uploads. It does not post anything to your accounting system.

## Start on the Galaxy Book5 (Windows)

1. Unzip the whole package into a folder. Reuse your installed Python 3.11; you don't need or use Chatterbox's environment.
2. Install [Tesseract OCR for Windows](https://github.com/tesseract-ocr/tesseract/releases) with the **English** language data. Or run this in PowerShell: `winget install --id tesseract-ocr.tesseract --exact`. Setup requires internet.
3. Double-click **Start-Windows.cmd**. The first launch installs Pillow in a separate environment. Keep its window open and visit **http://127.0.0.1:8765** on that same computer.
4. If Tesseract is installed in a nonstandard location, run the following in PowerShell from the extracted project folder with your actual path:
   ```powershell
   $env:TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
   .\.venv\Scripts\python.exe app.py
   ```
   If port 8765 is in use, add `--port 8766` and use the URL printed in the terminal. The Windows launcher is included but was not run on Windows for this delivery.

For Linux or macOS, install Tesseract with English data from your OS packages, then use `python -m venv .venv`, `source .venv/bin/activate`, `python -m pip install -r requirements.txt`, and `python app.py`. No GPU needed.

## Try it before using real records

- Use **Try synthetic example** to see review behavior instantly. That button uses prewritten OCR text and does not test OCR. To test actual PNG intake, select `eval/screenshots/checkout.png`, `bank.png` and `overlap.png` together.
- Flagged rows put the original image and highlighted OCR line beside the edit controls, or above them on a narrow screen. A suspected overlap shows a second source when available. Use **Edit row** to jump to the fields, **Confirm row** to include it, or **Exclude** to leave it out. Open the separate source evidence panels for full OCR text and metadata. Review amount, date, reference, category of evidence and raw lines. For unreadable or missing information, leave it unknown. Add missing rows manually.
- Confirm the posted debit and the checkout estimate separately. If a posted line has a clearly labeled amount but no currency marker, verify INR against the original before checking the confirmation box. The same debit appears in the overlap. Exclude the overlap; don't confirm it as a new payment.
- Copy the Markdown or download the file. If updating an existing ledger, reconcile by posted bank reference first. Export may include OCR evidence or account-related details from your own screenshots; redact before sharing.
- Real screenshots stay on your machine, in memory during the session. Clearing or closing removes the app's current records; exported files remain where you saved them. No browser storage is used.

## Limits

This is OCR plus deterministic rules, not a general-purpose financial vision model. It currently recognizes common English labels and INR/Rs/₹ values, not all app layouts, date/currency formats, multi-column layouts, recurring instalment schedules or images with uncertain text. It does not guarantee correct OCR even for common inputs. It does not automatically infer product categories, missing dates, or real posted payments from checkout. A statement-style layout is evidence to review, not proof of settlement. Duplicates are checked within this batch only. Matching references can block a row. Equal amounts without references are not enough to block a transaction; similar rows on different screenshots are flagged for manual overlap review. Manual overrides need careful review. Don't use the export as a reconciliation or tax record without checking the source.

## Reproduce the evaluation

1. Start the app on port 8765. From this folder run `python eval/evaluate.py`.
2. The harness sends only synthetic images and OCR transcripts through the actual intake API. It opens the answer key after both candidate sets are produced. Compare `eval/results.json`.
3. Browser verification is optional: `python -m pip install playwright`, `python -m playwright install chromium`, then `python eval/browser_test.py` while the server is running.

The supplied browser smoke test passed on headless Chromium at mobile width. The Windows start script was not tested on a Windows machine. A separate controlled human comparison is still needed. Run two fresh, comparably complex orders manually and two with OCR + review. Alternate order of the methods and use the same acceptance criteria. The timer in the app is for human sessions; a browser smoke test of the timer is not a human benchmark.

The [one-page case study](CASE-STUDY.md) summarizes the core benchmark and the separate stress test. With the server running, `python eval/stress.py` reruns the four original stress screenshots as regression tests. `python eval/holdout.py` generates ten new fictional scenarios and checks that the new rules do not pick up unsupported amounts or suppress distinct payments. These tests are synthetic, not evidence of real-world accuracy.
