"""Unit tests for dataset/table.py targeting uncovered lines."""

import warnings

import pytest

import dataset
from dataset.util import DatasetError, QueryError


@pytest.fixture
def db():
    """In-memory SQLite database for testing."""
    _db = dataset.connect("sqlite://")
    yield _db
    _db.close()


@pytest.fixture
def table(db):
    """A table pre-populated with some rows."""
    t = db["weather"]
    t.insert({"city": "Berlin", "temp": 20, "country": "Germany"})
    t.insert({"city": "Paris", "temp": 22, "country": "France"})
    t.insert({"city": "Rome", "temp": 28, "country": "Italy"})
    return t


# ---------------------------------------------------------------------------
# __init__
# ---------------------------------------------------------------------------


def test_init_defaults(db):
    t = db["test_init"]
    assert t.name == "test_init"
    assert t._primary_id == "id"
    assert t._primary_increment is True


def test_init_custom_primary_id(db):
    t = db.get_table("custom_pk", primary_id="pk")
    assert t._primary_id == "pk"


def test_init_primary_id_false(db):
    t = db.get_table("no_pk", primary_id=False)
    assert t._primary_id is False


def test_init_custom_primary_type(db):
    t = db.get_table("str_pk", primary_id="slug", primary_type=db.types.text)
    assert t._primary_type == db.types.text
    assert t._primary_increment is False


def test_init_primary_increment_explicit(db):
    t = db.get_table("inc_pk", primary_increment=False)
    assert t._primary_increment is False


# ---------------------------------------------------------------------------
# exists
# ---------------------------------------------------------------------------


def test_exists_false_for_new_table(db):
    t = db["nonexistent_xyz"]
    assert t.exists is False


def test_exists_true_after_insert(db):
    t = db["exists_test"]
    t.insert({"val": 1})
    assert t.exists is True


def test_exists_uses_cached_table(db):
    t = db["exists_cache"]
    t.insert({"val": 1})
    # Access table property to cache _table
    _ = t.table
    assert t.exists is True


# ---------------------------------------------------------------------------
# table property
# ---------------------------------------------------------------------------


def test_table_property_raises_for_nonexistent(db):
    t = db.load_table("no_such_table")
    with pytest.raises(DatasetError):
        _ = t.table


def test_table_property_creates_with_auto_create(db):
    t = db.create_table("auto_created")
    sqla_table = t.table
    assert sqla_table is not None
    assert sqla_table.name == "auto_created"


def test_table_property_returns_same_object(db, table):
    t1 = table.table
    t2 = table.table
    assert t1 is t2


# ---------------------------------------------------------------------------
# _column_keys
# ---------------------------------------------------------------------------


def test_column_keys_empty_for_nonexistent(db):
    t = db["nonexistent_keys"]
    assert t._column_keys == {}


def test_column_keys_populated_after_insert(db):
    t = db["col_keys"]
    t.insert({"alpha": 1, "beta": "x"})
    keys = t._column_keys
    assert "alpha" in keys.values()
    assert "beta" in keys.values()


def test_column_keys_cached(db):
    t = db["col_cached"]
    t.insert({"x": 1})
    k1 = t._column_keys
    k2 = t._column_keys
    assert k1 is k2


# ---------------------------------------------------------------------------
# columns
# ---------------------------------------------------------------------------


def test_columns_returns_list(db, table):
    cols = table.columns
    assert isinstance(cols, list)
    assert "city" in cols
    assert "temp" in cols


def test_columns_empty_for_nonexistent(db):
    t = db["no_cols_table"]
    assert t.columns == []


# ---------------------------------------------------------------------------
# has_column
# ---------------------------------------------------------------------------


def test_has_column_true(db, table):
    assert table.has_column("city") is True


def test_has_column_false(db, table):
    assert table.has_column("nonexistent") is False


def test_has_column_none(db, table):
    assert table.has_column(None) is False


def test_has_column_case_insensitive(db, table):
    assert table.has_column("CITY") is True


# ---------------------------------------------------------------------------
# _get_column_name
# ---------------------------------------------------------------------------


def test_get_column_name_existing(db, table):
    name = table._get_column_name("city")
    assert name == "city"


def test_get_column_name_case_insensitive(db, table):
    name = table._get_column_name("CITY")
    assert name == "city"


def test_get_column_name_nonexistent_returns_input(db, table):
    name = table._get_column_name("nonexistent_col")
    assert name == "nonexistent_col"


