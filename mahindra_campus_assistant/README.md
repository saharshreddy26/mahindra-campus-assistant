# Mahindra University – Intelligent Campus Assistant (Stage 1)

A simple Python + Streamlit prototype for browsing campus announcements and asking questions against uploaded PDFs and approved official webpages.

## Features
- Four categories: Events, Club Activities, Assignments & Projects, Other Deadlines.
- Search across extracted document text.
- Displays supporting excerpts, source title, professor name (if entered), announcement date and source URL.
- PDF upload and official webpage ingestion.
- SQLite database stored locally.
- Basic duplicate detection.
- Basic email-header and email-address filtering.
- No answer is invented when no matching source is found.

## Requirements
- Python 3.10 or newer
- Internet connection only for fetching approved official webpages and installing packages

## Setup

### Windows (PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:CAMPUS_ADMIN_PASSWORD="choose-a-strong-local-password"
streamlit run app.py
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CAMPUS_ADMIN_PASSWORD="choose-a-strong-local-password"
streamlit run app.py
```

Open the local address Streamlit prints, usually http://localhost:8501.

## How to use
1. Open **Admin / Upload**.
2. Enter the admin password set in the terminal.
3. Upload a PDF notice/email.
4. Choose the correct category and optionally enter branch, professor, announcement date, event date and deadline.
5. Confirm that you are authorized to share the document and have reviewed it for personal/confidential information.
6. Students can browse the four categories or use the search bar.

To add a public university webpage, use the **Add official webpage** tab. The prototype only accepts HTTPS URLs on `mahindrauniversity.edu.in` or its subdomains. Confirm the current official domain before changing this allowlist in `processor.py`.

## Important limitations
- This is a prototype, not a production or Play Store-ready app.
- Search uses simple keyword matching, not a trained AI model or full semantic search.
- The displayed answer is based on retrieved text excerpts; it does not yet use an LLM to synthesize multi-document answers.
- Dates and professor names are entered by the uploader in this version. The system does not reliably infer them automatically.
- Scanned PDFs need OCR; OCR is not included.
- The privacy filter removes common email header lines and masks email addresses, but it cannot reliably identify every student name or sensitive detail in arbitrary PDF text. Review documents before upload. Do not upload confidential, personal, or unauthorized emails.
- Uploaded original PDFs are not saved. Extracted cleaned text and source metadata are saved in `campus_assistant.db`.
- The local SQLite database is not designed for simultaneous multi-user production hosting. A deployed version needs authentication, access controls, secure hosting, backups and a privacy review.
- The prototype does not automatically sync every six hours. PDFs are manually uploaded. A scheduled ingestion workflow can be added later.
- It does not send notifications or calendar reminders yet.

## Project structure
```text
mahindra_campus_assistant/
├── app.py
├── database.py
├── processor.py
├── requirements.txt
├── README.md
└── campus_assistant.db   # created automatically on first run
```
