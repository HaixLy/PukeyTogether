"""One persistent room, no game process, no local player and no filesystem commands."""
import asyncio
import hashlib
import secrets
import ssl
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .native_net import Agent, LIMIT


def tls_context(folder):
    path=folder/"server.pem"
    if not path.exists():
        key=ec.generate_private_key(ec.SECP256R1())
        name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"PukeyTogether")])
        now=datetime.now(timezone.utc)
        cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
              .public_key(key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=3650))
              .sign(key,hashes.SHA256()))
        with path.open("xb") as f:
            path.chmod(0o600)
            f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
            f.write(cert.public_bytes(serialization.Encoding.PEM))
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(path))
    cert=x509.load_pem_x509_certificate(path.read_bytes().split(b"-----END PRIVATE KEY-----")[-1])
    return ctx,cert.fingerprint(hashes.SHA256()).hex()


class Dedicated(Agent):
    dedicated=True

    def __init__(self,folder,password="",capacity=4,grace=45):
        super().__init__(Path(folder))
        if type(capacity) is not int or not 2<=capacity<=8:
            raise ValueError("capacity must be 2..8")
        if not isinstance(password,str) or len(password)>128:
            raise ValueError("password must be a string of at most 128 characters")
        self.secret=hashlib.sha256(password.encode()).digest()
        self.capacity=capacity
        self.grace=grace
        self.disconnected={}
        self.owner_id=None
        self.identities={}
        self.member_numbers={}
        self.next_member=0
        self.players=[-1,-1]

    def write(self):
        # Unlike the game helper, never persist private snapshots or room data.
        pass

    def event(self,kind,**data):
        if kind in ("peer_connected","peer_disconnected","start","playing","finished"):
            print(f"[{time.strftime('%H:%M:%S')}] {kind}  online={len(self.links)}",flush=True)

    def authenticate(self,code):
        if (not isinstance(code,str) or len(code)>128
                or not secrets.compare_digest(hashlib.sha256(code.encode()).digest(),self.secret)):
            raise ValueError("服务器密码错误")

    async def listen(self,bind,port):
        self.bridge.mkdir(parents=True,exist_ok=True)
        context,self.fingerprint=tls_context(self.bridge)
        self.server=await asyncio.start_server(self.accept,bind,port,limit=LIMIT,
            ssl=context,ssl_handshake_timeout=5,start_serving=False)
        actual=self.server.sockets[0].getsockname()[1]
        self.room=dict(id=uuid.uuid4().hex,phase="lobby",dedicated=True,port=actual,
                       capacity=self.capacity,alcohol_limit=19,hand_limit=4,
                       revision=0,ready=[False,False],invite="")
        self.update_roster()
        await self.server.start_serving()
        return actual

    def update_roster(self):
        # Preserve player seats briefly, but never leave a disconnected moderator in charge.
        if self.owner_id not in self.links:
            self.owner_id=next((i for i in self.links if i not in self.muted),next(iter(self.links),None))
            self.muted.discard(self.owner_id)
            self.room["revision"]+=1
        now=time.monotonic()
        self.disconnected={i:self.disconnected.get(i,now) for i in self.identities if i not in self.links}
        super().update_roster()

    async def transfer(self,target):
        if target not in self.links:
            raise ValueError("请选择在线成员")
        self.owner_id=target
        self.muted.discard(target)
        self.room["revision"]+=1
        self.update_roster()
        await self.publish()

    async def member_input(self,member,data):
        kind=data.get("type")
        if kind in ("manage","configure"):
            if member!=self.owner_id or data.get("room_id")!=self.room["id"]:
                raise ValueError("仅当前房主可以管理这个房间")
            if kind=="manage":
                await self.manage(data)
            else:
                await self.configure(data)
            await self.send_to(member,dict(type=kind+"d",request_id=data.get("request_id")))
            return
        if kind=="snapshot":
            snapshot=data.get("snapshot")
            if isinstance(snapshot,dict):
                cups=snapshot.get("glasses",[])
                if not isinstance(cups,list) or any(not isinstance(c,dict) for c in cups) or len(cups)>32:
                    raise ValueError("无效的酒杯数据")
        await super().member_input(member,data)

    async def serve(self):
        try:
            while True:
                if any(time.monotonic()-t>=self.grace for t in self.disconnected.values()):
                    self.end_round("玩家重连超时，本局结束，未计胜负。")
                    self.update_roster()
                await self.publish()
                await asyncio.sleep(1)
        finally:
            await self.leave()
