"""
The salon's contacts as people type or paste them (docs/DECISIONS.md § Salon
onboarding, "Salon sheet values"): turned into the form the model stores. The
model's own rules (tenants/phone_numbers.py, tenants/contacts.py) decide
whether the result is valid; the model itself never normalises an account name.

A link is accepted only when it plainly names one profile on the right site.
Anything else is refused, never guessed: a wrong guess would put a link to a
stranger on the salon's site.
"""

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

from tenants import contacts, phone_numbers

# Spaces, dots, brackets and dashes, and the invisible direction marks that a
# number copied from a contact card or a map brings along. Not a line break:
# two lines may be two numbers.
_NUMBER_SEPARATORS = re.compile(
    r"[^\S\n\u2028\u2029]|[.()\-\u2010-\u2015\u2212\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]"
)


class ContactError(ValueError):
    """The text is not such a contact; str() is the message."""


def normalise_number(raw: str) -> str:
    """ "+995 (555) 12-34-56" -> "+995555123456"."""
    try:
        return phone_numbers.normalise_e164(_NUMBER_SEPARATORS.sub("", raw))
    except phone_numbers.PhoneNumberError as error:
        raise ContactError(str(error)) from error


@dataclass(frozen=True)
class _Network:
    validator: RegexValidator
    # Without "www.".
    hosts: frozenset[str]
    # Pages of the site itself that would pass for a name.
    service_pages: frozenset[str]
    message: str
    # Capitals mean the same account, and the model stores lowercase only.
    lowercase: bool = False
    # Further hosts of the site, the whole host.
    more_hosts: re.Pattern[str] | None = None

    def owns(self, host: str) -> bool:
        return host in self.hosts or bool(self.more_hosts and self.more_hosts.fullmatch(host))


_NETWORKS = {
    "telegram": _Network(
        validator=contacts.telegram_validator,
        hosts=frozenset({"t.me", "telegram.me"}),
        service_pages=frozenset(
            {
                "addemoji",
                "addlist",
                "addstickers",
                "addtheme",
                "boost",
                "confirmphone",
                "contact",
                "giftcode",
                "invoice",
                "joinchat",
                "login",
                "proxy",
                "setlanguage",
                "share",
                "socks",
            }
        ),
        message="This is not a Telegram username (5-32 letters, digits or _, starting with a "
        "letter, not ending with _). Enter the name, or a link like https://t.me/name.",
    ),
    "instagram": _Network(
        validator=contacts.instagram_validator,
        hosts=frozenset({"instagram.com", "m.instagram.com"}),
        service_pages=frozenset(
            {
                "about",
                "accounts",
                "direct",
                "explore",
                "legal",
                "p",
                "reel",
                "reels",
                "share",
                "stories",
                "tv",
            }
        ),
        message="This is not an Instagram username (1-30 letters, digits, . or _, no dot at the "
        "start or end and no two dots together). Enter the name, or a link like "
        "https://www.instagram.com/name.",
        lowercase=True,
    ),
    "facebook": _Network(
        validator=contacts.facebook_validator,
        hosts=frozenset({"facebook.com", "m.facebook.com", "web.facebook.com", "fb.com"}),
        # One per language: ka-ge.facebook.com.
        more_hosts=re.compile(r"[a-z]{2}-[a-z]{2}\.facebook\.com"),
        service_pages=frozenset(
            {
                "events",
                "gaming",
                "groups",
                "hashtag",
                "login",
                "marketplace",
                "messages",
                "pages",
                "people",
                "photo",
                "photos",
                "reels",
                "search",
                "share",
                "sharer",
                "stories",
                "videos",
                "watch",
            }
        ),
        message="This is not a Facebook page username or numeric id (5-50 letters, digits or "
        "dots). Enter the name, or a link like https://www.facebook.com/name.",
    ),
}

# Short addresses of the same sites; they do not lead to a profile by its name.
_SHORT_HOSTS = frozenset({"fb.me", "fb.watch", "instagr.am", "m.me", "messenger.com"})
_ALL_HOSTS = _SHORT_HOSTS.union(*(network.hosts for network in _NETWORKS.values()))


def normalise_account(field: str, raw: str) -> str:
    """The account name in ``raw``: a name, "@name" or a link to the profile."""
    network = _NETWORKS[field]
    bare = raw.removeprefix("@")
    name = _name_from_link(raw, network) if _is_link(bare) else bare
    # Facebook's pattern allows dots at the ends: "photo." and even ".....".
    page = name.lower().strip(".")
    if not page or page in network.service_pages or page.endswith(".php"):
        name = ""
    # Only ASCII: lower() turns the Kelvin sign into an ordinary "k".
    if network.lowercase and name.isascii():
        name = name.lower()
    try:
        network.validator(name)
    except ValidationError as error:
        raise ContactError(network.message) from error
    return name


def _is_link(raw: str) -> bool:
    """A bare site ("facebook.com") counts too: it would pass for a dotted name."""
    lowered = raw.lower().rstrip(".")
    return (
        "/" in raw
        or lowered.startswith("www.")
        or any(lowered == host or lowered.endswith(f".{host}") for host in _ALL_HOSTS)
    )


def _name_from_link(raw: str, network: _Network) -> str:
    """The name, or "" when it is not a link to a profile on this site."""
    # urlsplit drops line breaks and tabs and would join the two halves.
    if any(character.isspace() for character in raw):
        return ""
    try:
        link = urlsplit(raw if "://" in raw else f"https://{raw}")
        host = link.hostname or ""
    except ValueError:
        return ""
    if link.scheme not in ("http", "https") or "@" in link.netloc:
        return ""
    if not network.owns(host.removeprefix("www.")):
        return ""
    path = link.path.strip("/")
    if path == "profile.php" and network is _NETWORKS["facebook"]:
        # A Facebook page without a username: only its number names it. An
        # Instagram name may be all digits, so there it would name a stranger.
        ids = parse_qs(link.query).get("id", [])
        return ids[0] if len(ids) == 1 and ids[0].isdigit() else ""
    return path
