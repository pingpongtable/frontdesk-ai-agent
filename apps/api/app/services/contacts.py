"""Pull contact details customers type into chat, to fill in their end-user record."""

import re
from dataclasses import dataclass

from app.models import EndUser

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(\+?\d[\d -]{6,16}\d)(?!\d)")
NAME = re.compile(
    r"\b(?i:my name is|i am|i'm|this is|nama saya|saya)\s+([A-Z][\w'-]+(?: [A-Z][\w'-]+){0,3})"
    r"|我叫\s*(\S{2,10})",
)


@dataclass
class Contacts:
    name: str | None = None
    email: str | None = None
    phone: str | None = None


def extract(text: str) -> Contacts:
    found = Contacts()
    if m := EMAIL.search(text):
        found.email = m.group(0)
    if m := PHONE.search(text):
        digits = re.sub(r"[^\d+]", "", m.group(1))
        if 8 <= len(digits.lstrip("+")) <= 15:
            found.phone = digits
    if m := NAME.search(text):
        found.name = (m.group(1) or m.group(2) or "").strip() or None
    return found


def apply(user: EndUser, found: Contacts) -> list[str]:
    """Fill empty fields only; never overwrite what the customer or staff already set."""
    changed = []
    for field in ("name", "email", "phone"):
        value = getattr(found, field)
        if value and not getattr(user, field):
            setattr(user, field, value)
            changed.append(field)
    return changed
