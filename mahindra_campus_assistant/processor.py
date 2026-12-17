import re
from urllib.parse import urlparse
import fitz
import requests
from bs4 import BeautifulSoup

# Default allowlist: official Mahindra University website domain.
ALLOWED_DOMAIN = "mahindrauniversity.edu.in"

def extract_pdf_text(pdf_bytes):
    text_parts = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        for page in pdf:
            text_parts.append(page.get_text("text"))
    return "\n".join(text_parts)

def clean_text(text):
    """
    Remove common Outlook/email header lines and email addresses.
    This is a basic privacy filter, not a guarantee of anonymization.
    Review the document before upload.
    """
    cleaned_lines = []
    skip_header_block = False

    for line in text.splitlines():
        stripped = line.strip()
        lower = stripped.lower()

        # Remove common sender/recipient metadata and addresses.
        if re.match(r"^(from|to|cc|bcc|sent|received|reply-to)\s*:", lower):
            continue
        if re.search(r"\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b", stripped):
            # Remove address-only lines; keep other text after masking addresses.
            stripped = re.sub(r"\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b", "[email hidden]", stripped)
        if re.match(r"^(student name|recipient name|sender name|student id)\s*:", lower):
            continue
        if stripped:
            cleaned_lines.append(stripped)

    text = "\n".join(cleaned_lines)
    # Remove repeated whitespace while preserving paragraph boundaries.
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def split_into_chunks(text, max_chars=1100):
    paragraphs = [p.strip() for p in re.split(r"\n{1,}|(?<=[.!?])\s+(?=[A-Z0-9])", text) if p.strip()]
    chunks = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 1 <= max_chars:
            current = (current + "\n" + paragraph).strip()
        else:
            if current:
                chunks.append(current)
            if len(paragraph) > max_chars:
                for start in range(0, len(paragraph), max_chars):
                    chunks.append(paragraph[start:start + max_chars])
                current = ""
            else:
                current = paragraph
    if current:
        chunks.append(current)
    return chunks

def fetch_official_page(url):
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https":
        raise ValueError("Only HTTPS webpages are accepted.")
    if not (host == ALLOWED_DOMAIN or host.endswith("." + ALLOWED_DOMAIN)):
        raise ValueError(f"Only the official {ALLOWED_DOMAIN} domain is allowed in this prototype.")
    response = requests.get(
        url, timeout=15,
        headers={"User-Agent": "MahindraCampusAssistantPrototype/1.0"}
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else url
    body = soup.get_text("\n", strip=True)
    return title, body
