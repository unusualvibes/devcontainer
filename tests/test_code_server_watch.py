import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / ".devcontainer/code-server-watch.py"
spec = importlib.util.spec_from_file_location("watch", path)
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)
ARGS = ["--bind-addr", "127.0.0.1:13337", "/workspaces"]


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.state = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(watch, "STATE", self.state))
        self.start = self.enterContext(patch.object(watch.subprocess, "Popen"))
        self.start.return_value.poll.return_value = None
        self.monitor = watch.Watch()

    def test_detect_wrapper_and_child(self):
        server = self.state / "bin/code-server"
        node = str(self.state / "lib/node")
        for pid, argv in enumerate([[node, str(self.state), *ARGS],
                                    [node, str(self.state / "out/node/entry")],
                                    [node, str(self.state), "--list-extensions"]]):
            p = self.state / str(pid)
            p.mkdir()
            (p / "cmdline").write_bytes(("\0".join(argv) + "\0").encode())
            (p / "status").write_text(f"VmRSS: {(pid+1)*1024} kB")
        self.assertEqual(watch.inspect_editor(self.state, server), (ARGS, 2))

    def test_no_takeover_or_duplicate(self):
        for i in range(5):
            self.monitor.tick(i, "refused", None, 0)
        self.monitor.tick(6, "healthy", ARGS, 75)
        for i in range(7, 12):
            self.monitor.tick(i, "refused", ARGS, 75)
        self.monitor.tick(12, "error", None, 0)
        self.start.assert_not_called()

    @patch.dict(watch.os.environ, VSCODE_IPC_HOOK_CLI="stale")
    def test_restart_and_backoff(self):
        self.monitor.tick(0, "healthy", ARGS, 75)
        for i in (10, 20):
            self.monitor.tick(i, "refused", None, 0)
        self.start.assert_not_called()
        self.monitor.tick(30, "refused", None, 0)
        self.start.assert_called_once()
        self.assertEqual(self.start.call_args.args[0], [str(watch.SERVER), *ARGS])
        self.assertNotIn("VSCODE_IPC_HOOK_CLI", self.start.call_args.kwargs["env"])
        self.start.return_value.poll.return_value = 1
        self.start.return_value.returncode = 1
        self.monitor.tick(40, "refused", None, 0)
        self.start.assert_called_once()
        self.monitor.tick(90, "refused", None, 0)
        self.assertEqual(self.start.call_count, 2)

    def test_memory_warning(self):
        with self.assertLogs(watch.LOG, "WARNING") as logs:
            self.monitor.tick(0, "healthy", ARGS, 3600)
        self.assertIn("largest_editor_rss_mib=3600", logs.output[0])
        self.start.assert_not_called()
