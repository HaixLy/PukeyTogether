import contextlib
import io
import os
from pathlib import Path
import signal
import socket
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import Relay


class RelayTests(unittest.TestCase):
    def test_no_args_needs_no_tools(self):
        with mock.patch.object(Relay, "find_core") as find, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(Relay.main([]), 0)
        find.assert_not_called()
        self.assertIn("--serve", out.getvalue())

    def test_invalid_or_implicit_start_never_resolves_tools(self):
        cases = (
            ["--ser"], ["--port", "38173"], ["--serve", "--bind", "localhost"],
            ["--serve", "--bind", "::"], ["--serve", "--bind", "tcp://127.0.0.1:38173"],
            ["--serve", "--bind", "224.0.0.1"], ["--serve", "--port", "80"],
            ["--serve", "--port", "65536"], ["--serve", "--rpc-port", "0"],
            ["--serve", "--rpc-port", "38173"], ["--serve", "--rate-kib", "8"],
            ["--serve", "--rate-kib", "1048577"],
        )
        with mock.patch.object(Relay, "find_core") as find, contextlib.redirect_stderr(io.StringIO()):
            for args in cases:
                with self.subTest(args=args), self.assertRaises(SystemExit) as raised:
                    Relay.main(args)
                self.assertEqual(raised.exception.code, 2)
        find.assert_not_called()

    def test_child_settings_ignore_parent_easytier_configuration(self):
        inherited = {"ET_LISTENERS": "tcp://127.0.0.1:9999", "ET_NETWORK_SECRET": "private-fixture-secret",
                     "ET_FOREIGN_RELAY_BPS_LIMIT": "42", "ET_CONFIG_FILE": "test-never-read.toml"}
        with (mock.patch.dict(os.environ, inherited),
              mock.patch.object(Relay, "find_core", return_value=Path("easytier-core")),
              mock.patch.object(Relay, "check_version") as check,
              mock.patch.object(Relay, "run_core", return_value=0) as launch,
              contextlib.redirect_stdout(io.StringIO()) as out):
            self.assertEqual(Relay.main(["--serve"]), 0)
        # The running child gets just its own disposable local-network secret.
        command, env = launch.call_args.args
        self.assertEqual(set(k for k in env if k.upper().startswith("ET_")), {"ET_NETWORK_SECRET"})
        self.assertNotEqual(env["ET_NETWORK_SECRET"], inherited["ET_NETWORK_SECRET"])
        self.assertNotIn(env["ET_NETWORK_SECRET"], out.getvalue())
        self.assertNotIn(env["ET_NETWORK_SECRET"], command)
        version_env = check.call_args.args[1]
        self.assertFalse(any(k.upper().startswith("ET_") for k in version_env))

    def test_interrupt_stops_child_and_releases_loopback_listener(self):
        # There is no dependency on a package download or on an installed EasyTier.
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            address = reservation.getsockname()

        code = (
            "import socket,sys,time\n"
            "with socket.socket() as s:\n"
            " s.bind(('127.0.0.1', int(sys.argv[1])))\n"
            " s.listen()\n"
            " time.sleep(20)\n"
        )
        listening = threading.Event()
        done = threading.Event()

        def interrupt_when_listening():
            deadline = time.monotonic() + 5
            while not done.is_set() and time.monotonic() < deadline:
                try:
                    with socket.create_connection(address, timeout=0.1):
                        listening.set()
                    break
                except OSError:
                    done.wait(0.05)
            if not done.is_set():
                signal.raise_signal(signal.SIGINT)

        # Run the launcher on the main thread and request a Ctrl+C from the probe.
        probe = threading.Timer(0.2, interrupt_when_listening)
        probe.start()
        try:
            self.assertEqual(Relay.run_core([sys.executable, "-c", code, str(address[1])], os.environ.copy()), 0)
        finally:
            done.set()
            probe.join()
        self.assertTrue(listening.is_set(), "child never bound the loopback port")
        with self.assertRaises(OSError), socket.create_connection(address, timeout=0.1):
            pass


if __name__ == "__main__":
    unittest.main()
