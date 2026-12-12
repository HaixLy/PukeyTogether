-- Load the multiplayer menu in the original game.
local scripts=debug.getinfo(1,"S").source:gsub("^@",""):match("^(.*[/\\])")
package.path=scripts.."?.lua;"..package.path
local function log(message)
    print("[PukeyNative] "..message.."\n")
    local f=io.open(scripts.."../bridge/native.log","a")
    if f then f:write(os.date("%H:%M:%S "),message,"\n");f:close() end
end
local lobby=require("lobby")
lobby.start(log,scripts)
require("menu").start(log,function(title) lobby.open(title) end)
