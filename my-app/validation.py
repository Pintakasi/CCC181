import re


EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+"
)


def is_valid_email(value):
    if not isinstance(value, str) or len(value) > 255 or not EMAIL_PATTERN.fullmatch(value):
        return False
    local_part = value.partition("@")[0]
    return (
        len(local_part) <= 64
        and ".." not in local_part
        and not local_part.startswith(".")
        and not local_part.endswith(".")
    )


def is_valid_phone(value):
    return (
        isinstance(value, str)
        and len(value) == 11
        and value.startswith("09")
        and value.isascii()
        and value.isdigit()
    )
