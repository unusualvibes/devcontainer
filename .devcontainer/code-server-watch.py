"""Watch the existing Coder-managed editor. Never terminate a running editor."""
import fcntl
import http.client
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import time

SERVER = Path("/tmp/code-server/bin/code-server")
STATE = Path.home() / ".local/state/code-server-watch"
PORT = 13337
LOG = logging.getLogger("watch")


def probe():
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=4)
    try:
        conn.request("GET", "/healthz")
        return "healthy" if conn.getresponse().status == 200 else "error"
    except ConnectionRefusedError:
        return "refused"
    except (OSError, http.client.HTTPException):
        return "error"
    finally:
        conn.close()


def inspect_editor(proc=Path("/proc"), server=SERVER):
    """Return the original launch arguments and largest editor Node RSS."""
    root = server.resolve().parent.parent
    args = None
    peak = 0
    for pid in proc.glob("[0-9]*"):
        try:
            if pid.stat().st_uid != os.getuid():
                continue
            argv = (pid / "cmdline").read_bytes().decode(errors="surrogateescape").strip("\0").split("\0")
            if len(argv) < 2 or argv[0] != str(root / "lib/node"):
                continue
            if argv[1] == str(root):
                # Exclude short-lived extension management commands.
                if not any(arg.split("=")[-1].split(":")[-1] == str(PORT) for arg in argv[2:]):
                    continue
                args = argv[2:]
            elif argv[1] not in (str(root / "out/node/entry"), str(root / "out/node/entry.js")):
                continue
            for line in (pid / "status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    peak = max(peak, int(line.split()[1]) // 1024)
        except OSError:
            continue  # Process exited during inspection.
    return args, peak


class Watch:
    def __init__(self):
        self.args = None
        self.failures = 0
        self.retry_at = 0
        self.backoff = 60
        self.sample_at = 0
        self.child = None

    def tick(self, now, status, args, rss):
        if self.child is not None and self.child.poll() is not None:
            LOG.warning("Editor exited with status %s", self.child.returncode)
            self.child = None
        if status == "healthy":
            if args is not None:
                self.args = args
            self.failures = 0
            if now >= self.retry_at:
                self.backoff = 60
        else:
            self.failures = self.failures + 1 if status == "refused" else 0
        if now >= self.sample_at:
            LOG.log(logging.WARNING if rss >= 3584 else logging.INFO,
                    "health=%s largest_editor_rss_mib=%d armed=%s", status, rss, self.args is not None)
            self.sample_at = now + 60
        if (self.args is None or self.failures < 3 or now < self.retry_at
                or args is not None or rss or self.child is not None):
            return
        self.retry_at = now + self.backoff
        self.backoff = min(900, self.backoff * 2)
        LOG.warning("Editor exited and port refused three probes. Restarting")
        env = os.environ.copy()
        for key in ("VSCODE_IPC_HOOK_CLI", "CODE_SERVER_PARENT_PID", "NODE_EXEC_PATH"):
            env.pop(key, None)
        with (STATE / "editor.log").open("ab") as out:
            self.child = subprocess.Popen([str(SERVER), *self.args], cwd="/workspaces",
                                          env=env, stdin=subprocess.DEVNULL,
                                          stdout=out, stderr=subprocess.STDOUT,
                                          start_new_session=True)


def main():
    os.umask(0o077)
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        handler = RotatingFileHandler(STATE / "monitor.log", maxBytes=1048576, backupCount=3)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOG.setLevel(logging.INFO)
        LOG.addHandler(handler)
        watch = Watch()
        while True:
            try:
                if SERVER.is_file():
                    watch.tick(time.monotonic(), probe(), *inspect_editor())
            except OSError:
                LOG.exception("Monitor operation failed")
            time.sleep(10)


if __name__ == "__main__":
    main()
