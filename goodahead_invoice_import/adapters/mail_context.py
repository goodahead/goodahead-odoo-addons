# Copyright 2026 Goodahead Oy
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The email as an import record and a bill show it.

🔴 EVERY COPY OF THE EMAIL GOES THROUGH `email_display`: the copies on
sibling records, the gateway's post on the first record, the note on the
bill. An email's text is the sender's HTML; shown as is, a remote picture
(a tracking pixel) is fetched every time somebody opens the record, telling
the sender who looked, and an embedded (``cid:``) picture shows broken
wherever the part it points at is not. So every picture becomes a visible
mark, and only text is kept. Lives in ``adapters/`` because it uses the
ERP's sanitizer (``lib/`` stays pure Python)."""

from lxml import html as lxml_html
from markupsafe import Markup, escape

from odoo.tools import html2plaintext, html_sanitize, plaintext2html
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)
# 🔴 TRANSLATED THROUGH `env._`, NEVER `str()`: a lazy string finds its
# language from a web request or the caller's frame, and the mail gateway
# runs from the fetchmail cron with neither. `str(PICTURE_MARK)` there raised
# and refused the whole email (caught by the ship run, not by the tests).

PICTURE_MARK = _lt("[picture left out]")
SHORTENED_MARK = _lt("(shortened — the full email is on the import record)")

# The note on a bill shows at most this many characters of the email's text.
BILL_TEXT_LIMIT = 100000

# 🔴 AN ALLOW-LIST, NOT A LIST OF THE WAYS A PICTURE GETS IN. The sanitizer keeps <video>/<audio>/<source> with their `src`, and
# a style such as `background-image: image-set('https://…')` passes both its
# whitelist and a `url(` check — each loads a tracker when the record opens.
# So: no inline style at all, no media element, and no attribute that makes
# the browser fetch anything; only text, links and plain markup stay.
_MEDIA_TAGS = ("video", "audio", "source", "track", "picture", "object", "embed", "iframe")
_LOADING_ATTRIBUTES = ("src", "srcset", "background", "poster", "data", "style", "lowsrc", "dynsrc")


def email_display(env, sender, subject, date, body_html, limit=None, with_header=True):
    """The email as safe HTML, its marks and labels in ``env``'s language: a header (sender, date, subject) unless
    ``with_header`` is false, then the cleaned text. ``limit`` caps the text
    at that many characters, as plain text, with `SHORTENED_MARK`; without
    it the whole text is kept. An email without text shows the header
    alone."""
    parts = []
    if with_header:
        parts.append(
            Markup("<p><b>%s</b> %s<br/><b>%s</b> %s<br/><b>%s</b> %s</p>")
            % (
                env._(_lt("From:")),
                sender or "",
                env._(_lt("Date:")),
                date or "",
                env._(_lt("Subject:")),
                subject or "",
            )
        )
    text = _clean_text(env, body_html)
    if text and limit:
        # Measured on the text a person reads, not on the markup around it:
        # a forwarded thread is mostly markup.
        plain = html2plaintext(text, include_references=False)
        if len(plain) > limit:
            text = plaintext2html(plain[:limit]) + Markup("<p><i>%s</i></p>") % env._(SHORTENED_MARK)
    if text:
        parts.append(text)
    return Markup("").join(parts)


def _clean_text(env, body_html):
    """``body_html`` sanitized, every picture a mark, no style that loads a
    URL. Empty when there is no visible text and no picture."""
    if not body_html or not str(body_html).strip():
        return Markup("")
    cleaned = html_sanitize(str(body_html), strip_style=True)
    if not cleaned or not str(cleaned).strip():
        return Markup("")
    try:
        root = lxml_html.fragment_fromstring(str(cleaned), create_parent="div")
    except Exception:
        # Unparseable after sanitizing: show it as plain text, which never
        # loads anything.
        return plaintext2html(html2plaintext(str(cleaned), include_references=False))
    pictures = 0
    for img in list(root.iter("img")):
        mark = lxml_html.Element("span")
        mark.text = env._(PICTURE_MARK)
        mark.tail = img.tail
        img.getparent().replace(img, mark)
        pictures += 1
    for media in [e for e in root.iter() if e.tag in _MEDIA_TAGS]:
        if media.getparent() is None:
            continue
        mark = lxml_html.Element("span")
        mark.text = env._(PICTURE_MARK)
        mark.tail = media.tail
        media.getparent().replace(media, mark)
        pictures += 1
    for element in root.iter():
        for attr in _LOADING_ATTRIBUTES:
            if attr in element.attrib:
                del element.attrib[attr]
    if not pictures and not (root.text_content() or "").strip():
        return Markup("")
    inner = (root.text or "") and escape(root.text)
    inner = Markup(inner) + Markup("").join(
        Markup(lxml_html.tostring(child, encoding="unicode")) for child in root
    )
    return inner
