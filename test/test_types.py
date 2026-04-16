from datetime import date, datetime

import pytest
from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Float, Integer, Unicode, UnicodeText
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeEngine

from dataset.types import Types


def test_types_init_default_json():
    t = Types()
    assert t.json is JSON


def test_types_init_postgres_json():
    t = Types(is_postgres=True)
    assert t.json is JSONB


def test_types_init_non_postgres_json():
    t = Types(is_postgres=False)
    assert t.json is JSON


def test_guess_type_engine_instance():
    t = Types()
    sample = Integer()
    result = t.guess(sample)
    assert result is sample


def test_guess_type_engine_class():
    t = Types()
    result = t.guess(Integer)
    assert isinstance(result, Integer)


def test_guess_bool():
    t = Types()
    assert t.guess(True) is Boolean
    assert t.guess(False) is Boolean


def test_guess_int():
    t = Types()
    assert t.guess(42) is BigInteger


def test_guess_float():
    t = Types()
    assert t.guess(3.14) is Float


def test_guess_datetime():
    t = Types()
    assert t.guess(datetime(2023, 1, 1, 12, 0)) is DateTime


def test_guess_date():
    t = Types()
    assert t.guess(date(2023, 1, 1)) is Date


def test_guess_dict():
    t = Types()
    result = t.guess({"key": "value"})
    assert result is JSON


def test_guess_dict_postgres():
    t = Types(is_postgres=True)
    result = t.guess({"key": "value"})
    assert result is JSONB


def test_guess_string_fallback():
    t = Types()
    assert t.guess("hello") is UnicodeText
    assert t.guess(None) is UnicodeText
    assert t.guess([1, 2, 3]) is UnicodeText
