#!/usr/bin/env python3

import json
import tempfile
import unittest
from pathlib import Path

from build_adjudication_packets import assignments, parse


class PacketTests(unittest.TestCase):
    def test_split_is_exact_and_deterministic(self):
        rows = [
            {"person": "Stratum-B", "session_hash": f"{i:064x}"}
            for i in range(10)
        ]
        split_a, audit_a = assignments(rows)
        split_b, audit_b = assignments(list(reversed(rows)))
        self.assertEqual(split_a, split_b)
        self.assertEqual(audit_a, audit_b)
        self.assertEqual(list(split_a.values()).count("development"), 6)
        self.assertEqual(list(split_a.values()).count("validation"), 2)
        self.assertEqual(list(split_a.values()).count("test"), 2)
        self.assertEqual(len(audit_a), 2)

    def test_private_packet_links_mutation_readback(self):
        rows = [
            {"type": "user", "timestamp": "t1", "message": {"role": "user", "content": "change it"}},
            {"type": "assistant", "timestamp": "t2", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "u1", "name": "Edit", "input": {"file_path": "/private/a", "new_string": "secret"}}]}},
            {"type": "user", "timestamp": "t3", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "u1", "is_error": False, "content": "ok"}]}},
            {"type": "assistant", "timestamp": "t4", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "u2", "name": "Read", "input": {"file_path": "/private/a"}}]}},
            {"type": "user", "timestamp": "t5", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "u2", "is_error": False, "content": "secret"}]}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.jsonl"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            parent = {"session_hash": "b" * 64, "person": "Stratum-A", "domain_private": "x", "source_sha256": "c" * 64}
            packet = parse(path, parent, "development", False)
        results = [event for event in packet["events"] if event["kind"] == "tool_result"]
        self.assertEqual(results[-1]["receipt_class"], "readback")
        self.assertRegex(results[-1]["linked_use_event_hash"], r"^[a-f0-9]{64}$")
        uses = [event for event in packet["events"] if event["kind"] == "tool_use"]
        self.assertEqual(results[-1]["target_scope_hash"], uses[-1]["target_scope_hash"])
        self.assertEqual(uses[0]["target_scope_hash"], uses[-1]["target_scope_hash"])
        self.assertRegex(results[-1]["record_node_hash"], r"^[a-f0-9]{64}$")
        self.assertEqual(len(packet["record_graph"]), len(rows))
        self.assertNotIn("source_path", packet)


if __name__ == "__main__":
    unittest.main()
