"""Durable public certificate codes, and the one QR generator in this app.

A COA's `coas.id` is not a durable identifier: the duplicate-lot overwrite path
deletes the row and inserts a replacement with a fresh uuid4, so anything printed
against the id dies the first time a corrected certificate is uploaded for that
lot. `coa_public_codes` exists so a physical label keeps working forever — see the
"Durable public certificate codes" section of CLAUDE.md.

Everything that renders a QR goes through here. The admin download and (from
Phase 2) the image stamping must produce byte-identical symbols; two generators
would drift on error-correction level, border or encoding mode, and the symptom —
a printed label resolving differently from the stamped image — would be found by a
customer rather than by us.
"""
import io
import secrets

import segno

from .config import settings

# Crockford base32: the digits and letters, minus I, L, O and U.
#
#   I/L vs 1 and O vs 0 are the pairs a human misreads off a scuffed label, and
#   the code is printed in human-readable form beneath the QR precisely so it can
#   be typed when the label is damaged. U is excluded so an 8-character code
#   cannot accidentally spell something unfortunate on a consumer product.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 8

# Crockford decode aliases, for when someone types what they see.
_ALIASES = {"I": "1", "L": "1", "O": "0"}

# Error correction Q (25%). At our URL length M and Q both land on a version-3
# 29x29 symbol, so Q's extra damage tolerance is free; H would push to version 4,
# meaning smaller modules at the same printed size for redundancy nothing here
# needs. Verified against segno with the real production URL.
QR_ERROR = "Q"
# 4 modules, per the QR spec. Baked into every artifact we hand out so a label
# designer cannot crop it away — a symbol butted against a panel edge is the most
# common unscannable-label failure.
QR_BORDER = 4


class PublicBaseUrlNotConfigured(RuntimeError):
    """PUBLIC_BASE_URL is unset, so no QR can be produced."""


def mint() -> str:
    """One random code. `secrets`, not `random`.

    Not because the code is a secret — it is printed on a jar — but because a
    predictable sequence would let anyone walk the whole catalogue, including the
    codes that answer "unavailable", which is exactly the inference
    `hidden_from_public` exists to suppress.
    """
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def normalize(raw: str | None) -> str | None:
    """Canonicalise a scanned or hand-typed code, or return None if it isn't one.

    Accepts lower case (the QR payload is uppercase, but a person typing the URL
    will not be), the display hyphen, surrounding whitespace, and the Crockford
    aliases above.
    """
    if not raw:
        return None
    cleaned = "".join(ch for ch in raw.strip().upper() if ch not in "- ")
    cleaned = "".join(_ALIASES.get(ch, ch) for ch in cleaned)
    if len(cleaned) != CODE_LENGTH or any(ch not in ALPHABET for ch in cleaned):
        return None
    return cleaned


def format_display(code: str) -> str:
    """ABCD1234 -> ABCD-1234. Stored unhyphenated; the hyphen is for human eyes."""
    half = CODE_LENGTH // 2
    return f"{code[:half]}-{code[half:]}"


def certificate_url(code: str) -> str:
    """The absolute URL a QR for this code resolves to.

    UPPERCASE on purpose, and this is not cosmetic: QR alphanumeric mode covers
    only 0-9, A-Z and a few symbols, and is far denser than byte mode. Uppercasing
    keeps the real URL in a version-3 symbol where lower case needs version 4 —
    bigger modules at the same printed size, which is what survives a scuffed
    label. Schemes and hosts are case-insensitive per RFC 3986, and the path is
    uppercase because the resolver normalises the code case-insensitively.

    Do not "tidy" this to lower case.
    """
    base = (settings.PUBLIC_BASE_URL or "").strip().rstrip("/")
    if not base:
        raise PublicBaseUrlNotConfigured(
            "PUBLIC_BASE_URL is not set, so a certificate QR code cannot be built. "
            "Set it to this app's public origin, e.g. https://prs-coa-database.onrender.com"
        )
    return f"{base}/c/{code}".upper()


def _symbol(code: str):
    return segno.make(certificate_url(code), error=QR_ERROR, micro=False)


def render_qr_png(code: str, scale: int = 20) -> bytes:
    """PNG bytes for `code`. `scale` is pixels per module."""
    buf = io.BytesIO()
    _symbol(code).save(buf, kind="png", scale=scale, border=QR_BORDER)
    return buf.getvalue()


def render_qr_svg(code: str, scale: int = 20) -> str:
    """SVG for `code` — what a print shop actually wants, since vector has no
    resampling artifacts at any label size."""
    buf = io.BytesIO()
    _symbol(code).save(buf, kind="svg", scale=scale, border=QR_BORDER, xmldecl=False)
    return buf.getvalue().decode("utf-8")
