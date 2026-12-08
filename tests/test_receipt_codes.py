import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

import receipt_codes as codes


@pytest.mark.parametrize("number", [1, 123, 999])
@pytest.mark.parametrize("year", [0, 6, 9])
@pytest.mark.parametrize("random_value", [0, 42, codes.RANDOM_LIMIT - 1])
def test_round_trip(number, year, random_value):
    code = codes.encode_receipt_code(number, year, random_value)
    assert len(code) == 8
    assert set(code) <= set(codes.ALPHABET)
    assert codes.decode_receipt_code(code) == (number, year, random_value)


def test_normalization():
    assert codes.normalize_receipt_code("  7komix4b  ") == "7K0M1X4B"
    assert codes.normalize_receipt_code("ß1234567") == ""
    with pytest.raises(ValueError):
        codes.decode_receipt_code("00000000")


def test_collision_and_limit(client, database, monkeypatch):
    path, query = database
    old_code = codes.encode_receipt_code(1, 6, 0)
    query("INSERT INTO digital_receipts VALUES (?, 'Tidigare tillfälle', '2016-01-01', '2016-01-01', 'ref', 100)", (old_code,))
    draws = iter([0, 1, 2])
    monkeypatch.setattr(codes.secrets, "randbelow", lambda limit: next(draws))
    with sqlite3.connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        new_code = codes.allocate_receipt_code(conn)
        assert new_code != old_code
        assert codes.decode_receipt_code(new_code) == (1, 6, 1)
        conn.execute("UPDATE receipt_number_sequence SET last_number = 998")
        assert codes.decode_receipt_code(codes.allocate_receipt_code(conn))[:2] == (999, 6)
        with pytest.raises(ValueError, match="999"):
            codes.allocate_receipt_code(conn)


def test_concurrent_allocations(client, database):
    path, query = database

    def allocate(_):
        with sqlite3.connect(path, timeout=30) as conn:
            conn.execute("BEGIN IMMEDIATE")
            return codes.decode_receipt_code(codes.allocate_receipt_code(conn))[0]

    with ThreadPoolExecutor(max_workers=4) as executor:
        assert sorted(executor.map(allocate, range(12))) == list(range(1, 13))
    assert query("SELECT last_number FROM receipt_number_sequence") == [(12,)]