# ---------------------------------------------------------------------------
# insert
# ---------------------------------------------------------------------------


def test_insert_returns_primary_key(db):
    t = db["insert_test"]
    pk = t.insert({"name": "Alice"})
    assert pk == 1


def test_insert_increments_pk(db):
    t = db["insert_inc"]
    pk1 = t.insert({"name": "A"})
    pk2 = t.insert({"name": "B"})
    assert pk2 > pk1


def test_insert_row_stored(db):
    t = db["insert_stored"]
    t.insert({"name": "Test", "value": 42})
    row = t.find_one(name="Test")
    assert row is not None
    assert row["value"] == 42


# ---------------------------------------------------------------------------
# insert_ignore
# ---------------------------------------------------------------------------


def test_insert_ignore_inserts_new(db):
    t = db["insert_ign"]
    result = t.insert_ignore({"id": 1, "name": "Alice"}, ["id"])
    assert result is not False


def test_insert_ignore_skips_existing(db):
    t = db["insert_ign2"]
    t.insert_ignore({"id": 1, "name": "Alice"}, ["id"])
    result = t.insert_ignore({"id": 1, "name": "Bob"}, ["id"])
    assert result is False
    assert t.count() == 1


# ---------------------------------------------------------------------------
# insert_many
# ---------------------------------------------------------------------------


def test_insert_many_basic(db):
    t = db["insert_many_t"]
    rows = [{"name": f"user{i}", "score": i} for i in range(10)]
    t.insert_many(rows)
    assert t.count() == 10


def test_insert_many_chunk_size(db):
    t = db["insert_many_chunk"]
    rows = [{"val": i} for i in range(25)]
    t.insert_many(rows, chunk_size=10)
    assert t.count() == 25


def test_insert_many_empty(db):
    t = db["insert_many_empty"]
    t.insert_many([])
    assert t.count() == 0


def test_insert_many_varying_columns(db):
    t = db["insert_many_vary"]
    rows = [{"a": 1}, {"a": 2, "b": 3}]
    t.insert_many(rows)
    assert t.count() == 2


# ---------------------------------------------------------------------------
# update
# ---------------------------------------------------------------------------


def test_update_row(db, table):
    table.update({"city": "Berlin", "temp": 99}, ["city"])
    row = table.find_one(city="Berlin")
    assert row["temp"] == 99


def test_update_no_match_returns_zero(db, table):
    result = table.update({"city": "Unknown", "temp": 0}, ["city"])
    assert result == 0


def test_update_return_count(db, table):
    result = table.update({"city": "Berlin", "temp": 1}, ["city"], return_count=True)
    assert result == 1


def test_update_empty_row(db, table):
    result = table.update({"city": "Berlin"}, ["city"])
    assert result is not None


# ---------------------------------------------------------------------------
# update_many
# ---------------------------------------------------------------------------


def test_update_many_basic(db):
    t = db["update_many_t"]
    t.insert_many([{"id": i, "val": i} for i in range(1, 6)])
    updates = [{"id": i, "val": i * 10} for i in range(1, 6)]
    t.update_many(updates, ["id"])
    row = t.find_one(id=1)
    assert row["val"] == 10


def test_update_many_chunk_size(db):
    t = db["update_many_chunk"]
    t.insert_many([{"id": i, "val": i} for i in range(1, 26)])
    updates = [{"id": i, "val": 99} for i in range(1, 26)]
    t.update_many(updates, ["id"], chunk_size=10)
    assert t.count(val=99) == 25


# ---------------------------------------------------------------------------
# upsert
# ---------------------------------------------------------------------------


def test_upsert_insert(db):
    t = db["upsert_t"]
    result = t.upsert({"id": 1, "name": "Alice"}, ["id"])
    assert result is not False


def test_upsert_update(db):
    t = db["upsert_upd"]
    t.insert({"id": 1, "name": "Alice"})
    result = t.upsert({"id": 1, "name": "Bob"}, ["id"])
    assert result is True
    row = t.find_one(id=1)
    assert row["name"] == "Bob"


def test_upsert_count(db):
    t = db["upsert_cnt"]
    t.upsert({"id": 1, "val": "a"}, ["id"])
    t.upsert({"id": 1, "val": "b"}, ["id"])
    assert t.count() == 1


# ---------------------------------------------------------------------------
# upsert_many
# ---------------------------------------------------------------------------


