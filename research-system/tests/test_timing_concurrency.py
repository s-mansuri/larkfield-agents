from coordinator import timing


def test_concurrency_is_measured_even_when_waves_are_separated():
    # two waves of two overlapping subagents, with a long coordinator gap between the waves
    runs = {"a": {"start": 0, "end": 10}, "b": {"start": 1, "end": 9},
            "c": {"start": 100, "end": 110}, "d": {"start": 102, "end": 108}}
    t = timing({"runs": runs})
    assert t["overlap_factor"] < 1          # the old metric says "not parallel"
    assert t["peak_concurrent"] == 2 and t["overlapped_s"] == 14.0


def test_sequential_runs_show_no_concurrency():
    runs = {"a": {"start": 0, "end": 10}, "b": {"start": 10, "end": 20}}
    t = timing({"runs": runs})
    assert t["peak_concurrent"] == 1 and t["overlapped_s"] == 0.0
