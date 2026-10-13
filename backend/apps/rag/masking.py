"""Masks personal identifiers in a lawyer's own case documents before the
text is sent to a model provider (product.md §10).

Applied to UYAP-synced documents only. Public court decisions and
legislation are sent as published.

What is masked: Turkish identity numbers, IBANs, phone numbers and e-mail
addresses — identifiers with a recognisable shape. What is NOT masked:
names, addresses and anything else that needs language understanding to
find. A party's name still reaches the provider. Closing that gap needs
named-entity recognition and is not done here; do not describe this as
anonymisation.
"""

import re

_RULES = (
    (re.compile(r'\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b', re.IGNORECASE), '[IBAN]'),
    (re.compile(r'\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b'), '[E-POSTA]'),
    (re.compile(r'(?<!\d)(?:\+90|0090|0)?[\s(]*5\d{2}[\s)]*[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)'), '[TELEFON]'),
    (re.compile(r'(?<!\d)[1-9]\d{10}(?!\d)'), '[TC KİMLİK NO]'),
)


def mask_identifiers(text: str) -> str:
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text