def test_upsert_many_basic(db):
    t = db["upsert_many_t"]
    rows = [{"id": i, "val": i} for i in range(5)]
    t.upsert_many(rows, ["id"])
    assert t.count() == 5
    rows_updated = [{"id": i, "val": i * 2} for i in range(5)]
    t.upsert_many(rows_updated, ["id"])
    assert t.count() == 5
    assert t.find_one(id=2)["val"] == 4


# ---------------------------------------------------------------------------
# delete
# ---------------------------------------------------------------------------


def test_delete_with_filter(db, table):
    result = table.delete(city="Berlin")
    assert result is True
    assert table.find_one(city="Berlin") is None


def test_delete_all(db, table):
    table.delete()
    assert table.count() == 0


def test_delete_nonexistent_table(db):
    t = db["no_delete_table"]
    result = t.delete(city="X")
    assert result is False


def test_delete_no_match(db, table):
    result = table.delete(city="NoSuchCity")
    assert result is False


# ---------------------------------------------------------------------------
# _reflect_table
# ---------------------------------------------------------------------------


def test_reflect_table_loads_existing(db):
    t = db["reflect_test"]
    t.insert({"val": 1})
    t._table = None
    t._columns = None
    t._reflect_table()
    assert t._table is not None


def test_reflect_table_sets_none_for_missing(db):
    t = db.load_table("reflect_missing")
    t._reflect_table()
    assert t._table is None


# ---------------------------------------------------------------------------
# _threading_warn
# ---------------------------------------------------------------------------


def test_threading_warn_no_warning_single_thread(db):
    t = db["thread_warn_t"]
    t.insert({"v": 1})
    # In single thread, no RuntimeWarning should be issued
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        t._threading_warn()
        runtime_warns = [x for x in w if issubclass(x.category, RuntimeWarning)]
        assert len(runtime_warns) == 0


# ---------------------------------------------------------------------------
# _sync_table
# ---------------------------------------------------------------------------


def test_sync_table_creates_table(db):
    t = db.create_table("sync_create")
    t._sync_table(())
    assert t._table is not None


def test_sync_table_raises_if_not_auto_create(db):
    t = db.load_table("sync_no_create")
    with pytest.raises(DatasetError):
        t._sync_table(())


# ---------------------------------------------------------------------------
# _sync_columns
# ---------------------------------------------------------------------------


def test_sync_columns_creates_missing_columns(db):
    t = db["sync_cols"]
    t.insert({"a": 1})
    row = t._sync_columns({"a": 2, "b": "new"}, ensure=True)
    assert "b" in row


def test_sync_columns_drops_missing_when_ensure_false(db):
    t = db["sync_cols_drop"]
    t.insert({"a": 1})
    row = t._sync_columns({"a": 2, "b": "extra"}, ensure=False)
    assert "b" not in row
    assert "a" in row


# ---------------------------------------------------------------------------
# _check_ensure
# ---------------------------------------------------------------------------


def test_check_ensure_none_uses_db_default(db):
    t = db["check_ens"]
    assert t._check_ensure(None) == db.ensure_schema


def test_check_ensure_true(db):
    t = db["check_ens2"]
    assert t._check_ensure(True) is True


def test_check_ensure_false(db):
    t = db["check_ens3"]
    assert t._check_ensure(False) is False


# ---------------------------------------------------------------------------
# _generate_clause
# ---------------------------------------------------------------------------


def test_generate_clause_like(db, table):
    rows = list(table.find(city={"like": "Ber%"}))
    assert len(rows) == 1
    assert rows[0]["city"] == "Berlin"


def test_generate_clause_ilike(db, table):
    rows = list(table.find(city={"ilike": "ber%"}))
    assert len(rows) >= 1


def test_generate_clause_notlike(db, table):
    rows = list(table.find(city={"notlike": "Ber%"}))
    assert all(r["city"] != "Berlin" for r in rows)


def test_generate_clause_notilike(db, table):
    rows = list(table.find(city={"notilike": "ber%"}))
    assert all(r["city"].lower() != "berlin" for r in rows)


def test_generate_clause_gt(db, table):
    rows = list(table.find(temp={"gt": 21}))
    assert all(r["temp"] > 21 for r in rows)


def test_generate_clause_lt(db, table):
    rows = list(table.find(temp={"lt": 25}))
    assert all(r["temp"] < 25 for r in rows)


def test_generate_clause_gte(db, table):
    rows = list(table.find(temp={"gte": 22}))
    assert all(r["temp"] >= 22 for r in rows)


