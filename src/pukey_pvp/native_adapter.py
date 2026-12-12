"""Version-checked local adapter for one original Blueprint AI entry point.

Only the in-memory bytecode buffer is changed; executable instructions and
cooked assets are untouched. Network messages cannot invoke this module.
"""
from pathlib import Path
import ctypes
from ctypes import wintypes
import hashlib
import os
import struct

GAME_HASH="aae6cb98ba6a8cc109ca9708174995a997b34c9e2d7ad2c29d2068f2975ae1b7"
ENTRY="/Game/Bacchus/Gameplay/Character/Fam/Ability/GA_Fam_SelectGlass.GA_Fam_SelectGlass_C:K2_ActivateAbility"
PAUSED=b"\x04\x0b\x53"

class NativeAdapter:
    def __init__(self,exe):
        self.exe=Path(exe).resolve();self.handle=None;self.saved=None
        if os.name!="nt":raise ValueError("原版适配器仅支持 Windows")
        if not self.exe.is_file():raise ValueError("未找到原版游戏文件")
        with self.exe.open('rb') as file:digest=hashlib.file_digest(file,'sha256').hexdigest()
        if digest!=GAME_HASH:
            raise ValueError("游戏版本不同，未启用原版对局适配")
        self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        self.k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];self.k.OpenProcess.restype=wintypes.HANDLE
        self.k.CloseHandle.argtypes=[wintypes.HANDLE]
        self.k.QueryFullProcessImageNameW.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
        self.k.ReadProcessMemory.argtypes=[wintypes.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)]
        self.k.WriteProcessMemory.argtypes=self.k.ReadProcessMemory.argtypes
        self.k.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        ps=ctypes.WinDLL('psapi');ids=(wintypes.DWORD*8192)();needed=wintypes.DWORD()
        if not ps.EnumProcesses(ids,ctypes.sizeof(ids),ctypes.byref(needed)):raise OSError(ctypes.get_last_error())
        for pid in ids[:needed.value//ctypes.sizeof(wintypes.DWORD)]:
            h=self.k.OpenProcess(0x1038,False,pid)
            if not h:continue
            name=ctypes.create_unicode_buffer(32768);size=wintypes.DWORD(len(name))
            matches=self.k.QueryFullProcessImageNameW(h,0,name,ctypes.byref(size)) and os.path.normcase(name.value)==os.path.normcase(str(self.exe))
            if matches:
                if self.handle:self.k.CloseHandle(h);self.close();raise ValueError("同一路径运行了多个游戏进程")
                self.handle=h;self.pid=pid
            else:self.k.CloseHandle(h)
        if not self.handle:raise ValueError("请先运行原游戏")
    def alive(self):
        value=wintypes.DWORD()
        return bool(self.handle and self.k.GetExitCodeProcess(self.handle,ctypes.byref(value)) and value.value==259)
    @staticmethod
    def pointer(value):
        if not isinstance(value,int) or isinstance(value,bool) or not 0x10000<=value<0x0000800000000000:raise ValueError("原版对象地址无效")
        return value
    def read(self,address,size):
        self.pointer(address)
        if not self.alive():raise ValueError("原游戏已经退出")
        buf=ctypes.create_string_buffer(size);n=ctypes.c_size_t()
        if not self.k.ReadProcessMemory(self.handle,address,buf,size,ctypes.byref(n)) or n.value!=size:raise ValueError("无法读取原版对象")
        return buf.raw
    def write(self,address,data):
        self.pointer(address);buf=ctypes.create_string_buffer(data);n=ctypes.c_size_t()
        if not self.k.WriteProcessMemory(self.handle,address,buf,len(data),ctypes.byref(n)) or n.value!=len(data):raise ValueError("无法设置原版能力入口")
    def defer(self,path,address):
        if path!=ENTRY:raise ValueError("不允许适配该入口")
        if self.saved:raise ValueError("原版能力入口已在等待玩家")
        obj=self.pointer(int(address,16) if isinstance(address,str) else address)
        data,count,capacity=struct.unpack('<Qii',self.read(obj+0x60,16))
        if count!=18 or not count<=capacity<=256:raise ValueError("原版蓝图布局不同")
        self.pointer(data);code=self.read(data,count)
        if code[0]!=0x46 or code[9:14]!=b'\x1d\xc0\x00\x00\x00' or code[14:]!=b'\x16\x04\x0b\x53':
            raise ValueError("原版选杯能力内容不同，未执行适配")
        self.saved=(obj,data,code)
        try:
            self.write(data,PAUSED)
            if self.read(data,18)!=PAUSED+code[3:]:raise ValueError("原版能力入口验证失败")
        except BaseException:self.restore();raise
    def restore(self):
        if not self.saved:return
        obj,data,code=self.saved
        if self.alive():
            current_data,count,capacity=struct.unpack('<Qii',self.read(obj+0x60,16))
            if current_data!=data or count!=18 or self.read(data+3,15)!=code[3:]:raise ValueError("入口已被其他模组修改，停止恢复")
            self.write(data,code[:3])
        self.saved=None
    def close(self):
        try:self.restore()
        finally:
            if self.handle:self.k.CloseHandle(self.handle);self.handle=None
