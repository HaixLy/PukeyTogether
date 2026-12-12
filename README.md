# PukeyTogether · 酒鬼女神的酒诡联机补丁

在原版菜单的「新游戏」下方增加「多人游戏」。两名玩家使用各自的手牌，其他人可以在游戏内观战和聊天。支持临时局域网房间，也支持像 Minecraft 一样输入地址加入常驻服务器。

**0.6.0-preview · 协议 8**。客户端适配 Windows x64 Steam 版 1.0.1，构建 27263398。所有玩家和观众需要同一版本的补丁。独立服务器无需安装游戏。

## 下载哪个文件

| 文件 | 适合谁 | 内容 |
| --- | --- | --- |
| `PukeyTogether-Client.exe` | 玩家、观众 | 安装或还原游戏补丁，支持直连和原有局域网开房 |
| `PukeyTogether-Full.exe` | 想在同一台电脑玩和开服的人 | 客户端安装器，另有「导出独立服务端」按钮 |
| `PukeyTogether-Server.exe` | Windows 服主 | 独立服务器，无需 Steam、游戏或外部 Python 环境 |
| `PukeyTogether-Server-linux-x86_64.tar.gz` | Linux 服主 | 包含独立程序、示例配置和 systemd 服务，在 Debian 12 x86-64 验证 |

Windows 版使用随包的运行时。用 `Get-FileHash .\PukeyTogether-Client.exe` 等命令与 `SHA256SUMS.txt` 核对文件。预览版未签名。

## 玩家

1. 退出游戏，双击 Client 或 Full，点「安装 / 更新客户端」。默认扫描 Steam 游戏库。未找到时手动选择游戏安装目录。
2. 从 Steam 启动游戏。UE4SS 在启动时加载 Lua 补丁。游戏已运行时安装器会拒绝修改文件。
3. 选择「多人游戏 → 加入服务器」，填写服主给出的地址，例如 `192.168.1.10:38172` 或 `game.example.org:38172`。默认端口 38172 可省略，地址支持中文冒号。没有密码时留空。
4. 核对房间编号和席位。上桌的两人都准备后，抽签决定先后手。其余成员自动观战。
5. 要撤销安装，退出游戏并在安装器中点击「还原上次安装」。备份保存在游戏 Win64 目录的 `pukey-pvp-backups`。升级前请备份其他模组。加载器和设置文件会被替换。

## 自己开服

[Windows / Linux 开服说明](deploy/README.md) 包含 Linux 开机自启步骤。两种服务端使用相同的协议和配置，不需要安装 Steam。游戏客户端仍需 Windows 原版游戏。

Linux 版可在下载目录验证和解压，随后按说明创建配置。

```sh
sha256sum -c PukeyTogether-Server-linux-x86_64.tar.gz.sha256
mkdir -p PukeyTogether
tar -xzf PukeyTogether-Server-linux-x86_64.tar.gz -C PukeyTogether
cd PukeyTogether
cp -n server.example.json server.json
# 先编辑 server.json，配置监听地址及房间密码
./PukeyTogether-Server
```

Windows 将 Server 放在独立的可写文件夹中。Full 的「导出独立服务端」也会得到相同的文件。首次启动会生成 `server.json` 和包含身份密钥的 `server.pem`。要在首次监听前启用密码，先手工创建以下配置。

```json
{
  "bind": "0.0.0.0",
  "port": 38172,
  "capacity": 4,
  "password": ""
}
```

- `bind` 是监听地址。默认监听本机全部 IPv4 接口。本机测试建议设为 `127.0.0.1`。朋友连接时要填写他们能访问的这台电脑的实际地址。
- `port` 是 TCP 端口。跨网络需要双方已有可达网络或自行配置可访问的服务器。本版没有 Steam 中继或自动穿透。
- `capacity` 为初始人数上限，范围 2～8，含玩家、房主及观众。一个进程托管一间房。开多间房请使用不同目录和端口。
- `password` 留空表示无需密码。请使用独立的房间密码，勿复用账号密码。配置以明文保存在服主电脑。请勿分享配置、私钥及客户端的 bridge 目录。
- 按 Ctrl+C 停止服务。修改配置后重启生效。服务器重启会重置本次会话的席位、禁言和移出记录。

首位加入者成为房主。转让时服务器地址不变。房主离开后由其他在线成员接管。对战玩家掉线会保留席位约 45 秒，超时该局作废。观众离开不影响其他玩家。若服务器证书变更，客户端会拒绝再次连接。先核对主机与身份，再清理错误提示中对应的 `ue4ss/Mods/PukeyPvp/bridge/servers/*.sha256` 记录。

### 临时局域网房间

也可以直接点「创建房间」，在房间信息中复制 `pukey://` 地址，朋友复制邀请后选择「剪贴板加入房间」。此模式沿用原来的局域网协议。房主需保持在线，转让时所有人须能连到新房主，交接后需要重新复制邀请。

## 对战和管理

- 房间设置可指定双方、随机抽两人，或调整人数、酒量及基础手牌上限。换人后双方需要重新准备。原版加成仍然有效。
- 大厅和牌桌左下角有房主管理，可禁言、移出、转让或提前结束本局。移出观众不会中断对局，移出对战玩家会结束本局且不计胜负。
- 首轮由抽签决定先手，随后轮换。对方选过的酒杯不可再选。观战界面隐藏私人探查和手牌。按 T 或点聊天按钮发言。
- 目前只覆盖对战内玩法。探索与剧情仍为单人流程。

## 信任边界

请只和信任的玩家、服主联机。独立服务端管理成员、授权及转发数据，甲方客户端运行原版游戏逻辑。服务端能处理乙方私有状态，无法保证玩家客户端诚实。客户端编号并非 Steam 身份认证。直连使用 TLS，首次成功连接后按地址固定证书，首次连接需要信任该网络和服务器。临时局域网房间使用明文 TCP。

## 从源码构建

Windows x64，Python 3.12，包含 Tk 与 Windows PowerShell 5.1。构建工具按 SHA-256 校验 [UE4SS v4.0.0](https://github.com/UE4SS-RE/RE-UE4SS/releases/tag/v4.0.0)。离线时可将原始 `UE4SS_v4.0.0.zip` 放在 `vendor` 下。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tools/build.py
.\.venv\Scripts\python.exe tools/smoke.py
```

产物在 `dist/`。给最后一条命令追加 `--game-exe "完整的游戏 Win64 Shipping EXE 路径"` 可在临时目录复制本机 EXE 并验证安装和还原。测试不会启动游戏或打包本体。

Linux 上构建独立服使用 Python 3.11 或 3.12、venv、对应的共享 libpython 和 binutils。产物仅打包服务端及通用说明文件，不打包本机配置或证书。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-server.txt pyinstaller==6.22.0
.venv/bin/python -m unittest discover -s tests -p test_dedicated.py
.venv/bin/python tools/build_linux.py
```

只运行独立服可在 Python 3.11 或 3.12 环境中执行以下命令。默认在当前工作目录读取配置，也可以用 `--config` 指定路径。

```sh
python -m pip install -r requirements-server.txt
python src/Server.py --config server.json
```

源码分布见 `mod/PukeyPvp/Scripts`（游戏逻辑与 UI）、`src/pukey_pvp`（联机协议及原版适配）、`src/Server.py`（托管入口）、`src/Installer.py` 与 `scripts/`（安装与还原）。

本项目为非官方补丁，不含游戏本体、存档、Steamworks SDK 或游戏资源。UE4SS 与 [json.lua](https://github.com/rxi/json.lua) 保留各自的 MIT 许可声明。
