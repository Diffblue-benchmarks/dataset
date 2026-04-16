import pytest
import dataset
from dataset.chunked import (
    ChunkedInsert,
    ChunkedUpdate,
    InvalidCallbackError,
    _Chunker,
)


@pytest.fixture
def db():
    database = dataset.connect()
    yield database
    for table in database.tables:
        database[table].drop()


@pytest.fixture
def table(db):
    t = db["chunked_test"]
    t.insert({"id": 1, "name": "Alice"})
    return t


# --- _Chunker tests ---


def test_chunker_init_sets_attributes(table):
    chunker = _Chunker(table, chunksize=10, callback=None)
    assert chunker.queue == []
    assert chunker.table is table
    assert chunker.chunksize == 10
    assert chunker.callback is None


def test_chunker_init_with_callback(table):
    def cb(queue):
        pass

    chunker = _Chunker(table, chunksize=5, callback=cb)
    assert chunker.callback is cb


def test_chunker_init_invalid_callback_raises(table):
    with pytest.raises(InvalidCallbackError):
        _Chunker(table, chunksize=5, callback="not_callable")  # type: ignore[arg-type]


def test_chunker_flush_clears_queue(table):
    chunker = _Chunker(table, chunksize=10, callback=None)
    chunker.queue.append({"x": 1})
    chunker.flush()
    assert chunker.queue == []


def test_chunker_queue_add_appends_item(table):
    chunker = _Chunker(table, chunksize=10, callback=None)
    chunker._queue_add({"a": 1})
    assert len(chunker.queue) == 1
    assert chunker.queue[0] == {"a": 1}


def test_chunker_queue_add_flushes_at_chunksize(table):
    chunker = _Chunker(table, chunksize=2, callback=None)
    chunker._queue_add({"a": 1})
    chunker._queue_add({"a": 2})
    # flush called, queue cleared
    assert chunker.queue == []


def test_chunker_context_manager_returns_self(table):
    chunker = _Chunker(table, chunksize=10, callback=None)
    with chunker as c:
        assert c is chunker


def test_chunker_exit_calls_flush(table):
    chunker = _Chunker(table, chunksize=10, callback=None)
    chunker.queue.append({"x": 1})
    with chunker:
        pass
    assert chunker.queue == []


# --- ChunkedInsert tests ---


def test_chunked_insert_init(table):
    ci = ChunkedInsert(table)
    assert ci.fields == set()
    assert ci.chunksize == 1000
    assert ci.callback is None


def test_chunked_insert_single_row(db):
    t = db["ci_single"]
    with ChunkedInsert(t) as ci:
        ci.insert({"name": "Bob", "age": 30})
    rows = list(t.all())
    assert len(rows) == 1
    assert rows[0]["name"] == "Bob"


def test_chunked_insert_multiple_rows(db):
    t = db["ci_multi"]
    with ChunkedInsert(t) as ci:
        for i in range(5):
            ci.insert({"value": i})
    rows = list(t.all())
    assert len(rows) == 5


def test_chunked_insert_flush_normalizes_fields(db):
    t = db["ci_fields"]
    with ChunkedInsert(t) as ci:
        ci.insert({"a": 1, "b": 2})
        ci.insert({"a": 3})
    rows = list(t.all())
    assert len(rows) == 2
    for row in rows:
        assert "b" in row


def test_chunked_insert_callback_called(db):
    t = db["ci_callback"]
    calls = []

    def cb(queue):
        calls.append(list(queue))

    with ChunkedInsert(t, callback=cb) as ci:
        ci.insert({"x": 1})
    assert len(calls) == 1


def test_chunked_insert_chunked_flush(db):
    t = db["ci_chunk"]
    inserted = []

    def cb(queue):
        inserted.extend(queue)

    ci = ChunkedInsert(t, chunksize=2, callback=cb)
    ci.insert({"v": 1})
    ci.insert({"v": 2})
    # chunksize reached, flush triggered
    assert len(inserted) == 2


# --- ChunkedUpdate tests ---


def test_chunked_update_init(table):
    cu = ChunkedUpdate(table, keys=["id"])
    assert cu.keys == ["id"]
    assert cu.chunksize == 1000
    assert cu.callback is None


def test_chunked_update_updates_rows(db):
    t = db["cu_update"]
    t.insert({"id": 1, "val": "old"})
    with ChunkedUpdate(t, keys=["id"]) as cu:
        cu.update({"id": 1, "val": "new"})
    row = t.find_one(id=1)
    assert row is not None
    assert row["val"] == "new"


def test_chunked_update_callback_called(db):
    t = db["cu_callback"]
    t.insert({"id": 1, "val": "x"})
    calls = []

    def cb(queue):
        calls.append(list(queue))

    with ChunkedUpdate(t, keys=["id"], callback=cb) as cu:
        cu.update({"id": 1, "val": "y"})
    assert len(calls) == 1


def test_chunked_update_flush_empty_queue(db):
    t = db["cu_empty"]
    cu = ChunkedUpdate(t, keys=["id"])
    cu.flush()  # should not raise


def test_chunked_update_multiple_rows(db):
    t = db["cu_multi"]
    for i in range(3):
        t.insert({"id": i, "val": "old"})
    with ChunkedUpdate(t, keys=["id"]) as cu:
        for i in range(3):
            cu.update({"id": i, "val": "new"})
    for i in range(3):
        row = t.find_one(id=i)
        assert row is not None
        assert row["val"] == "new"
