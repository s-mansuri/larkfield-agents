"""SLA arithmetic for batch submission (Task 4.5, lesson 6.10).

The SLA clock starts when a document ARRIVES, not when it is submitted. A document
that lands just after a submission waits a whole interval before it is even sent,
then the batch may take its full 24 hours. So the worst case is

    interval + max_batch_hours + margin_hours  <=  sla_hours

With a 30-hour SLA and 24-hour batches, the interval can be at most 6 hours, and
that leaves no time to collect results or fix a failure. The exam guide's own
example uses 4-hour windows for exactly this case: 2 hours of margin.
"""

from datetime import datetime, timedelta

MAX_BATCH_HOURS = 24


def max_interval(sla_hours, max_batch_hours=MAX_BATCH_HOURS, margin_hours=0):
    slack = sla_hours - max_batch_hours - margin_hours
    if slack <= 0:
        raise ValueError(
            f"a {sla_hours} h SLA cannot be guaranteed with {max_batch_hours} h batches "
            f"and {margin_hours} h margin: use the synchronous API"
        )
    return slack


def worst_case_hours(interval_hours, max_batch_hours=MAX_BATCH_HOURS, margin_hours=0, resubmit_batches=0):
    """Arrival -> result, worst case. Each failure resubmitted AS A BATCH adds another 24 h."""
    return interval_hours + max_batch_hours * (1 + resubmit_batches) + margin_hours


def submission_times(start, interval_hours, count):
    return [start + timedelta(hours=interval_hours * k) for k in range(count)]


if __name__ == "__main__":
    print("30 h SLA, no margin  ->", max_interval(30), "h ceiling")
    print("30 h SLA, 2 h margin ->", max_interval(30, margin_hours=2), "h (the exam guide's 4-hour windows)")
    print("worst case at 4 h windows, failures resubmitted as a second batch:",
          worst_case_hours(4, margin_hours=2, resubmit_batches=1), "h > 30 h: retry failures synchronously")
    for t in submission_times(datetime(2026, 10, 12, 2, 0), 4, 6):
        print("submit", t.strftime("%H:%M"), "UTC")
