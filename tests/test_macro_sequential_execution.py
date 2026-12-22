"""Sequential macro processing must preserve every input and avoid executor setup."""
from unittest.mock import patch
import pytest
from gradeforge.cv.pipeline import _macro_jobs


@pytest.mark.parametrize("enabled,count", [("0", 0), ("0", 1), ("0", 12), ("1", 0), ("1", 1)])
def test_sequential_macro_jobs_preserve_order_without_executor(monkeypatch, enabled, count):
    monkeypatch.setenv("GRADEFORGE_PARALLEL_MACROS", enabled)
    calls = []
    def inspect(index):
        calls.append(index)
        return (index, {"index": index}, b"original")
    with patch("concurrent.futures.ThreadPoolExecutor", side_effect=AssertionError("Unexpected executor")):
        results = list(_macro_jobs([b"original"] * count, inspect))
    assert calls == list(range(count))
    assert results == [(i, {"index": i}, b"original") for i in range(count)]
