# 独立服务器部署

一个服务端进程托管一个房间。Windows 和 Linux 使用相同的配置，均无需安装游戏或 Steam。玩家仍需安装 Windows 客户端。第一位加入的成员获得房主管理权限。

## 首次配置

在独立可写目录准备 `server.json`。Windows 用户可复制以下示例，Linux 压缩包内提供了相同的 `server.example.json`。

```json
{
  "bind": "127.0.0.1",
  "port": 38172,
  "capacity": 4,
  "password": ""
}
```

| 字段 | 用途 |
| --- | --- |
| `bind` | 示例只允许本机连接。让朋友加入时改为服务器的网卡地址，或用 `0.0.0.0` 监听全部 IPv4 接口。 |
| `port` | TCP 端口，默认 38172。多开房间时分别使用不同端口和配置目录。 |
| `capacity` | 初始人数上限，取值 2～8，包含上桌玩家、房主及观众。 |
| `password` | 可选房间密码，留空允许免密加入。配置文件以明文保存密码，请使用单独的房间密码。 |

> **公网部署前请先配置密码。** 如果文件不存在，程序会自动生成监听全部 IPv4 接口、无密码的配置。不要把系统登录密码用作房间密码。

## Windows

1. 将 `PukeyTogether-Server.exe` 放进开服目录。也可以在 Full 安装器中选择 **导出独立服务端**。
2. 将编辑好的 `server.json` 放在程序旁边，双击程序。
3. 控制台会显示版本、监听端口、TLS 证书指纹及密码是否启用。保持窗口运行，按 `Ctrl+C` 停服。

## Linux x86-64

在下载目录放好压缩包及同名的 `.sha256` 校验文件。以下步骤适用于全新目录。已验证的部署环境为 Debian 12 x86-64。

```sh
sha256sum -c PukeyTogether-Server-linux-x86_64.tar.gz.sha256
mkdir -p PukeyTogether
tar -xzf PukeyTogether-Server-linux-x86_64.tar.gz -C PukeyTogether
cd PukeyTogether
```

### 前台运行

```sh
cp -n server.example.json server.json
chmod 600 server.json
# 编辑 server.json 后再启动
./PukeyTogether-Server
```

### 使用 systemd 开机启动

下面的命令仅用于首次安装。请先停止同端口的前台服务。若已部署，请保留原有配置和密钥。

```sh
sudo install -Dm755 PukeyTogether-Server /opt/pukey-together/PukeyTogether-Server
sudo install -m644 pukey-together.service /etc/systemd/system/pukey-together.service
sudo systemctl daemon-reload
sudo install -d -m700 /var/lib/private/pukey-together
sudo install -m600 server.example.json /var/lib/private/pukey-together/server.json
sudoedit /var/lib/private/pukey-together/server.json
sudo systemctl enable --now pukey-together
sudo systemctl status pukey-together --no-pager
```

systemd 会分配低权限用户，配置和密钥保存在持久目录。

| 操作 | 命令 |
| --- | --- |
| 查看日志 | `sudo journalctl -u pukey-together -n 20` |
| 修改配置 | `sudoedit /var/lib/pukey-together/server.json` |
| 重启服务 | `sudo systemctl restart pukey-together` |
| 停服并关闭开机自启 | `sudo systemctl disable --now pukey-together` |

## 邀请玩家

将服务器可达的 IP 或域名、端口及房间密码发给朋友。玩家在 **多人游戏 → 加入服务器** 中输入地址，例如 `game.example.org:38172`。请勿将监听地址 `0.0.0.0` 或回环地址 `127.0.0.1` 当作远程连接地址。

## 维护与升级

- 默认读取可执行文件同目录的配置。可通过 `--config` 指定路径。修改后需重启服务，当前房间会中断，席位、禁言和移出记录将重置。
- 升级前先停服，备份 `server.json` 和 `server.pem`，替换程序后启动。服务端和客户端应使用同一版本。
- `server.pem` 包含 TLS 私钥。客户端会记住首次连接的证书，更换证书前请通知成员核对新指纹。
- 甲方客户端执行原版游戏逻辑，服务端负责房间和数据同步。请只与信任的成员联机。
