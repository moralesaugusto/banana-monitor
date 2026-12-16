"""A readable name to offer for a device that is still listed under its IP address."""

import re

# Page titles that say nothing about which device this is.
_GENERIC_TITLE = re.compile(
    r"^(\d{3}\b.*|.*\b(not found|forbidden|unauthorized|bad request|default page|it works|error)\b.*|"
    r"welcome to nginx.*|log ?in|sign ?in|index|home|welcome|dashboard|document|untitled|loading.*|"
    r"redirect.*|web ?(ui|interface|server))[\s.!]*$",
    re.IGNORECASE,
)
_COMPANY_WORDS = re.compile(
    r"[\s,]+(systems?|software|technolog(y|ies)|server|solutions?|electronics?|international|"
    r"communications?|corp(oration)?|inc|co|company|ltd|limited|llc|gmbh|ag|bv|sa)\b.*$",
    re.IGNORECASE,
)


def suggest_name(titles: list[str], vendor: str | None, role: str, ip: str, taken: set[str]) -> str | None:
    """The page title the device serves, else its maker and role. Host names are not considered here: a
    device that has one is already named after it. The last part of the address keeps names apart."""
    suffix = re.split(r"[.:]", ip)[-1]
    for title in titles:
        title = " ".join(title.split())[:60]
        if title and not _GENERIC_TITLE.match(title):
            return title if title.lower() not in taken else f"{title} {suffix}"
    if vendor:
        kind = "device" if role == "Unclassified" else role
        return f"{_COMPANY_WORDS.sub('', vendor)} {kind} {suffix}"
    return None
