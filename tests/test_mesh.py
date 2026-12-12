"""Check bridge policies with no external network, account, or game."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pukey_pvp import mesh
from pukey_pvp.native_net import Agent, receive, frame

INVITE = f"pukey+mesh://1/{'a' * 48}/38172/ABCDEF0123456789"


class MeshTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.agent = Agent(self.folder)
        self.addAsyncCleanup(self.agent.leave)

    def test_invitation_cannot_change_local_peer_policy(self):
        self.assertEqual(mesh.parse_mesh(INVITE)[1:], (38172, "ABCDEF0123456789"))
        for invalid in (INVITE.replace("38172", "65536"), INVITE + "?peer=evil",
                        INVITE.replace("/1/", "/2/"), INVITE.replace("a" * 48, "../x"),
                        INVITE + "\n", INVITE.replace("38172", "0022")):
            with self.assertRaises(ValueError):
                mesh.parse_mesh(invalid)
        path = self.folder / "mesh.json"
        self.assertEqual(mesh.settings(self.folder)[1], ())
        for config in ({"peers":[]}, {"peers":["file:///foo"]}, {"peers":["tcp://host:42/path"]},
                       {"cloud":["udp://remote:0"]}, {"peers":["--listener"]},
                       {"cloud":["tcp://node:11010"], "peers":["tcp://node:11010"]}):
            path.write_text(json.dumps(config))
            with self.assertRaises(ValueError):
                mesh.settings(self.folder)

    async def test_cancel_pending_room_closes_listener_and_never_publishes_a_loopback_invite(self):
        started = asyncio.Event()
        async def slow_start(*_):
            started.set()
            await asyncio.Event().wait()
        with patch.object(mesh.Mesh, "start", slow_start):
            await self.agent.command({"type":"host_mesh"})
            await asyncio.wait_for(started.wait(), 2)
            listener = self.agent.server
            self.assertTrue(listener.is_serving())
            self.assertIsNone(self.agent.state()["room"])
            await self.agent.command({"type":"leave"})
            self.assertFalse(listener.is_serving())
            self.assertIsNone(self.agent.mesh_task)
            self.assertNotIn("mesh_status", self.agent.state())

    async def test_unavailable_tools_leave_lan_usable(self):
        with patch.object(mesh, "ensure_tools", side_effect=ValueError("unavailable")):
            await self.agent.command({"type":"host_mesh"})
            await self.agent.mesh_task
            self.assertEqual(self.agent.error, "unavailable")
            self.assertIsNone(self.agent.server)
            self.assertIsNone(self.agent.mesh)
            await self.agent.host(0, "127.0.0.1")
            self.assertEqual(self.agent.room["phase"], "lobby")

    async def test_rejected_join_does_not_retry_in_background(self):
        async def reject(reader, writer):
            await receive(reader)
            writer.write(frame({"type": "error", "error": "房间已满"}))
            await writer.drain()
            writer.close()
        server = await asyncio.start_server(reject, "127.0.0.1", 0)
        self.addCleanup(server.close)
        port = server.sockets[0].getsockname()[1]
        async def start(session):
            session.primary = AsyncMock(forward=port)
        with patch.object(mesh.Mesh, "start", start):
            await self.agent.join(INVITE)
            await self.agent.mesh_task
            primary = self.agent.mesh.primary
            await asyncio.wait_for(self.agent.join_task, 2)
            self.assertEqual(self.agent.error, "房间已满")
            self.assertIsNone(self.agent.mesh)
            primary.close.assert_awaited_once()

    async def test_wrong_recovery_ack_does_not_replace_valid_backup(self):
        async def wrong_room(reader, writer):
            await receive(reader)
            writer.write(frame({"type":"path_ready","room_id":"other","member":1}))
            await writer.drain()
            writer.close()
        server = await asyncio.start_server(wrong_room, "127.0.0.1", 0)
        self.addCleanup(server.close)
        self.agent.room = {"id":"current", "member":1}
        self.agent.mesh = mesh.Mesh(self.folder, INVITE)
        self.agent.mesh.using_backup = True
        self.agent.mesh.primary = AsyncMock(forward=server.sockets[0].getsockname()[1])
        self.assertIsNone(await self.agent.return_to_primary({"type":"join"}))
        self.assertTrue(self.agent.mesh.using_backup)
        self.assertEqual(self.agent.room["id"], "current")
