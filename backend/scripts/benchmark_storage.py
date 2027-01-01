"""Benchmark indexed queries and the complete local memory retrieval path."""

from contextlib import closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, time

from app.core.access import SessionStore
from app.infrastructure.storage.retrieval import index_point, search_points


def measure(operation, samples=200):
    times = []
    for _ in range(samples):
        started = perf_counter()
        operation()
        times.append((perf_counter() - started) * 1000)
    return median(times), sorted(times)[int(samples * .95) - 1]


def benchmark(size, path):
    store = SessionStore(f"sqlite:///{path}")
    _, (owner, _), _ = store.rotate(None, False)
    store.configure_memory(owner, True, 1)
    stamp = int(time() * 1000)
    with closing(store.connect()) as db, db:
        turn = db.execute("INSERT INTO chat_turn(owner,created,prompt,result) VALUES(?,?,?,?)",
                          (owner, stamp, "Synthetic benchmark", "{}")).lastrowid
        for i in range(size):
            value = f"Orchard record {i}" if i else "Heliotrope calibration value"
            point = db.execute("""INSERT INTO memory_point(owner,kind,value,normalized,topic,turn,updated)
                                  VALUES(?,?,?,?,?,?,?)""",
                               (owner, "technical", value, value.casefold(), "", turn, stamp)).lastrowid
            index_point(db, owner, point, value)
    with closing(store.connect()) as db:
        assert search_points(db, owner, {"heliotrope"})
        assert store.retrieve_memory(owner, "heliotrope").stored_points == size
        index = measure(lambda: search_points(db, owner, {"heliotrope"}))
        broad = measure(lambda: search_points(db, owner, {"orchard"}))
        total = measure(lambda: store.retrieve_memory(owner, "heliotrope"))
    print(f"{size:>5}: index {index[0]:.3f}/{index[1]:.3f} ms; "
          f"common term {broad[0]:.3f}/{broad[1]:.3f} ms; full {total[0]:.3f}/{total[1]:.3f} ms")


if __name__ == "__main__":
    print("median/p95 across 200 warm reads per case; no inference")
    with TemporaryDirectory() as directory:
        for count in (100, 1000, 10000):
            benchmark(count, Path(directory) / f"storage-{count}.sqlite3")
