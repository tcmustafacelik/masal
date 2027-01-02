"""Çevrimdışı süre ölçümü regresyonu."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bot import desk_time as timing


def test_window():
    for i in range(31):
        timing.record("window", i / 1000)
    timing.record("window", -1)
    assert timing.snapshot()["window"][:4] == [30, 16, 30, 30]


def test_call():
    error = ValueError("test")

    @timing.timed("calls")
    def run(value):
        if value is None:
            raise error
        return value

    obj = object()
    assert run(obj) is obj
    try:
        run(None)
    except ValueError as caught:
        assert caught is error
    else:
        raise AssertionError("Hata yutuldu")
    assert timing.snapshot()["calls"][3] == 2


if __name__ == "__main__":
    test_window()
    test_call()