def test_generate_clause_lte(db, table):
    rows = list(table.find(temp={"lte": 22}))
    assert all(r["temp"] <= 22 for r in rows)


def test_generate_clause_eq(db, table):
    rows = list(table.find(temp={"=": 20}))
    assert all(r["temp"] == 20 for r in rows)


def test_generate_clause_eq_is(db, table):
    rows = list(table.find(temp={"is": 20}))
    assert all(r["temp"] == 20 for r in rows)


def test_generate_clause_neq(db, table):
    rows = list(table.find(temp={"!=": 20}))
    assert all(r["temp"] != 20 for r in rows)


def test_generate_clause_not(db, table):
    rows = list(table.find(temp={"not": 20}))
    assert all(r["temp"] != 20 for r in rows)


def test_generate_clause_in(db, table):
    rows = list(table.find(city={"in": ["Berlin", "Paris"]}))
    assert len(rows) == 2


def test_generate_clause_in_invalid_type(db, table):
    with pytest.raises(QueryError):
        list(table.find(city={"in": "Berlin"}))


def test_generate_clause_notin(db, table):
    rows = list(table.find(city={"notin": ["Berlin", "Paris"]}))
    assert len(rows) == 1


def test_generate_clause_notin_invalid_type(db, table):
    with pytest.raises(QueryError):
        list(table.find(city={"notin": "Berlin"}))


def test_generate_clause_between(db, table):
    rows = list(table.find(temp={"between": [20, 25]}))
    assert all(20 <= r["temp"] <= 25 for r in rows)


def test_generate_clause_between_invalid(db, table):
    with pytest.raises(QueryError):
        list(table.find(temp={"between": [20]}))


def test_generate_clause_startswith(db, table):
    rows = list(table.find(city={"startswith": "Ber"}))
    assert all(r["city"].startswith("Ber") for r in rows)


def test_generate_clause_startswith_invalid(db, table):
    with pytest.raises(QueryError):
        list(table.find(city={"startswith": 123}))


def test_generate_clause_endswith(db, table):
    rows = list(table.find(city={"endswith": "lin"}))
    assert all(r["city"].endswith("lin") for r in rows)


def test_generate_clause_endswith_invalid(db, table):
    with pytest.raises(QueryError):
        list(table.find(city={"endswith": 999}))


def test_generate_clause_unknown_op_returns_false_clause(db, table):
    rows = list(table.find(city={"unknown_op": "Berlin"}))
    assert len(rows) == 0


# ---------------------------------------------------------------------------
# _args_to_clause
# ---------------------------------------------------------------------------


def test_args_to_clause_nonexistent_column(db, table):
    rows = list(table.find(nonexistent_col="value"))
    assert len(rows) == 0


def test_args_to_clause_list_value(db, table):
    rows = list(table.find(city=["Berlin", "Paris"]))
    assert len(rows) == 2


def test_args_to_clause_dict_value(db, table):
    rows = list(table.find(temp={"gt": 20}))
    assert len(rows) >= 1


def test_args_to_clause_simple_equality(db, table):
    rows = list(table.find(city="Berlin"))
    assert len(rows) == 1


# ---------------------------------------------------------------------------
# _args_to_order_by
# ---------------------------------------------------------------------------


def test_args_to_order_by_asc(db, table):
    rows = list(table.find(order_by="temp"))
    temps = [r["temp"] for r in rows]
    assert temps == sorted(temps)


def test_args_to_order_by_desc(db, table):
    rows = list(table.find(order_by="-temp"))
    temps = [r["temp"] for r in rows]
    assert temps == sorted(temps, reverse=True)


def test_args_to_order_by_multiple(db, table):
    rows = list(table.find(order_by=["country", "-temp"]))
    assert len(rows) == 3


def test_args_to_order_by_invalid_column_ignored(db, table):
    rows = list(table.find(order_by="nonexistent_column"))
    assert len(rows) == 3


# ---------------------------------------------------------------------------
# _keys_to_args
# ---------------------------------------------------------------------------


def test_keys_to_args(db, table):
    row = {"city": "Berlin", "temp": 20, "country": "Germany"}
    args, rest = table._keys_to_args(row, ["city"])
    assert args == {"city": "Berlin"}
    assert "city" not in rest
    assert rest["temp"] == 20


# ---------------------------------------------------------------------------
# create_column
# ---------------------------------------------------------------------------


def test_create_column_new(db):
    t = db["create_col"]
    t.insert({"name": "test"})
    t.create_column("created_at", db.types.datetime)
    assert t.has_column("created_at")


