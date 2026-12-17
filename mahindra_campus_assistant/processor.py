
"""PDF and official-webpage processing for Mahindra University Campus Assistant.

This first version uses transparent, rule-based extraction. It never uses an
external AI service or API key. Uncertain fields are left blank for review.
"""

import re
from urllib.parse import urlparse

import fitz
import requests
from bs4 import BeautifulSoup

# Default allowlist: official Mahindra University website domain.
ALLOWED_DOMAIN = "mahindrauniversity.edu.in"

CATEGORY_OPTIONS = [
    "Events",
    "Club Activities",
    "Assignments & Projects",
    "Other Deadlines",
    "General University Information",
]

_MONTH_PATTERN = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
_DATE_PATTERN = re.compile(
    rf"(?&lt;!\w)(?:"
    rf"\d{{4}}[-/]\d{{1,2}}[-/]\d{{1,2}}|"
    rf"\d{{1,2}}[-/]\d{{1,2}}[-/]\d{{4}}|"
    rf"\d{{1,2}}(?:st|nd|rd|th)?\s+{_MONTH_PATTERN}\s*,?\s+\d{{4}}|"
    rf"{_MONTH_PATTERN}\s+\d{{1,2}}(?:st|nd|rd|th)?\s*,?\s+\d{{4}}"
    rf")(?!\w)",
    re.IGNORECASE,
)


def extract_pdf_text(pdf_bytes):
    """Extract selectable text and preserve page boundaries for later parsing."""
    text_parts = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as pdf:
        for page_number, page in enumerate(pdf, start=1):
            page_text = page.get_text("text")
            if page_text.strip():
                text_parts.append(f"\n\n[PAGE {page_number}]\n{page_text}")
    return "\n".join(text_parts).strip()


def clean_text(text):
    """Remove common email metadata and mask email addresses.

    This is only a basic privacy filter. It cannot guarantee that all student
    names, IDs, phone numbers, or confidential text are removed. Review every
    extracted announcement before saving it.
    """
    cleaned_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        lower = stripped.lower()

        if not stripped:
            cleaned_lines.append("")
            continue

        # Remove common Outlook sender/recipient metadata lines.
        if re.match(r"^(from|to|cc|bcc|sent|received|reply-to)\s*:", lower):
            continue
        if re.match(r"^(student name|recipient name|sender name|student id)\s*:", lower):
            continue

        # Mask any email address embedded in a body line.
        stripped = re.sub(
            r"\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b",
            "[email hidden]",
            stripped,
        )
        cleaned_lines.append(stripped)

    cleaned = "\n".join(cleaned_lines)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def split_into_chunks(text, max_chars=1100):
    paragraphs = [
        p.strip()
        for p in re.split(r"\n{1,}|(?&lt;=[.!?])\s+(?=[A-Z0-9])", text)
        if p.strip()
    ]
    chunks = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 1 &lt;= max_chars:
            current = (current + "\n" + paragraph).strip()
        else:
            if current:
                chunks.append(current)
            if len(paragraph) &gt; max_chars:
                for start in range(0, len(paragraph), max_chars):
                    chunks.append(paragraph[start : start + max_chars])
                current = ""
            else:
                current = paragraph
    if current:
        chunks.append(current)
    return chunks


def _split_at_line_starts(text, start_pattern):
    """Split text at matching line starts, preserving each matching line."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if start_pattern.match(line.strip())]
    if len(starts) &lt; 2:
        return []
    # Keep any introductory lines with the first detected announcement rather
    # than silently dropping them (they may contain sender/date details).
    boundaries = [0] + starts[1:]
    boundaries.append(len(lines))
    blocks = []
    for position in range(len(boundaries) - 1):
        block = "\n".join(lines[boundaries[position] : boundaries[position + 1]]).strip()
        if len(block) &gt;= 30:
            blocks.append(block)
    return blocks if len(blocks) &gt;= 2 else []


def split_announcements(text):
    """Separate obvious emails/announcements in a compiled PDF.

    Recognized boundaries include repeated Outlook From: headers, forwarded
    message separators, repeated Subject: headers, and numbered Announcement /
    Email / Notice headings. If no reliable boundary is found, the whole PDF
    is returned as one draft rather than inventing divisions.
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n[ \t]*\n[ \t]*\n+", "\n\n", normalized).strip()
    if not normalized:
        return [], "No readable text was extracted from the PDF."

    # Strongest separators first.
    patterns = [
        re.compile(r"^(?:From|De|Sender)\s*:", re.IGNORECASE),
        re.compile(r"^(?:[-=_ ]*)?(?:[-]{2,}\s*)?(?:Original Message|Forwarded message)(?:\s*[-]{2,})?$", re.IGNORECASE),
        re.compile(r"^(?:Subject|Subj)\s*:", re.IGNORECASE),
        re.compile(r"^(?:#{1,4}\s*)?(?:Announcement|Email|Notice|Update)\s*#?\d+\s*[:\-–—].+", re.IGNORECASE),
        re.compile(r"^(?:#{1,4}\s*)?(?:Event|Club Activity|Assignment|Deadline)\s*#?\d+\s*[:\-–—].+", re.IGNORECASE),
    ]
    for pattern in patterns:
        blocks = _split_at_line_starts(normalized, pattern)
        if blocks:
            return blocks, f"Separated into {len(blocks)} blocks using recognizable email or announcement headings."

    return [normalized], (
        "Only one block could be identified. If this PDF contains several items, "
        "the text may not have clear separators. Use a compiled PDF with repeated "
        "Subject: headers or headings such as 'Announcement 1: ...'."
    )


