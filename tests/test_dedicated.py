import asyncio
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from pukey_pvp.dedicated import Dedicated
from pukey_pvp.direct import endpoint_for
from pukey_pvp.native_net import Agent


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.server=Dedicated(self.base/"srv","酒杯",capacity=3,grace=1)
        self.port=await self.server.listen("127.0.0.1",0)
        self.addr=f"127.0.0.1:{self.port}"
        self.task=asyncio.create_task(self.server.serve())
        self.clients=[Agent(self.base/str(i)) for i in range(4)]
        self.a,self.b,self.c,self.d=self.clients

    async def asyncTearDown(self):
        for client in self.clients:
            await client.leave()
        self.task.cancel()
        try:await self.task
        except asyncio.CancelledError:pass

    async def wait(self,condition):
        async with asyncio.timeout(5):
            while not condition():await asyncio.sleep(.025)

    async def join(self,*clients):
        for c in clients:
            await c.join(self.addr,"酒杯")
            await self.wait(lambda:c.room)

    async def start(self):
        await self.join(self.a,self.b,self.c)
        for k,phase in [("ready","initializing"),("initialized","playing")]:
            for client in (self.a,self.b):await client.command(dict(type=k))
            await self.wait(lambda:all(c.room["phase"]==phase for c in self.clients[:3]))

    def test_addresses(self):
        for addr in ["[::1]:443","192.168.1.2:38172","test.example.com:25565"]:
            self.assertEqual(endpoint_for(addr)[3],addr)
        for addr in ["example","a:b","example:99999","http://example:80","user@localhost:55","localhost:12/path"]:
            with self.assertRaises(ValueError):endpoint_for(addr)

    async def test_password_full_and_pin(self):
        await self.a.join(self.addr,"bad")
        await self.wait(lambda:"密码错误" in self.a.error and self.a.join_task.done())
        self.assertFalse(self.server.links)
        await self.join(self.a,self.b,self.c)
        await self.d.join(self.addr,"酒杯")
        await self.wait(lambda:"房间已满" in self.d.error)
        self.assertNotIn("酒杯",str(self.a.state()))
        await self.a.leave()
        pin=next((self.a.bridge/"servers").glob("*.sha256"))
        self.assertEqual(pin.read_text(),self.server.fingerprint)
        pin.write_text("0"*64)
        await self.a.join(self.addr,"酒杯")
        await self.wait(lambda:"证书" in self.a.error)

    async def test_permissions_settings_and_transfer(self):
        await self.join(self.a,self.b,self.c)
        self.assertEqual([c.room["seat"] for c in self.clients[:3]],[0,1,2])
        rid=self.a.room["id"]
        await self.b.send_peer(dict(type="manage",op="kick",target=0,room_id=rid))
        await self.wait(lambda:any(e["event"]=="input_rejected" for e in self.b.events))
        await self.a.command(dict(type="configure",players=[1,2],hand_limit=6,request_id="c"))
        await self.wait(lambda:any(e["event"]=="configured" for e in self.a.events))
        await self.a.command(dict(type="manage",op="transfer",target=2,request_id="t"))
        await self.wait(lambda:self.c.room["owner"] and not self.a.room["owner"])
        self.assertEqual(self.c.room["players"],[1,2])
        self.assertEqual(self.c.room["invite"],self.addr)
        await self.c.command(dict(type="manage",op="mute",target=1))
        await self.wait(lambda:self.b.room["muted"])
        await self.c.leave()
        await self.wait(lambda:self.a.room["owner"])
        self.assertEqual(self.a.room["hand_limit"],6)

    async def test_live_table_spectator_reconnect_and_timeout(self):
        await self.start()
        rid=self.a.room["id"]
        await self.a.command(dict(type="snapshot",snapshot=dict(room_id=rid,hand=[42],glasses=[])))
        await self.wait(lambda:self.b.events[-1]["event"]=="snapshot" and self.c.events[-1]["event"]=="snapshot")
        self.assertEqual(self.b.events[-1]["snapshot"]["hand"],[42])
        self.assertEqual(self.c.events[-1]["snapshot"]["hand"],[])
        await self.b.leave()
        await self.wait(lambda:not self.a.room["connected"][1])
        await self.join(self.b)
        self.assertEqual(self.b.room["seat"],1)
        await self.a.leave()
        await self.wait(lambda:self.b.room["phase"]=="lobby")
        self.assertTrue(self.b.room["owner"] or self.c.room["owner"])
        self.assertEqual(self.b.room["aborted"],rid)

    async def test_finish_and_kick(self):
        await self.start()
        await self.a.command(dict(type="manage",op="kick",target=2))
        await self.wait(lambda:not self.c.room)
        await self.a.command(dict(type="match_finished",winner=1))
        await self.wait(lambda:self.b.room["phase"]=="finished")
        self.assertEqual(self.b.room["winner"],1)
        await self.c.join(self.addr,"酒杯")
        await self.wait(lambda:"移出" in self.c.error)
