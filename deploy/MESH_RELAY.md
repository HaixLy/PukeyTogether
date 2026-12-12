# 志愿中继与个人云兜底

志愿中继是独立运行的 EasyTier 2.6.4 共享节点。玩家直连不通时，可以用它转发联机流量。中继无需游戏、Steam 或虚拟网卡，不读游戏文件，也不加入对局。只在执行带 `--serve` 的命令时运行，按 `Ctrl+C` 停止。

## 启动

从项目根目录运行：

~~~sh
python src/Relay.py --serve
~~~

Windows 发行包中，在终端运行打包的中继程序并加上 `--serve`，例如：

~~~powershell
.\PukeyTogether-Relay.exe --serve
~~~

Windows 启动器通过项目的 EasyTier 工具准备流程获取核心。Linux 请自行安装 [EasyTier 2.6.4](https://github.com/EasyTier/EasyTier/releases/tag/v2.6.4)，将 `easytier-core` 放入 PATH；用普通用户运行 `python3 src/Relay.py --serve` 即可。启动器会核对核心版本。

| 参数 | 默认 | 含义 |
| --- | --- | --- |
| `--serve` | 关闭 | 显式启动。无参数时只显示帮助。 |
| `--bind` | `127.0.0.1` | TCP 和 UDP 的监听地址。可指定本机的数字 IPv4；显式传 `0.0.0.0` 会监听所有 IPv4 网卡。 |
| `--port` | 38173 | TCP 和 UDP 共用此端口，范围 1024–65535。 |
| `--rpc-port` | 38174 | 管理 RPC 的 TCP 端口，范围 1024–65535，必须与 `--port` 不同，只在 `127.0.0.1` 监听。 |
| `--rate-kib` | 512 | 本进程内所有网络共享的中继接收额度，单位 KiB/s，范围 9–1048576；默认 524288 B/s。上游采用令牌桶，允许短时突发，网卡总进出流量及协议开销不按这个数字计量。 |

中继仅接受名称匹配 `pkt-*` 的外部网络。前缀只筛选网络名；房间成员仍使用房间自己的凭证。中继使用独立身份，启动提示不显示密钥。它不会自动映射路由器端口，也不会修改防火墙。

## 提供给朋友或部署到个人云

玩家提供志愿中继与在个人云上运行时用同一条命令。把 `--bind` 改为本机供其他玩家连接的 IPv4；云主机上可显式监听全部 IPv4：

~~~sh
python3 src/Relay.py --serve --bind 0.0.0.0 --port 38173
~~~

Windows 在同样的参数前用 `python src/Relay.py` 或发行包程序名。要让其他玩家连接，主机的防火墙、云安全组或路由器需允许他们访问所选的中继端口；TCP 和 UDP 分别放行，管理 RPC 端口无需开放。家用宽带若无法提供入站连接，可把同一命令放在有可达地址的个人云上运行。

向朋友分享可达的公网地址或域名，例如 `tcp://node.example.org:38173`。使用 UDP 时可提供 `udp://node.example.org:38173`。`0.0.0.0` 与 `127.0.0.1` 不能作为远程地址分享。玩家可在游戏 Win64 目录下的 `ue4ss/Mods/PukeyPvp/bridge/mesh.json` 中使用相同设置：

~~~json
{
  "peers": ["tcp://node.example.org:38173"],
  "cloud": ["tcp://backup.example.org:38173"]
}
~~~

`peers` 填志愿节点，`cloud` 填个人云兜底。只把可达的中继地址放进该文件，无需向中继志愿者提供房间凭证。

同一房间的玩家采用相同的候选列表，让两端可使用同一台中继。若直连不可用，使用其中共同可达的志愿节点，或切换到双方共同可达的云节点。本版本不启用中继之间的多跳转发；EasyTier 2.6.4 的安全模式在跨两台中继的本机测试中能发现路由，但 TCP 流量超时，上游在[后续版本](https://github.com/EasyTier/EasyTier/pull/2618)修复了安全模式的多跳转发问题。

## 本机冒烟验证

使用默认回环地址与一组空闲端口：

~~~sh
python src/Relay.py --serve --bind 127.0.0.1 --port 48173 --rpc-port 48174 --rate-kib 256
~~~

在另一终端查看三个套接字：TCP 48173、UDP 48173 和 RPC TCP 48174 均应只绑定 `127.0.0.1`。Windows 可用 `Get-NetTCPConnection -State Listen -LocalPort 48173,48174` 与 `Get-NetUDPEndpoint -LocalPort 48173`；Linux 可用 `ss -lntu '( sport = :48173 or sport = :48174 )'`。按 `Ctrl+C` 后再次检查，三个套接字应全部消失。
