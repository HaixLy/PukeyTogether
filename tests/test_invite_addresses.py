"""Invitation discovery and privacy on the actual TCP room transport."""
import asyncio
import json
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from pukey_pvp.native_net import Agent, adapter_addresses, invite_url, parse_invite


class AdapterDiscoveryTests(unittest.TestCase):
    def test_only_keeps_active_unicast_ipv4_addresses(self):
        def entry(address,family=socket.AF_INET,broadcast=None):
            return SimpleNamespace(address=address,family=family,broadcast=broadcast)

        adapters={
            "Ethernet":[entry("192.168.8.2"),entry("169.254.3.4"),entry("0.0.0.0"),
                        entry("192.168.8.255",broadcast="192.168.8.255"),entry("fd00::1",socket.AF_INET6)],
            "Tailscale":[entry("100.84.21.3")],
            "Proxy":[entry("198.18.1.1"),entry("198.19.1.1"),entry("224.1.2.3")],
            "Loopback":[entry("127.0.0.1")],
            "Disconnected":[entry("192.168.9.8")],
        }
        stats={name:SimpleNamespace(isup=name!="Disconnected") for name in adapters}
        psutil=SimpleNamespace(net_if_addrs=lambda:adapters,net_if_stats=lambda:stats)
        with patch.dict(sys.modules,{"psutil":psutil}):
            self.assertEqual(adapter_addresses(),[("Ethernet","192.168.8.2"),("Tailscale","100.84.21.3")])


class InviteSharingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.host=Agent(self.root/"host")
        self.addAsyncCleanup(self.host.leave)

    async def until(self,predicate):
        async with asyncio.timeout(4):
            while not predicate():await asyncio.sleep(.02)

    async def guest_at(self,address):
        guest=Agent(self.root/address)
        self.addAsyncCleanup(guest.leave)
        port=self.host.room["port"]
        await guest.join(invite_url(address,port,self.host._code))
        await self.until(lambda:guest.room is not None)
        return guest

    async def test_classifies_and_refreshes_local_invitations(self):
        adapters=[("Ethernet","192.168.1.3"),("Wi-Fi","192.168.8.2"),("Wi-Fi","192.168.8.2"),
                  ("et_8_pukey","10.126.10.2"),("Tailscale Tunnel","100.84.21.3"),
                  ("Unknown","100.85.21.4"),("Wintun","172.19.4.5"),("Ethernet","8.8.4.1")]
        with (patch("pukey_pvp.native_net.local_address",return_value="192.168.8.2"),
              patch("pukey_pvp.native_net.adapter_addresses",side_effect=[adapters,[]]) as enumerate_adapters):
            await self.host.host(0)
            state=json.loads((self.host.bridge/"native-state.json").read_text(encoding="utf-8"))
            options=state["invite_choices"]
            self.assertEqual([o["label"] for o in options],[
                "局域网 · 192.168.8.2","局域网 · 192.168.1.3","EasyTier · 10.126.10.2","Tailscale · 100.84.21.3"])
            self.assertEqual(state["room"]["invite"],options[0]["invite"])
            self.assertEqual({parse_invite(o["invite"])[1:] for o in options},
                             {(self.host.server.sockets[0].getsockname()[1],self.host._code)})
            self.assertNotIn("invite_choices",state["room"])
            self.assertEqual(self.host.state()["invite_choices"],options)
            enumerate_adapters.assert_called_once()

            self.host._invite_adapters_expire=0
            self.assertEqual(self.host.state()["invite_choices"],[])
            await self.host.leave()
            self.assertNotIn("invite_choices",self.host.state())
            self.assertEqual(self.host._invite_adapters,[])

    async def test_guests_get_only_the_address_their_tcp_connection_reached(self):
        with patch("pukey_pvp.native_net.adapter_addresses",return_value=[("Wi-Fi","192.168.8.2")]):
            await self.host.host(0)
            first=await self.guest_at("127.0.0.1")
            second=await self.guest_at("127.0.0.2")
            for guest,address,other in [(first,"127.0.0.1","127.0.0.2"),(second,"127.0.0.2","127.0.0.1")]:
                self.assertEqual(guest.room["id"],self.host.room["id"])
                self.assertEqual(parse_invite(guest.room["invite"]),(address,self.host.room["port"],self.host._code))
                self.assertNotIn(other,json.dumps(guest.room))
                self.assertNotIn("192.168.8.2",json.dumps(guest.room))
                self.assertNotIn("invite_choices",guest.room)
                self.assertNotIn("invite_choices",guest.state())

    async def test_handoff_drops_old_choices_and_respects_the_new_bind(self):
        with patch("pukey_pvp.native_net.adapter_addresses",return_value=[("Wi-Fi","192.168.8.2")]):
            await self.host.host(0)
            self.assertTrue(self.host.state()["invite_choices"])
            guest=await self.guest_at("127.0.0.1")
            room_id=self.host.room["id"]
            await self.host.transfer(guest.room["member"])
            await self.until(lambda:guest.server is not None)
            self.assertEqual(guest.room["id"],room_id)
            self.assertEqual(guest.server.sockets[0].getsockname()[0],"127.0.0.1")
            self.assertEqual(guest.state()["invite_choices"],[])
            self.assertNotIn("invite_choices",self.host.state())
            self.assertEqual(self.host._invite_adapters,[])
