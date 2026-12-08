"""Eight-character receipt codes, independent of payment and post numbers."""

import re
import secrets

ALPHABET = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_LENGTH = 8
NUMBER_LIMIT = 999
# Use 10,000 payload values (year digit * 1000 + receipt number).
# Each valid payload has 178,579,390 possible random values (~27.4 bits).
RANDOM_LIMIT = len(ALPHABET) ** CODE_LENGTH // 10000
CODE_PATTERN = re.compile("[" + ALPHABET + "]{8}")


def encode_receipt_code(number, year_digit, random_value):
    if not 1 <= number <= NUMBER_LIMIT or not 0 <= year_digit <= 9:
        raise ValueError("Ogiltigt kvittonummer eller årtal.")
    if not 0 <= random_value < RANDOM_LIMIT:
        raise ValueError("Ogiltig slumpdel.")
    value = random_value * 10000 + year_digit * 1000 + number
    characters = []
    for _ in range(CODE_LENGTH):
        value, remainder = divmod(value, len(ALPHABET))
        characters.append(ALPHABET[remainder])
    return "".join(reversed(characters))


def normalize_receipt_code(value):
    value = value.strip()
    if not value.isascii():
        return ""
    return value.upper().translate(str.maketrans("OI", "01"))


def decode_receipt_code(code):
    if not CODE_PATTERN.fullmatch(code):
        raise ValueError("Ogiltig kvittokod.")
    value = 0
    for character in code:
        value = value * len(ALPHABET) + ALPHABET.index(character)
    random_value, payload = divmod(value, 10000)
    year_digit, number = divmod(payload, 1000)
    if not number or random_value >= RANDOM_LIMIT:
        raise ValueError("Ogiltig kvittokod.")
    return number, year_digit, random_value


def allocate_receipt_code(conn):
    """Allocate within the caller's immediate transaction; never reuse an issued number."""
    row = conn.execute("SELECT year FROM auction_info LIMIT 1").fetchone()
    year = str(row[0]) if row else ""
    if not re.fullmatch(r"[0-9]{4}", year):
        raise ValueError("Auktionstillfället saknar giltigt årtal.")
    updated = conn.execute(
        "UPDATE receipt_number_sequence SET last_number = last_number + 1 "
        "WHERE id = 1 AND last_number < ?", (NUMBER_LIMIT,),
    )
    if updated.rowcount != 1:
        raise ValueError("Alla 999 kvittonummer för tillfället är förbrukade.")
    number = conn.execute(
        "SELECT last_number FROM receipt_number_sequence WHERE id = 1"
    ).fetchone()[0]
    for _ in range(128):
        code = encode_receipt_code(number, int(year[-1]), secrets.randbelow(RANDOM_LIMIT))
        exists = conn.execute(
            """SELECT 1 FROM digital_receipts WHERE receipt_code = ?
               UNION ALL SELECT 1 FROM pending_receipts WHERE receipt_code = ?""",
            (code, code),
        ).fetchone()
        if not exists:
            return code
    raise ValueError("Kunde inte skapa en unik kvittokod. Försök igen.")
