import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from finance_workbench.journal import Journal
from finance_workbench.numeric import WorkbenchError


REQUEST = {"tool": "write_artifact", "arguments": {"artifact_id": "memo", "format": "markdown", "content": "A durable test memo"}}


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.path = Path(self.tmp.name) / "runs.sqlite"
        self.j = Journal(self.path)
        self.j.create("run1")

    def tearDown(self):
        self.j.close()
        self.tmp.cleanup()

    def test_restart_and_idempotent_retry(self):
        result = self.j.call("run1", "call1", REQUEST)
        self.j.close()
        self.j = Journal(self.path)
        self.assertEqual(result, self.j.call("run1", "call1", REQUEST))
        state = self.j.snapshot("run1")
        self.assertEqual(state["calls"], 1)
        self.assertEqual(state["state"]["artifacts"]["memo"]["content"], "A durable test memo")

    def test_reject_divergent_retry_and_run_overwrite(self):
        self.j.call("run1", "call1", REQUEST)
        with self.assertRaises(WorkbenchError): self.j.call("run1", "call1", {"tool": "list_workspace", "arguments": {}})
        with self.assertRaises(WorkbenchError): self.j.create("run1")
        self.assertEqual(self.j.snapshot("run1")["calls"], 1)

    def test_write_failure_no_ack_and_no_partial_state(self):
        self.j.db.execute("CREATE TRIGGER prevent_checkpoint BEFORE UPDATE ON runs BEGIN SELECT RAISE(ABORT,'injected disk write failure'); END")
        with self.assertRaises(sqlite3.DatabaseError): self.j.call("run1", "call1", REQUEST)
        self.assertEqual(self.j.snapshot("run1")["calls"], 0)
        self.assertEqual(self.j.snapshot("run1")["state"]["artifacts"], {})
        self.j.db.execute("DROP TRIGGER prevent_checkpoint")
        self.assertTrue(self.j.call("run1", "call1", REQUEST)["ok"])

    def test_corrupted_archive_is_rejected(self):
        self.j.call("run1", "call1", REQUEST)
        self.j.db.execute("UPDATE events SET payload='{}' WHERE run_id='run1'")
        with self.assertRaises(WorkbenchError): self.j.snapshot("run1")

    def test_corrupted_checkpoint_is_rejected(self):
        self.j.db.execute("UPDATE runs SET checkpoint='{}' WHERE run_id='run1'")
        with self.assertRaises(WorkbenchError): self.j.snapshot("run1")

    def test_two_connections_share_latest_state(self):
        second = Journal(self.path)
        try:
            self.j.call("run1", "call1", REQUEST)
            r = second.call("run1", "call2", {"tool": "list_workspace", "arguments": {}})
            self.assertEqual(r["result"]["artifacts"][0]["artifact_id"], "memo")
            self.assertEqual(self.j.snapshot("run1")["calls"], 2)
        finally:
            second.close()

    def test_failed_tool_result_is_durable(self):
        r = self.j.call("run1", "call1", {"tool": "unknown", "arguments": {}})
        self.assertFalse(r["ok"])
        self.assertEqual(r, self.j.call("run1", "call1", {"tool": "unknown", "arguments": {}}))
        self.assertEqual(self.j.snapshot("run1")["calls"], 1)

    def test_process_crash_after_ack_keeps_committed_run(self):
        code = """import os,sys
from finance_workbench.journal import Journal
j=Journal(sys.argv[1])
r=j.call('run1','call1',{'tool':'write_artifact','arguments':{'artifact_id':'memo','format':'markdown','content':'before process exit'}})
assert r['ok']
os._exit(17)
"""
        run = subprocess.run([sys.executable, "-c", code, str(self.path)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 17, run.stderr)
        self.assertEqual(self.j.snapshot("run1")["state"]["artifacts"]["memo"]["content"], "before process exit")


if __name__ == "__main__":
    unittest.main()