def _parse_date(value):
    """Return ISO date for unambiguous supported formats; otherwise None."""
    candidate = value.strip()
    candidate = re.sub(r"(?i)(\d)(st|nd|rd|th)\b", r"\1", candidate)
    formats = (
        "%Y-%m-%d", "%Y/%m/%d",
        "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%B %d %Y",
        "%b %d, %Y", "%b %d %Y",
    )
    for fmt in formats:
        try:
            from datetime import datetime
            return datetime.strptime(candidate, fmt).date().isoformat()
        except ValueError:
            pass

    # Numeric day/month/year is common in Indian university communications.
    # When both first numbers are &lt;= 12, the order is ambiguous, so do not guess.
    match = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", candidate)
    if match:
        first, second, year = map(int, match.groups())
        if first &lt;= 12 and second &lt;= 12:
            return None
        day, month = (first, second) if first &gt; 12 else (second, first)
        try:
            from datetime import date as date_class
            return date_class(year, month, day).isoformat()
        except ValueError:
            return None
    return None


def _first_date_in_line(line):
    for match in _DATE_PATTERN.finditer(line):
        parsed = _parse_date(match.group(0))
        if parsed:
            return parsed
    return ""


def _extract_dates(block):
    announcement_date = ""
    event_date = ""
    deadline = ""
    ambiguous_date_found = False

    for line in block.splitlines():
        stripped = line.strip()
        lower = stripped.lower()
        matches = list(_DATE_PATTERN.finditer(stripped))
        if not matches:
            continue

        # An email's Sent:/Date: header is the strongest signal for the
        # announcement date. Do not mistake dates in its body for that field.
        if not announcement_date and re.match(r"^(sent|date|announcement date)\s*:", lower):
            for match in matches:
                parsed = _parse_date(match.group(0))
                if parsed:
                    announcement_date = parsed
                    break
                ambiguous_date_found = True
            continue

        # Classify each date using words immediately before that date, not the
        # entire line. One line may mention both an event date and its deadline.
        for match in matches:
            parsed = _parse_date(match.group(0))
            if not parsed:
                ambiguous_date_found = True
                continue

            prefix = lower[max(0, match.start() - 120):match.start()]
            # Keep the context local to this date. A later sentence on the same
            # line may refer to a different date type (for example event date
            # followed by a registration deadline).
            prefix = re.split(r"[.;]", prefix)[-1]

            deadline_context = re.search(
                r"\b(deadline|due|submit|submission|last date|registration|register|apply|application)\b",
                prefix,
            )
            event_context = re.search(
                r"\b(event|scheduled|held|takes place|workshop|seminar|webinar|"
                r"competition|fest|meeting|session|orientation|conference)\b",
                prefix,
            )

            if not deadline and deadline_context:
                deadline = parsed
            elif not event_date and event_context:
                event_date = parsed

    return announcement_date, event_date, deadline, ambiguous_date_found


def _extract_title(block, fallback_number):
    for line in block.splitlines():
        match = re.match(r"^\s*(?:subject|subj|title)\s*:\s*(.+?)\s*$", line, re.IGNORECASE)
        if match and len(match.group(1).strip()) &gt;= 3:
            return match.group(1).strip(), True

    ignored = re.compile(
        r"^(from|to|cc|bcc|sent|received|reply-to|date|[\[&lt;].*page.*[\]&gt;])\s*:",
        re.IGNORECASE,
    )
    for line in block.splitlines():
        candidate = line.strip().strip("#*-_ ")
        if not candidate or ignored.match(candidate):
            continue
        if candidate.startswith("[PAGE ") or candidate.lower() in {"original message", "forwarded message"}:
            continue
        if len(candidate) &gt;= 5:
            return candidate[:160], False
    return f"Announcement {fallback_number}", False


