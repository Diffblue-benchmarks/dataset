from collections import OrderedDict
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa

from dataset.util import (
    ResultIter,
    convert_row,
    ensure_strings,
    index_name,
    iter_result_proxy,
    make_sqlite_url,
    normalize_column_key,
    normalize_column_name,
    normalize_table_name,
    pad_chunk_columns,
    safe_url,
)


@pytest.fixture
def sqlite_engine():
    engine = sa.create_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        conn.execute(sa.text("CREATE TABLE t (id INTEGER, name TEXT)"))
        conn.execute(sa.text("INSERT INTO t VALUES (1, 'Alice'), (2, 'Bob')"))
        conn.commit()
    yield engine
    engine.dispose()


# --- convert_row ---


def test_convert_row_returns_ordered_dict(sqlite_engine):
    with sqlite_engine.connect() as conn:
        result = conn.execute(sa.text("SELECT id, name FROM t WHERE id=1"))
        row = result.fetchone()
        out = convert_row(OrderedDict, row)
    assert dict(out) == {"id": 1, "name": "Alice"}


def test_convert_row_custom_factory(sqlite_engine):
    with sqlite_engine.connect() as conn:
        result = conn.execute(sa.text("SELECT id, name FROM t WHERE id=2"))
        row = result.fetchone()
        out = convert_row(dict, row)
    assert out["name"] == "Bob"


# --- iter_result_proxy ---


