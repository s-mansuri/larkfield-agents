"""Nightly CSV export of the day's orders for the finance team."""

import csv


def export_orders(rows, path):
    handle = open(path, "w", newline="")
    writer = csv.writer(handle)
    writer.writerow(["id", "status", "total_fils"])
    for row in rows:
        writer.writerow([row["id"], row["status"], row["total_fils"]])
    return path
