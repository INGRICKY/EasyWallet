"""Normalize the supported phone identifiers without modifying stored numbers.

Local eight-digit numbers use Haiti's country code. International numbers
must start with + or 00 (bare 509 is also accepted for Haiti). This is
identifier matching, not proof that a telephone number is owned or verified.
"""
import re


PHONE_SEPARATORS = (" ", "\t", "\u00a0", "\u202f", "-", ".", "(", ")")
_PHONE_TRANSLATION = str.maketrans("", "", "".join(PHONE_SEPARATORS))


def normalize_phone_login(value):
    """Return a canonical international identifier, or None for bad input."""
    if not isinstance(value, str):
        return None
    compact = value.translate(_PHONE_TRANSLATION)
    if re.fullmatch(r"[0-9]{8}", compact):
        return "+509" + compact
    if re.fullmatch(r"509[0-9]{8}", compact):
        return "+" + compact
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    if not re.fullmatch(r"\+[1-9][0-9]{6,14}", compact):
        return None
    if compact.startswith("+509") and len(compact) != 12:
        return None
    return compact


def phone_storage_variants(canonical):
    """Equivalent compact forms that may exist in legacy telephone fields."""
    if not canonical:
        return ()
    variants = [canonical, "00" + canonical[1:]]
    if canonical.startswith("+509"):
        variants.extend((canonical[1:], canonical[4:]))
    return tuple(variants)
