"""Direct connections use TLS with a per-address first-use certificate pin."""
import asyncio
import hashlib
import ipaddress
import re
import ssl
from urllib.parse import urlsplit

from .native_net import LIMIT, parse_invite


def endpoint_for(invite, password=""):
    if not isinstance(invite,str) or not 1 <= len(invite) <= 256:
        raise ValueError("请输入服务器地址")
    invite=invite.strip()
    if invite.startswith("pukey://"):
        return parse_invite(invite)
    if not isinstance(password,str) or len(password)>128:
        raise ValueError("密码最长 128 字")
    try:
        p=urlsplit("//"+invite)
        host=p.hostname
        if not host or not p.port or p.netloc != invite or "@" in invite:
            raise ValueError
        try:
            host=str(ipaddress.ip_address(host))
        except ValueError:
            if not all(re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",s) for s in host.split(".")):
                raise ValueError
        return host,p.port,password,invite
    except ValueError:
        raise ValueError("请使用 IP:端口 或 域名:端口") from None


async def connect(host,port,bridge):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # Self-hosted rooms have no public CA. Verify the pin before sending any secret.
    ctx.check_hostname=False
    ctx.verify_mode=ssl.CERT_NONE
    reader,writer=await asyncio.open_connection(host,port,ssl=ctx,limit=LIMIT)
    try:
        fingerprint=hashlib.sha256(writer.get_extra_info("ssl_object").getpeercert(True)).hexdigest()
        address=hashlib.sha256(f"{host}:{port}".encode()).hexdigest()[:24]
        pin=bridge/"servers"/(address+".sha256")
        if pin.exists():
            if pin.read_text().strip()!=fingerprint:
                raise ValueError(f"服务器证书已更改，请先与服主核对指纹。记录 {pin.name}")
            return reader,writer,None

        def remember():
            pin.parent.mkdir(exist_ok=True)
            pin.write_text(fingerprint,encoding="ascii")
        return reader,writer,remember
    except BaseException:
        writer.close()
        raise