def test_iter_result_proxy_fetchall(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id FROM t ORDER BY id"))
        rows = list(iter_result_proxy(rp))
    assert len(rows) == 2
    assert rows[0][0] == 1


def test_iter_result_proxy_with_step(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id FROM t ORDER BY id"))
        rows = list(iter_result_proxy(rp, step=1))
    assert len(rows) == 2


def test_iter_result_proxy_empty(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id FROM t WHERE id=999"))
        rows = list(iter_result_proxy(rp))
    assert rows == []


# --- make_sqlite_url ---


def test_make_sqlite_url_simple():
    url = make_sqlite_url("/tmp/test.db")
    assert url == "sqlite:////tmp/test.db"


def test_make_sqlite_url_with_cache():
    url = make_sqlite_url("/tmp/test.db", cache="shared")
    assert "cache=shared" in url
    assert "uri=true" in url


def test_make_sqlite_url_invalid_cache():
    with pytest.raises(AssertionError):
        make_sqlite_url("/tmp/test.db", cache="invalid")


def test_make_sqlite_url_with_timeout():
    url = make_sqlite_url("/tmp/test.db", timeout=30)
    assert "timeout=30" in url


def test_make_sqlite_url_with_mode():
    url = make_sqlite_url("/tmp/test.db", mode="ro")
    assert "mode=ro" in url


def test_make_sqlite_url_invalid_mode():
    with pytest.raises(AssertionError):
        make_sqlite_url("/tmp/test.db", mode="bad")


def test_make_sqlite_url_with_nolock():
    url = make_sqlite_url("/tmp/test.db", nolock=True)
    assert "nolock=1" in url


def test_make_sqlite_url_with_immutable():
    url = make_sqlite_url("/tmp/test.db", immutable=True)
    assert "immutable=1" in url


def test_make_sqlite_url_check_same_thread_false():
    url = make_sqlite_url("/tmp/test.db", check_same_thread=False)
    assert "check_same_thread=false" in url


def test_make_sqlite_url_multiple_params():
    url = make_sqlite_url("/tmp/test.db", cache="private", timeout=5)
    assert "cache=private" in url
    assert "timeout=5" in url
    assert "uri=true" in url


# --- ResultIter ---


def test_result_iter_none_proxy():
    ri = ResultIter(None)
    assert ri.keys == []
    assert list(ri) == []


def test_result_iter_with_proxy(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id, name FROM t ORDER BY id"))
        ri = ResultIter(rp)
        rows = list(ri)
    assert len(rows) == 2
    assert rows[0]["id"] == 1


def test_result_iter_keys(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id, name FROM t ORDER BY id"))
        ri = ResultIter(rp)
        assert "id" in ri.keys
        assert "name" in ri.keys
        list(ri)  # consume


def test_result_iter_iter_returns_self(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id FROM t"))
        ri = ResultIter(rp)
        assert iter(ri) is ri
        list(ri)


def test_result_iter_next_raises_stop_iteration(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id FROM t WHERE id=999"))
        ri = ResultIter(rp)
        with pytest.raises(StopIteration):
            next(ri)


def test_result_iter_close_with_connection(sqlite_engine):
    conn = sqlite_engine.connect()
    rp = conn.execute(sa.text("SELECT id FROM t"))
    ri = ResultIter(rp, connection=conn)
    ri.close()
    assert ri._conn is None


def test_result_iter_close_no_proxy():
    ri = ResultIter(None)
    ri.close()  # should not raise


def test_result_iter_with_step(sqlite_engine):
    with sqlite_engine.connect() as conn:
        rp = conn.execute(sa.text("SELECT id, name FROM t ORDER BY id"))
        ri = ResultIter(rp, step=1)
        rows = list(ri)
    assert len(rows) == 2


def test_result_iter_resource_closed_error():
    mock_rp = MagicMock()
    mock_rp.keys.side_effect = Exception("ResourceClosedError")
    # patch ResourceClosedError specifically
    from sqlalchemy.exc import ResourceClosedError

    mock_rp.keys.side_effect = ResourceClosedError("closed")
    ri = ResultIter(mock_rp)
    assert ri.keys == []
    assert list(ri) == []


# --- ensure_strings ---


def test_ensure_strings_none():
    assert ensure_strings(None) == []


def test_ensure_strings_single_string():
    assert ensure_strings("hello") == ["hello"]


def test_ensure_strings_list():
    assert ensure_strings(["a", "b"]) == ["a", "b"]


def test_ensure_strings_tuple():
    assert ensure_strings(("x", "y")) == ["x", "y"]


# --- normalize_column_name ---


def test_normalize_column_name_valid():
    assert normalize_column_name("age") == "age"


def test_normalize_column_name_strips_whitespace():
    assert normalize_column_name("  name  ") == "name"


def test_normalize_column_name_not_string():
    with pytest.raises(ValueError):
        normalize_column_name(123)  # type: ignore[arg-type]


def test_normalize_column_name_with_dot():
    with pytest.raises(ValueError):
        normalize_column_name("a.b")


def test_normalize_column_name_with_dash():
    with pytest.raises(ValueError):
        normalize_column_name("a-b")


def test_normalize_column_name_empty():
    with pytest.raises(ValueError):
        normalize_column_name("")


def test_normalize_column_name_long():
    long_name = "a" * 100
    result = normalize_column_name(long_name)
    assert len(result.encode("utf-8")) < 64


def test_normalize_column_name_multibyte():
    # multibyte chars: each emoji is 4 bytes; 16 of them = 64 bytes → trimmed
    name = "é" * 40  # each é is 2 bytes, 40 = 80 bytes
    result = normalize_column_name(name)
    assert len(result.encode("utf-8")) < 64


# --- normalize_column_key ---


def test_normalize_column_key_none():
    assert normalize_column_key(None) is None


def test_normalize_column_key_string():
    assert normalize_column_key("myCol") == "MYCOL"


def test_normalize_column_key_with_spaces():
    assert normalize_column_key(" my col ") == "MYCOL"


def test_normalize_column_key_non_string():
    assert normalize_column_key(42) is None  # type: ignore[arg-type]


# --- normalize_table_name ---


def test_normalize_table_name_valid():
    assert normalize_table_name("users") == "users"


def test_normalize_table_name_not_string():
    with pytest.raises(ValueError):
        normalize_table_name(123)  # type: ignore[arg-type]


def test_normalize_table_name_empty():
    with pytest.raises(ValueError):
        normalize_table_name("")


def test_normalize_table_name_strips_and_truncates():
    name = "a" * 100
    result = normalize_table_name(name)
    assert len(result) == 63


# --- safe_url ---


def test_safe_url_no_password():
    url = "sqlite:///mydb.db"
    assert safe_url(url) == url


def test_safe_url_with_password():
    url = "postgresql://user:secret@localhost/db"
    result = safe_url(url)
    assert "secret" not in result
    assert ":*****@" in result


def test_safe_url_preserves_user():
    url = "postgresql://user:pass@localhost/db"
    result = safe_url(url)
    assert "user" in result


# --- index_name ---


def test_index_name_returns_string():
    name = index_name("mytable", ["col1", "col2"])
    assert name.startswith("ix_mytable_")


def test_index_name_deterministic():
    n1 = index_name("t", ["a", "b"])
    n2 = index_name("t", ["a", "b"])
    assert n1 == n2


def test_index_name_different_columns():
    n1 = index_name("t", ["a"])
    n2 = index_name("t", ["b"])
    assert n1 != n2


# --- pad_chunk_columns ---


def test_pad_chunk_columns_fills_missing():
    chunk = [{"a": 1}, {"a": 2, "b": 3}]
    result = pad_chunk_columns(chunk, ["a", "b"])
    assert result[0]["b"] is None
    assert result[1]["b"] == 3


def test_pad_chunk_columns_no_missing():
    chunk = [{"a": 1, "b": 2}]
    result = pad_chunk_columns(chunk, ["a", "b"])
    assert result[0]["a"] == 1


def test_pad_chunk_columns_empty_chunk():
    result = pad_chunk_columns([], ["a", "b"])
    assert result == []
