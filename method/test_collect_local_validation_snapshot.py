import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("collect_local_validation_snapshot.py")
SPEC = importlib.util.spec_from_file_location("collector", MODULE_PATH)
collector = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = collector
SPEC.loader.exec_module(collector)


class CollectorTests(unittest.TestCase):
    def write_rows(self, rows):
        handle = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        for row in rows:
            handle.write(json.dumps(row) + "\n")
        handle.close()
        return Path(handle.name)

    def test_claude_auditable_surface(self):
        rows = [
            {"type": "user", "message": {"role": "user", "content": "do it"}, "cwd": "/tmp/work"},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a", "name": "Write", "input": {"file_path": "/tmp/x"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a", "content": "ok"}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "b", "name": "Read", "input": {"file_path": "/tmp/x"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "b", "content": "x"}]}},
        ]
        path = self.write_rows(rows)
        surface, cwd, child = collector.scan_claude(path)
        self.assertTrue(surface.auditable)
        self.assertEqual(surface.readback_receipts, 1)
        self.assertEqual(cwd, "/tmp/work")
        self.assertFalse(child)

    def test_codex_test_receipt(self):
        rows = [
            {"type": "session_meta", "payload": {"cwd": "/tmp/work", "originator": "codex_cli_rs"}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": "do it"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "p", "name": "apply_patch", "input": "*** Begin Patch"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "p", "output": "Done"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "t", "name": "exec_command", "input": {"cmd": "pytest -q"}}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "t", "output": "{\"exit_code\":0}"}},
        ]
        path = self.write_rows(rows)
        surface, cwd, child = collector.scan_codex(path)
        self.assertTrue(surface.auditable)
        self.assertEqual(surface.test_receipts, 1)
        self.assertEqual(cwd, "/tmp/work")
        self.assertFalse(child)

    def test_failed_then_recovered(self):
        rows = [
            {"type": "session_meta", "payload": {"cwd": "/tmp/work"}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": "do it"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "e1", "name": "exec_command", "input": {"cmd": "pytest -q"}}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "e1", "output": "{\"exit_code\":1}"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "e2", "name": "exec_command", "input": {"cmd": "pytest -q"}}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "e2", "output": "{\"exit_code\":0}"}},
        ]
        path = self.write_rows(rows)
        surface, _, _ = collector.scan_codex(path)
        self.assertEqual(surface.tool_errors, 1)
        self.assertEqual(surface.recovered_errors, 1)

    def test_internal_agent_message_is_not_production(self):
        rows = [
            {"type": "session_meta", "payload": {"cwd": "/tmp/work"}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": "coordinate"}},
            {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": "m", "name": "send_message", "input": {"target": "agent"}}},
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": "m", "output": "ok"}},
        ]
        path = self.write_rows(rows)
        surface, _, _ = collector.scan_codex(path)
        self.assertEqual(surface.production_actions, 0)
        self.assertFalse(surface.auditable)


if __name__ == "__main__":
    unittest.main()