def test_create_column_existing_no_error(db):
    t = db["create_col_exist"]
    t.insert({"name": "test"})
    t.create_column("name", db.types.text)
    assert t.has_column("name")


# ---------------------------------------------------------------------------
# create_column_by_example
# ---------------------------------------------------------------------------


def test_create_column_by_example_int(db):
    t = db["col_by_ex"]
    t.insert({"x": 1})
    t.create_column_by_example("score", 42)
    assert t.has_column("score")


def test_create_column_by_example_str(db):
    t = db["col_by_ex2"]
    t.insert({"x": 1})
    t.create_column_by_example("label", "hello")
    assert t.has_column("label")


# ---------------------------------------------------------------------------
# drop_column
# ---------------------------------------------------------------------------


def test_drop_column_sqlite_raises(db):
    t = db["drop_col_t"]
    t.insert({"a": 1, "b": 2})
    with pytest.raises(RuntimeError, match="SQLite does not support dropping columns"):
        t.drop_column("b")


def test_drop_column_no_engine(db):
    """Raises RuntimeError when engine is None (line 629)."""
    t = db["drop_col_no_eng"]
    t.insert({"a": 1, "b": 2})
    db.engine = None
    with pytest.raises(RuntimeError, match="Cannot drop columns when no engine is available"):
        t.drop_column("b")


def test_drop_column_nonexistent_column_returns_early(db, mocker):
    """When column does not exist, drop_column logs and returns without error (lines 632-636)."""
    t = db["drop_col_ne"]
    t.insert({"a": 1})
    mocker.patch.object(db.engine.dialect, "name", new="postgresql")
    # "z" column doesn't exist — should return silently
    t.drop_column("z")


def test_drop_column_table_not_exists_returns_early(db, mocker):
    """When table does not exist, drop_column logs and returns without error (lines 632-636)."""
    t = db["drop_col_notbl"]
    mocker.patch.object(db.engine.dialect, "name", new="postgresql")
    # table doesn't exist — should return silently
    t.drop_column("some_col")


def test_drop_column_success(db, mocker):
    """drop_column on non-SQLite calls op.drop_column, _reflect_table, _auto_commit (lines 638-641)."""
    from unittest.mock import PropertyMock

    t = db["drop_col_pg"]
    t.insert({"a": 1, "b": 2})
    assert t.has_column("b")

    mocker.patch.object(db.engine.dialect, "name", new="postgresql")
    mock_op = mocker.MagicMock()
    mocker.patch.object(type(db), "op", new_callable=PropertyMock, return_value=mock_op)
    mocker.patch.object(t, "_reflect_table")
    mocker.patch.object(db, "_auto_commit")

    t.drop_column("b")

    mock_op.drop_column.assert_called_once()
    t._reflect_table.assert_called_once()
    db._auto_commit.assert_called_once()


# ---------------------------------------------------------------------------
# drop
# ---------------------------------------------------------------------------


def test_drop_table(db):
    t = db["drop_test"]
    t.insert({"val": 1})
    assert t.exists
    t.drop()
    assert not t.exists


def test_drop_nonexistent_table(db):
    t = db["drop_nonexistent"]
    t.drop()  # Should not raise


# ---------------------------------------------------------------------------
# has_index
# ---------------------------------------------------------------------------


def test_has_index_false_for_nonexistent(db):
    t = db["has_idx_none"]
    assert t.has_index(["col"]) is False


def test_has_index_primary_key(db):
    t = db["has_idx_pk"]
    t.insert({"val": 1})
    assert t.has_index(["id"]) is True


def test_has_index_after_create(db):
    t = db["has_idx_created"]
    t.insert({"city": "A", "country": "X"})
    t.create_index(["city"])
    assert t.has_index(["city"]) is True


def test_has_index_nonexistent_column(db):
    t = db["has_idx_col"]
    t.insert({"a": 1})
    assert t.has_index(["nonexistent"]) is False


# ---------------------------------------------------------------------------
# create_index
# ---------------------------------------------------------------------------


def test_create_index_basic(db):
    t = db["create_idx"]
    t.insert({"name": "Alice", "age": 30})
    t.create_index(["name"])
    assert t.has_index(["name"])


def test_create_index_multi_column(db):
    t = db["create_idx2"]
    t.insert({"name": "Alice", "city": "Berlin"})
    t.create_index(["name", "city"])
    assert t.has_index(["name", "city"])


