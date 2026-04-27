"""
Text cleaning module.
Normalises unicode, collapses whitespace, and strips control characters
without lowercasing — OCR and AI both work better on original casing.
"""
import re
import unicodedata


def clean_text(text: str) -> str:
    """
    Light normalisation:
    - NFKD unicode normalisation (handles ligatures, full-width chars, etc.)
    - Remove control / non-printable characters
    - Collapse multiple spaces / tabs to a single space
    - Strip leading/trailing whitespace per line
    """
    # Normalise unicode
    text = unicodedata.normalize("NFKD", text)

    # Remove control characters (keep newlines)
    text = "".join(
        ch for ch in text if unicodedata.category(ch)[0] != "C" or ch in "\n\r\t"
    )

    # Collapse horizontal whitespace (spaces + tabs) within each line
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]

    # Remove fully blank lines that appear multiple times in a row
    result_lines: list[str] = []
    prev_blank = False
    for line in lines:
        if line == "":
            if not prev_blank:
                result_lines.append(line)
            prev_blank = True
        else:
            result_lines.append(line)
            prev_blank = False

    return "\n".join(result_lines).strip()
