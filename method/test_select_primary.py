#!/usr/bin/env python3

import unittest

from select_primary_episodes import select


def row(parent, episode, receipt, end):
    return {
        "parent_session_hash": parent,
        "episode_hash": episode,
        "receipt_events": [] if receipt is None else [{"receipt_class": receipt}],
        "event_index_end": end,
        "split": "development",
        "person": "Stratum-A",
    }


class SelectionTests(unittest.TestCase):
    def test_receipt_strength_precedes_recency(self):
        selected = select([row("p", "a", "test", 2), row("p", "b", "readback", 10)])
        self.assertEqual(selected[0]["episode_hash"], "a")

    def test_recency_breaks_equal_receipt_tie(self):
        selected = select([row("p", "a", "verifier", 2), row("p", "b", "verifier", 10)])
        self.assertEqual(selected[0]["episode_hash"], "b")

    def test_one_per_parent(self):
        selected = select([row("p1", "a", "test", 2), row("p1", "b", "test", 3), row("p2", "c", "build", 1)])
        self.assertEqual(len(selected), 2)


if __name__ == "__main__":
    unittest.main()
