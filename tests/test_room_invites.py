"""Exercise the native room menu with bridge files and a stub of the game widgets."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lupa.lua54 import LuaRuntime


SCRIPTS = Path(__file__).resolve().parents[1] / "mod/PukeyPvp/Scripts"
LAN = "pukey://192.168.1.20:38172/ABCDEF0123456789"
VPN = "pukey://100.77.5.9:38172/ABCDEF0123456789"
MESH = "pukey+mesh://" + "aB_0-" * 700
CHOICES = [
    {"label": "局域网 · 192.168.1.20", "invite": LAN},
    {"label": "Tailscale · 100.77.5.9", "invite": VPN},
]


class RoomInviteTests(unittest.TestCase):
    def setUp(self):
        fixture = TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        base = Path(fixture.name)
        folder = base / "Scripts"
        folder.mkdir()
        self.bridge = base / "bridge"
        self.out = self.bridge / "native-out"
        self.out.mkdir(parents=True)
        self.state_path = self.bridge / "native-state.json"
        self.lua = LuaRuntime()
        self.ui = self.lua.globals()
        self.ui.scripts = SCRIPTS.as_posix()
        self.ui.folder = folder.as_posix() + "/"
        self.lua.execute('''
            package.path=scripts.."/?.lua;"..package.path
            local function noop() end
            local function button()
                return {SetText=function(self,text) self.label=text end}
            end
            local function widget()
                return {active=true,ChoiceButtons={},YesButton=button(),NoButton=button(),
                    IsValid=function(self) return self.active end,
                    IsInViewport=function(self) return self.active end,
                    IsA=function() return true end,
                    SetIsEnabled=noop,GoToBuiltWidget=noop,ReturnToParent=noop,AddToPlayerScreen=noop,
                    RemoveFromParent=function(self) self.active=false end,
                    SetMessage=function(self,text) self.body=text end,
                    SetChoices=function(self,texts)
                        for i,text in ipairs(texts) do self.ChoiceButtons[i]={label=text} end
                    end}
            end
            local widgets={SetInputMode_UIOnlyEx=noop,Create=function()
                modal=widget();return modal
            end}
            local clipboard={ClipboardGet=function() return clipboard_text end,
                ClipboardSet=function(_,text) copied=text end}
            StaticFindObject=function(path)
                if path:find("WidgetBlueprintLibrary",1,true) then return widgets end
                if path:find("LowEntryExtendedStandardLibrary",1,true) then return clipboard end
                return path
            end
            FindAllOf=function() return {} end
            FindFirstOf=function() return {GetComponentByClass=noop} end
            FText=function(text) return text end
            LoadAsset=function() return nil,true,true end
            ExecuteInGameThreadWithDelay=function(_,callback) callback() end
            LoopInGameThreadWithDelay=function(_,callback) tick=callback end
            clock=1000
            os.time=function() return clock end
            package.loaded.menu={bind=function(item,callback) item.click=callback end}
            package.loaded.runtime={setup=noop,tick=noop}
            package.loaded.bytecode={poll=noop}
            title=widget()
            lobby=require("lobby")
            room=require("room")
            lobby.start(noop,folder)
        ''')
        self.game_session = (self.bridge / "native-game-session.txt").read_text(encoding="ascii")

    @staticmethod
    def record(**changes):
        return {
            "id": "room-one", "member": 0, "owner_id": 0, "owner": True,
            "phase": "lobby", "players": [0, 1], "seat": 0, "revision": 0,
            "ready": [False, False], "capacity": 4, "alcohol_limit": 19, "hand_limit": 4,
            "members": [{"id": 0, "online": True}, {"id": 1, "online": True}],
            "invite": LAN, **changes,
        }

    def state(self, room=None, **fields):
        value = {"protocol": 8, "game_session": self.game_session, "agent_session": "test-bridge",
                 "room": room, "updated_at": self.ui.clock, "error": "", **fields}
        self.state_path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def commands(self):
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(self.out.glob("*.json"))]

    def buttons(self):
        return {button.label: button for button in self.ui.modal.ChoiceButtons.values()}

    def choose(self, label):
        self.buttons()[label].click()

    def confirm(self):
        self.ui.modal.YesButton.click()

    def info(self, room=None, **fields):
        self.state(room or self.record(), **fields)
        self.ui.lobby.info(self.ui.title)

    def test_native_menu_keeps_lan_and_has_a_distinct_mesh_host_command(self):
        self.state()
        self.ui.lobby.open(self.ui.title)
        self.assertIn("加入服务器", self.buttons())
        self.assertIn("剪贴板加入房间", self.buttons())
        self.choose("局域网开房")
        self.ui.lobby.open(self.ui.title)
        self.choose("异地开房")
        self.assertEqual([cmd["type"] for cmd in self.commands()], ["host", "host_mesh"])

    def test_clipboard_accepts_both_invite_schemes_without_rendering_mesh_token(self):
        self.state()
        for invite in (LAN, MESH):
            self.ui.clipboard_text = " \r\n" + invite + "\r\n"
            self.ui.lobby.open(self.ui.title)
            self.choose("剪贴板加入房间")
            self.assertNotIn(invite, self.ui.modal.body)
        self.assertEqual([(cmd["type"], cmd["invite"]) for cmd in self.commands()],
                         [("join", LAN), ("join", MESH)])
        self.ui.clipboard_text = MESH + " extra text"
        self.ui.lobby.open(self.ui.title)
        self.choose("剪贴板加入房间")
        self.assertIn("pukey+mesh://", self.ui.modal.body)
        self.assertEqual(len(self.commands()), 2)

    def test_wait_for_mesh_displays_bridge_status_and_allows_first_download(self):
        self.state()
        self.ui.lobby.open(self.ui.title)
        self.choose("异地开房")
        self.ui.clock += 26
        self.state(mesh_status="正在寻找异地连接路径。")
        self.ui.tick()
        self.assertEqual(self.ui.modal.body, "正在寻找异地连接路径。")
        self.assertEqual([cmd["type"] for cmd in self.commands()], ["host_mesh"])
        self.ui.clock += 159
        self.state(mesh_status="正在寻找异地连接路径。")
        self.ui.tick()
        self.assertIn("连接超时", self.ui.modal.body)
        self.assertEqual([cmd["type"] for cmd in self.commands()], ["host_mesh", "leave"])

    def test_room_info_picks_the_requested_adapter_and_preserves_single_click(self):
        self.info(invite_choices=CHOICES)
        self.assertEqual(self.ui.modal.YesButton.label, "选择房间地址")
        self.assertNotIn(VPN, self.ui.modal.body)
        self.confirm()
        self.assertEqual(list(self.buttons()), [CHOICES[0]["label"], CHOICES[1]["label"], "返回"])
        self.choose(CHOICES[1]["label"])
        self.assertEqual(self.ui.copied, VPN)
        self.ui.copied = None
        self.info(invite_choices=CHOICES[1:])
        self.assertEqual(self.ui.modal.YesButton.label, "复制房间地址")
        self.confirm()
        self.assertEqual(self.ui.copied, VPN)

    def test_direct_server_and_lan_guest_keep_their_own_share_address(self):
        server = "203.0.113.4:38172"
        for record, expected in (
            (self.record(dedicated=True, invite=server), server),
            (self.record(member=1, owner=False), LAN),
        ):
            with self.subTest(address=expected):
                self.info(record, invite_choices=CHOICES)
                self.assertEqual(self.ui.modal.YesButton.label, "复制房间地址")
                self.confirm()
                self.assertEqual(self.ui.copied, expected)
        self.ui.copied = None
        self.info(invite_choices=[])
        self.assertIn("暂无可分享", self.ui.modal.body)
        self.confirm()
        self.assertIsNone(self.ui.copied)

    def test_mesh_host_copies_long_invite_and_guest_can_only_read_short_status(self):
        status = "异地连接已就绪。"
        self.info(invite_choices=CHOICES, mesh_invite=MESH, mesh_status=status)
        self.assertIn(status, self.ui.modal.body)
        self.assertNotIn(MESH, self.ui.modal.body)
        self.assertEqual(self.ui.modal.YesButton.label, "复制异地邀请")
        self.confirm()
        self.assertEqual(self.ui.copied, MESH)
        self.ui.copied = None
        self.info(self.record(member=1, owner=False), mesh_status=status)
        self.assertIn(status, self.ui.modal.body)
        self.assertNotIn(LAN, self.ui.modal.body)
        self.confirm()
        self.assertIsNone(self.ui.copied)

    def test_copy_rejects_changed_room_owner_address_and_unreadable_state(self):
        for changed, choices in (
            (self.record(id="room-two"), CHOICES),
            (self.record(owner_id=1, owner=False), CHOICES),
            (self.record(), CHOICES[:1]),
        ):
            with self.subTest(room=changed["id"], owner=changed["owner"], choices=choices):
                self.info(invite_choices=CHOICES)
                self.confirm()
                self.state(changed, invite_choices=choices)
                self.choose(CHOICES[1]["label"])
                self.assertIsNone(self.ui.copied)
                self.assertIn("请重新查看", self.ui.modal.body)
        self.info(invite_choices=CHOICES[1:])
        self.state_path.unlink()
        self.confirm()
        self.assertIsNone(self.ui.copied)

    def test_during_match_management_uses_the_picker_and_hides_mesh_transfer(self):
        playing = self.record(phase="playing")
        self.state(playing, invite_choices=CHOICES)
        self.ui.room.manage(None)
        self.choose("选择房间地址")
        self.choose(CHOICES[1]["label"])
        self.assertEqual(self.ui.copied, VPN)

        self.state(playing, mesh_invite=MESH, mesh_status="异地连接已就绪。")
        self.ui.room.manage(None)
        self.choose("复制异地邀请")
        self.assertEqual(self.ui.copied, MESH)
        self.assertNotIn(MESH, self.ui.modal.body)
        self.confirm()
        self.choose("2号 · 乙方")
        self.assertNotIn("转让房主 · 2号", self.buttons())

        self.state(playing)
        self.ui.room.manage(None)
        self.choose("2号 · 乙方")
        self.choose("转让房主 · 2号")
        self.state(playing, mesh_status="异地连接已就绪。")
        self.confirm()
        self.assertEqual(self.commands(), [])
