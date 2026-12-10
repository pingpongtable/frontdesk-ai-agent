"""Patient details for bookings: validation, masking, eligibility and add-on suggestions.

ID numbers (NRIC, FIN, passport) are only entered through the booking form, are masked in
every log, admin view and model call, and NRIC is never collected here (it would come only
from Singpass Myinfo, which is not enabled).
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from app.models import AddOn, EndUser, Package

GENDERS = ("female", "male", "other")
LOCAL_NATIONALITIES = {"singapore", "singaporean", "singapore pr", "singapore permanent resident"}

_NRIC = re.compile(r"\b([STFGM])(\d{7})([A-Z])\b", re.I)
_PASSPORT = re.compile(r"\b([A-Z]{1,2})(\d{6,9})\b")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def mask_id(value: str | None) -> str | None:
    """S1234567A -> S****567A; E12345678 -> E*****678."""
    if not value:
        return value
    v = value.strip().upper()
    if len(v) <= 4:
        return "*" * len(v)
    return v[0] + "*" * (len(v) - 4) + v[-3:]


def mask_ids(text: str) -> str:
    """Mask NRIC/FIN and passport-like numbers in free text before it is stored or sent to
    a model. Customers are asked to use the booking form for ID numbers instead."""
    text = _NRIC.sub(
        lambda m: f"{m.group(1).upper()}****{m.group(2)[-3:]}{m.group(3).upper()}", text
    )
    return _PASSPORT.sub(lambda m: m.group(1) + "*" * (len(m.group(2)) - 3) + m.group(2)[-3:], text)


def age_on(dob: date, day: date | None = None) -> int:
    day = day or datetime.now(UTC).date()
    return day.year - dob.year - ((day.month, day.day) < (dob.month, dob.day))


def is_local(nationality: str | None) -> bool:
    return (nationality or "").strip().lower() in LOCAL_NATIONALITIES


@dataclass
class DetailsInput:
    full_name: str
    date_of_birth: date
    gender: str | None
    phone: str
    email: str | None
    nationality: str
    passport_number: str | None = None


class DetailsError(ValueError):
    """Validation problems, keyed by field, safe to show to the customer."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{k}: {v}" for k, v in errors.items()))
        self.errors = errors


def validate(d: DetailsInput, package: Package | None) -> None:
    errors: dict[str, str] = {}
    if len(d.full_name.strip()) < 2:
        errors["full_name"] = "Please enter your full name as on your ID."
    today = datetime.now(UTC).date()
    if d.date_of_birth >= today or age_on(d.date_of_birth, today) > 120:
        errors["date_of_birth"] = "Please enter a valid date of birth."
    digits = re.sub(r"[^\d]", "", d.phone)
    if not 8 <= len(digits) <= 15:
        errors["phone"] = "Please enter a phone number with country code, e.g. +65 9123 4567."
    if d.email and not _EMAIL.match(d.email.strip()):
        errors["email"] = "Please enter a valid email address."
    if d.gender and d.gender not in GENDERS:
        errors["gender"] = "Please choose female, male or other."
    if package and package.gender and not d.gender:
        errors["gender"] = "This package needs your gender."
    if not d.nationality.strip():
        errors["nationality"] = "Please enter your nationality."
    elif not is_local(d.nationality):
        passport = (d.passport_number or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9]{6,12}", passport):
            errors["passport_number"] = "International patients need a passport number."
    if package and "date_of_birth" not in errors:
        age = age_on(d.date_of_birth, today)
        if package.min_age and age < package.min_age:
            errors["date_of_birth"] = f"{package.name} is for patients aged {package.min_age}+."
        if package.max_age and age > package.max_age:
            errors["date_of_birth"] = f"{package.name} is for patients up to {package.max_age}."
        if package.gender and d.gender and d.gender != package.gender:
            errors["gender"] = f"{package.name} is for {package.gender} patients."
    if errors:
        raise DetailsError(errors)


def apply(user: EndUser, d: DetailsInput) -> None:
    user.name = d.full_name.strip()
    user.date_of_birth = d.date_of_birth
    user.gender = d.gender
    user.phone = re.sub(r"[^\d+]", "", d.phone)
    if d.email:
        user.email = d.email.strip()
    user.nationality = d.nationality.strip()
    user.country = user.country or ("Singapore" if is_local(d.nationality) else None)
    user.passport_number = None if is_local(d.nationality) else (d.passport_number or "").upper()
    user.details_consented_at = datetime.now(UTC)


def complete(user: EndUser) -> bool:
    return bool(
        user.details_consented_at
        and user.name
        and user.date_of_birth
        and user.phone
        and user.nationality
        and (is_local(user.nationality) or user.passport_number)
    )


def summary(user: EndUser) -> dict[str, Any]:
    """Patient details for cards, admin views and appointment snapshots (IDs masked)."""
    return {
        "full_name": user.name,
        "date_of_birth": user.date_of_birth.isoformat() if user.date_of_birth else None,
        "gender": user.gender,
        "phone": user.phone,
        "email": user.email,
        "nationality": user.nationality,
        "passport_number": mask_id(user.passport_number),
        "international": not is_local(user.nationality) if user.nationality else None,
        "saved": complete(user),
    }


def eligible(item: Package | AddOn, user: EndUser) -> bool:
    if item.gender and user.gender and item.gender != user.gender:
        return False
    if user.date_of_birth:
        age = age_on(user.date_of_birth)
        if item.min_age and age < item.min_age:
            return False
        if item.max_age and age > item.max_age:
            return False
    return True


def suggest_add_ons(
    add_ons: list[AddOn], package_id: Any, user: EndUser, chosen: list[str], limit: int = 3
) -> list[dict[str, Any]]:
    """Add-ons that fit the package and the patient, most relevant first, at most ``limit``."""
    fits = [
        a
        for a in add_ons
        if a.is_active
        and a.package_id in (None, package_id)
        and str(a.id) not in chosen
        and eligible(a, user)
    ]
    # Most relevant first: made for this package, then aimed at this patient's age or
    # gender (e.g. a mammogram for a woman over 40), then the rest; cheaper first on ties.
    fits.sort(
        key=lambda a: (
            a.package_id is None,
            not (a.gender or a.min_age or a.max_age),
            a.suggest_reason is None,
            a.price,
        )
    )
    return [
        {
            "id": str(a.id),
            "name": a.name,
            "price": f"{a.currency} {a.price:.2f}",
            "reason": a.suggest_reason or a.description or "",
        }
        for a in fits[:limit]
    ]