def _extract_professor(block):
    # Prefer explicitly labelled faculty/professor fields.
    labelled = re.compile(
        r"^(?:professor(?: name)?|faculty(?: coordinator| in[- ]charge)?|"
        r"faculty contact|instructor)\s*[:\-]\s*(.+)$",
        re.IGNORECASE,
    )
    for line in block.splitlines():
        match = labelled.match(line.strip())
        if match:
            value = re.sub(r"\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b", "", match.group(1)).strip(" ,.;&lt;&gt;[]")
            if value and len(value) &lt;= 100:
                return value

    # Otherwise capture names only when the source explicitly uses Dr./Prof.
    title_pattern = re.compile(
        r"\b(?:Professor|Prof\.?|Dr\.?)[ \t]+"
        r"([A-Z][A-Za-z.'-]+(?:[ \t]+[A-Z][A-Za-z.'-]+){0,3})"
    )
    for line in block.splitlines():
        for match in title_pattern.finditer(line):
            name = match.group(0).strip(" ,.;:-")
            if len(name) &lt;= 100:
                return name
    return ""


def _extract_branch_year(block):
    year = ""
    year_patterns = [
        (r"\bfirst[- ]year\b|\b1st[- ]year\b", "First Year"),
        (r"\bsecond[- ]year\b|\b2nd[- ]year\b", "Second Year"),
        (r"\bthird[- ]year\b|\b3rd[- ]year\b", "Third Year"),
        (r"\bfourth[- ]year\b|\b4th[- ]year\b", "Fourth Year"),
        (r"\ball years\b|\ball-year students\b", "All Years"),
    ]
    for pattern, label in year_patterns:
        if re.search(pattern, block, re.IGNORECASE):
            year = label
            break

    branch = ""
    for line in block.splitlines():
        match = re.match(r"\s*(?:branch|department|school)\s*[:\-]\s*(.{2,80})", line, re.IGNORECASE)
        if match:
            branch = match.group(1).strip(" .;,")
            break

    # Only combine details that the source states explicitly.
    if year and branch:
        return f"{year} – {branch}"
    if year:
        return f"{year} – Branch not specified"
    if branch:
        return f"Year not specified – {branch}"
    if re.search(r"\ball years\b", block, re.IGNORECASE) and re.search(r"\ball branches\b", block, re.IGNORECASE):
        return "All Years – All Branches"
    return ""


def _guess_category(block):
    text = block.lower()
    if re.search(r"\b(assignment|project submission|coursework|homework|lab report)\b", text):
        return "Assignments & Projects", True
    if re.search(r"\b(club|society|recruitment|club registration|club activity)\b", text):
        return "Club Activities", True
    if re.search(r"\b(workshop|seminar|webinar|fest|festival|conference|competition|event|hackathon|orientation|guest lecture)\b", text):
        return "Events", True
    if re.search(r"\b(deadline|registration|application|apply by|last date|form submission)\b", text):
        return "Other Deadlines", True
    return "General University Information", False


def extract_announcements(raw_text, source_name="Uploaded PDF"):
    """Return editable announcement drafts extracted from a compiled PDF."""
    blocks, split_note = split_announcements(raw_text)
    drafts = []

    for index, raw_block in enumerate(blocks, start=1):
        title, title_found = _extract_title(raw_block, index)
        category, category_confident = _guess_category(raw_block)
        professor = _extract_professor(raw_block)
        branch = _extract_branch_year(raw_block)
        announcement_date, event_date, deadline, ambiguous_date = _extract_dates(raw_block)
        safe_content = clean_text(raw_block)

        flags = []
        if not title_found:
            flags.append("Title was not clearly labelled; please verify it.")
        if not category_confident:
            flags.append("Category was not confidently identified; please select the correct category.")
        if not professor:
            flags.append("Professor/faculty name was not identified in the source.")
        if not branch:
            flags.append("Year/branch was not explicitly identified in the source.")
        if ambiguous_date:
            flags.append("At least one date had an ambiguous numeric format and was left blank.")
        if not (announcement_date or event_date or deadline):
            flags.append("No clearly labelled announcement, event, or deadline date was identified.")

        drafts.append({
            "title": title,
            "category": category,
            "branch": branch,
            "professor": professor,
            "announcement_date": announcement_date,
            "event_date": event_date,
            "deadline": deadline,
            "content": safe_content,
            "review_flags": flags,
            "source_name": source_name,
        })

    if len(drafts) == 1:
        drafts[0]["segmentation_note"] = split_note
    else:
        for draft in drafts:
            draft["segmentation_note"] = split_note
    return drafts


def fetch_official_page(url):
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https":
        raise ValueError("Only HTTPS webpages are accepted.")
    if not (host == ALLOWED_DOMAIN or host.endswith("." + ALLOWED_DOMAIN)):
        raise ValueError(f"Only the official {ALLOWED_DOMAIN} domain is allowed in this prototype.")
    response = requests.get(
        url,
        timeout=15,
        headers={"User-Agent": "MahindraCampusAssistantPrototype/1.0"},
    )
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else url
    body = soup.get_text("\n", strip=True)
    return title, body
