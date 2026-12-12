# PukeyTogether 独立服

Windows 运行 `PukeyTogether-Server.exe`。Linux x86-64 版在 Debian 12 上构建和验证，需要 glibc 2.36 或兼容系统。两者都可单独启动，无需游戏、Steam 或系统 Python。

## 手动启动

在可写的独立目录将 `server.example.json` 复制为 `server.json`，修改后启动。Linux 下执行 `./PukeyTogether-Server`。默认读取可执行文件同目录的配置，可用 `--config` 指定文件。省略配置会自动生成监听所有 IPv4 地址、无密码的配置，请在公网启动前先准备配置。

示例配置仅监听本机。让朋友加入时将 `bind` 改为服务器的监听地址或 `0.0.0.0`，设置独立的 `password`，并确认朋友可访问所选 TCP 端口。不要使用系统登录密码。空密码允许免密加入。人数上限 `capacity` 为 2 到 8，含观众。第一位加入者成为房主。需要不同房间时使用不同的目录及端口。

## Linux 常驻服务

在解压目录执行以下命令，适用于首次安装。已有配置请保留。

```sh
sudo install -Dm755 PukeyTogether-Server /opt/pukey-together/PukeyTogether-Server
sudo install -m644 pukey-together.service /etc/systemd/system/pukey-together.service
sudo systemctl daemon-reload
sudo install -d -m700 /var/lib/private/pukey-together
sudo install -m600 server.example.json /var/lib/private/pukey-together/server.json
sudoedit /var/lib/private/pukey-together/server.json
sudo systemctl enable --now pukey-together
```

systemd 会为服务分配临时低权限用户。配置和 TLS 密钥保存在持久目录。使用 `sudo journalctl -u pukey-together -n 20` 查看启动情况。更改配置后运行 `sudo systemctl restart pukey-together`，这会中断当前房间。请保留 `server.pem`，客户端首次成功连接后会记住证书。卸载前用 `sudo systemctl disable --now pukey-together` 停止服务并禁用开机自启。

朋友在游戏内选择「多人游戏 → 加入服务器」，输入服务器的实际 IP 或域名和端口，默认端口 38172。首位玩家运行对战逻辑，服务端仅负责房间和同步。仅与信任的成员联机。
