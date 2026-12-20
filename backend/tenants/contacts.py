"""
The salon's contact account names (docs/DECISIONS.md § "Salon look",
"Contact fields on `Salon`"). Each pattern is defined once here and used by
both the field's RegexValidator and its DB check, so the two can't drift.

The patterns are written for both Python `re` and PostgreSQL regular
expressions: `\\A` and `\\Z` anchor the whole value in both (Python's `$`
would also match before a trailing newline), and the Instagram length is a
lookahead, which both support. The length limits live only here: the columns
are wider (see Salon), so an over-long value reaches the named check instead
of the varchar limit.

Stays free of model imports: tenants.models imports this module. The D4 link
builders go here too, as pure functions of the stored values.
"""

from django.core.validators import RegexValidator

# 5-32 characters of A-Z a-z 0-9 _, starting with a letter, not ending with _.
TELEGRAM_PATTERN = r"\A[A-Za-z][A-Za-z0-9_]{3,30}[A-Za-z0-9]\Z"

# 1-30 characters of a-z 0-9 . _ (lowercase only), no leading, trailing or
# double dot.
INSTAGRAM_PATTERN = r"\A(?=.{1,30}\Z)[a-z0-9_]+(\.[a-z0-9_]+)*\Z"

# A page username or a numeric page id: 5-50 characters of A-Z a-z 0-9 .
FACEBOOK_PATTERN = r"\A[A-Za-z0-9.]{5,50}\Z"

telegram_validator = RegexValidator(
    TELEGRAM_PATTERN,
    "Enter a Telegram username only (5-32 letters, digits or _, starting with a "
    "letter, not ending with _), without @ or a link.",
)
instagram_validator = RegexValidator(
    INSTAGRAM_PATTERN,
    "Enter an Instagram username only (1-30 lowercase letters, digits, . or _, "
    "no dot at the start or end and no two dots together), without @ or a link.",
)
facebook_validator = RegexValidator(
    FACEBOOK_PATTERN,
    "Enter a Facebook page username or numeric id only (5-50 letters, digits "
    "or dots), without @ or a link.",
)
