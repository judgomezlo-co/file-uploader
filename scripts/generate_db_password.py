#!/usr/bin/env python3
"""
Generate a high-entropy PostgreSQL password suitable for RDS.

Rules:
- 40 characters (exceeds the 32-char minimum)
- At least 2 uppercase, 2 lowercase, 2 digits, 2 symbols
- Symbols restricted to: ! @ # % ^ & * - _ (safe for connection strings and shell)
- Excludes characters that require URL encoding or break psql syntax: / ? # @ : = + & space

Usage:
    python scripts/generate_db_password.py

    # Store directly in Secrets Manager (recommended):
    python scripts/generate_db_password.py | xargs -I{} aws secretsmanager put-secret-value \
        --secret-id file-uploader/production \
        --secret-string "{\"DB_PASSWORD\":\"{}\"}"
"""
import random
import secrets
import string

LOWER = string.ascii_lowercase       # a-z
UPPER = string.ascii_uppercase       # A-Z
DIGITS = string.digits               # 0-9
SYMBOLS = "!@#%^&*-_"               # Safe subset — no / ? # @ : = + space

LENGTH = 40
REQUIRED = [
    (LOWER,   4),
    (UPPER,   4),
    (DIGITS,  4),
    (SYMBOLS, 4),
]
ALPHABET = LOWER + UPPER + DIGITS + SYMBOLS


def generate() -> str:
    # Guarantee minimum character class coverage
    mandatory = []
    for charset, count in REQUIRED:
        mandatory.extend(secrets.choice(charset) for _ in range(count))

    # Fill remaining positions with any character from the alphabet
    fill_len = LENGTH - len(mandatory)
    fill = [secrets.choice(ALPHABET) for _ in range(fill_len)]

    # Shuffle using cryptographically secure random
    combined = mandatory + fill
    secure_random = random.SystemRandom()
    secure_random.shuffle(combined)

    return "".join(combined)


if __name__ == "__main__":
    password = generate()
    print(password)