def test_create_index_idempotent(db):
    t = db["create_idx3"]
    t.insert({"val": 1})
    t.create_index(["val"])
    t.create_index(["val"])  # Should not raise


def test_create_index_nonexistent_table_raises(db):
    t = db.load_table("create_idx_missing")
    with pytest.raises(DatasetError):
        t.create_index(["col"])


def test_create_index_nonexistent_column_skips(db):
    t = db["create_idx_col"]
    t.insert({"a": 1})
    t.create_index(["nonexistent"])
    assert not t.has_index(["nonexistent"])


# ---------------------------------------------------------------------------
# find
# ---------------------------------------------------------------------------


def test_find_all(db, table):
    rows = list(table.find())
    assert len(rows) == 3


def test_find_with_filter(db, table):
    rows = list(table.find(city="Berlin"))
    assert len(rows) == 1


def test_find_with_limit(db, table):
    rows = list(table.find(_limit=2))
    assert len(rows) == 2


def test_find_with_offset(db, table):
    all_rows = list(table.find(order_by="id"))
    offset_rows = list(table.find(order_by="id", _offset=1))
    assert len(offset_rows) == len(all_rows) - 1


def test_find_nonexistent_table(db):
    t = db["find_noexist"]
    rows = list(t.find())
    assert rows == []


def test_find_order_by(db, table):
    rows = list(table.find(order_by="temp"))
    temps = [r["temp"] for r in rows]
    assert temps == sorted(temps)


def test_find_step_none(db, table):
    rows = list(table.find(_step=None))
    assert len(rows) == 3


def test_find_step_zero(db, table):
    rows = list(table.find(_step=0))
    assert len(rows) == 3


# ---------------------------------------------------------------------------
# find_one
# ---------------------------------------------------------------------------


def test_find_one_existing(db, table):
    row = table.find_one(city="Berlin")
    assert row is not None
    assert row["city"] == "Berlin"


def test_find_one_nonexistent_returns_none(db, table):
    row = table.find_one(city="NoSuchCity")
    assert row is None


def test_find_one_empty_table(db):
    t = db["find_one_empty"]
    row = t.find_one()
    assert row is None


# ---------------------------------------------------------------------------
# count
# ---------------------------------------------------------------------------


def test_count_all(db, table):
    assert table.count() == 3


def test_count_with_filter(db, table):
    assert table.count(city="Berlin") == 1


def test_count_nonexistent_table(db):
    t = db["count_noexist"]
    assert t.count() == 0


def test_count_with_clause(db, table):
    assert table.count(temp={"gte": 22}) == 2


# ---------------------------------------------------------------------------
# __len__
# ---------------------------------------------------------------------------


def test_len_empty(db):
    t = db["len_empty"]
    assert len(t) == 0


def test_len_with_rows(db, table):
    assert len(table) == 3


# ---------------------------------------------------------------------------
# distinct
# ---------------------------------------------------------------------------


def test_distinct_single_column(db, table):
    rows = list(table.distinct("country"))
    assert len(rows) == 3


def test_distinct_with_filter(db):
    t = db["distinct_filter"]
    t.insert_many([
        {"country": "DE", "city": "Berlin"},
        {"country": "DE", "city": "Munich"},
        {"country": "FR", "city": "Paris"},
    ])
    rows = list(t.distinct("country", country="DE"))
    assert len(rows) == 1


def test_distinct_nonexistent_table(db):
    t = db["distinct_noexist"]
    rows = list(t.distinct("col"))
    assert rows == []


def test_distinct_invalid_column_raises(db, table):
    with pytest.raises(DatasetError):
        list(table.distinct("nonexistent_col"))


def test_distinct_no_columns_returns_empty(db, table):
    rows = list(table.distinct())
    assert rows == []


def test_distinct_multiple_columns(db, table):
    rows = list(table.distinct("city", "country"))
    assert len(rows) == 3


def test_distinct_with_limit(db, table):
    rows = list(table.distinct("city", _limit=2))
    assert len(rows) == 2


# ---------------------------------------------------------------------------
# __iter__
# ---------------------------------------------------------------------------


def test_iter_returns_all_rows(db, table):
    rows = list(table)
    assert len(rows) == 3


def test_iter_empty_table(db):
    t = db["iter_empty"]
    rows = list(t)
    assert rows == []


# ---------------------------------------------------------------------------
# __repr__
# ---------------------------------------------------------------------------


def test_repr(db, table):
    r = repr(table)
    assert "Table" in r
    assert "weather" in r
