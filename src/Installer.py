"""Self-contained installer. Never attaches to a running game."""
import argparse
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

ROOT=Path(__file__).resolve().parent/"bundle"
SERVER=ROOT/"PukeyTogether-Server.exe"


def apply_patch(action,game=None):
    script=ROOT/("Install-NativePvp.ps1" if action=="install" else "Uninstall-NativePvp.ps1")
    shell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    cmd=[str(shell),"-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(script)]
    if game:
        cmd.extend(["-GameDirectory",str(Path(game).resolve())])
    env={k:v for k,v in os.environ.items() if k.upper()!="PSMODULEPATH"}
    run=subprocess.run(cmd,capture_output=True,stdin=subprocess.DEVNULL,env=env,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    if run.returncode:
        encoding="cp"+str(ctypes.windll.kernel32.GetOEMCP())
        raise RuntimeError((run.stderr or run.stdout).decode(encoding,errors="replace")[:1000])
    return run.stdout


def extract(folder):
    dest=Path(folder)/SERVER.name
    with SERVER.open("rb") as src, dest.open("xb") as out:
        shutil.copyfileobj(src,out)
    return dest


def gui():
    import tkinter as tk
    from tkinter import filedialog,messagebox,ttk
    window=tk.Tk()
    window.title("PukeyTogether  ·  联机补丁")
    window.resizable(False,False)
    panel=ttk.Frame(window,padding=24)
    panel.grid()
    ttk.Label(panel,text="酒鬼女神的酒诡   /   PukeyTogether",font=("Microsoft YaHei UI",15,"bold")).grid(columnspan=3,sticky="w")
    ttk.Label(panel,text="请先退出游戏。留空将自动查找 Steam 游戏目录。").grid(row=1,columnspan=3,sticky="w",pady=(8,12))
    path=tk.StringVar()
    ttk.Entry(panel,textvariable=path,width=55).grid(row=2,column=0,columnspan=2,sticky="we")
    def browse():
        folder=filedialog.askdirectory(title="选择游戏安装目录")
        if folder:path.set(folder)
    ttk.Button(panel,text="浏览…",command=browse).grid(row=2,column=2,padx=(6,0))
    status=tk.StringVar(value="安装前会备份被替换的文件。还原会恢复最近一次安装前的版本。")
    ttk.Label(panel,textvariable=status,wraplength=455).grid(row=3,columnspan=3,pady=16,sticky="w")
    buttons=[]
    def execute(action):
        folder=path.get().strip()
        if action=="server":
            folder=filedialog.askdirectory(title="选择独立服务端的存放目录")
            if not folder:return
        elif action=="restore" and not messagebox.askyesno("还原","恢复最近一次安装前的文件？"):
            return
        status.set("正在处理，请稍候…")
        for button in buttons:button.configure(state="disabled")
        def work():
            try:
                if action=="server":
                    result="已导出到 "+str(extract(folder))
                else:
                    apply_patch(action,folder)
                    result="已安装。请从 Steam 启动游戏，选择「多人游戏」。" if action=="install" else "已还原安装前的文件。"
                window.after(0,status.set,result)
            except Exception as exc:
                window.after(0,status.set,"操作失败，请检查路径、游戏版本、文件占用和写入权限。")
                window.after(0,messagebox.showerror,"PukeyTogether",str(exc))
            finally:
                for button in buttons:window.after(0,button.configure,{"state":"normal"})
        threading.Thread(target=work).start()
    options=[("安装 / 更新客户端","install"),("还原上次安装","restore")]
    if SERVER.exists():options.append(("导出独立服务端","server"))
    for i,(label,action) in enumerate(options):
        button=ttk.Button(panel,text=label,command=lambda a=action:execute(a))
        button.grid(row=4,column=i,sticky="we",padx=3,ipady=4)
        buttons.append(button)
    window.mainloop()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--action",choices=["install","restore","server"])
    parser.add_argument("--directory",type=Path)
    parser.add_argument("--log",type=Path)
    args=parser.parse_args()
    if not args.action:
        gui()
    elif not args.directory or not args.directory.is_dir():
        sys.exit(2)
    else:
        try:
            if args.action=="server":extract(args.directory)
            else:apply_patch(args.action,args.directory)
        except Exception as exc:
            if args.log:args.log.write_text(str(exc),encoding="utf-8")
            sys.exit(1)
