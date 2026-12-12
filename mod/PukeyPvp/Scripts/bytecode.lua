-- Local room agent validates the exact game hash and the original entry bytes.
-- Only this Blueprint's allocated script buffer is temporarily deferred.
local M={saved={},callbacks={},counter=0,nonce=string.format("%08X",math.random(0,0x7fffffff))}
local entry="/Game/Bacchus/Gameplay/Character/Fam/Ability/GA_Fam_SelectGlass.GA_Fam_SelectGlass_C:K2_ActivateAbility"
local function request(command,callback)
    M.counter=M.counter+1
    command.request_id="native-adapter-"..M.nonce.."-"..os.time().."-"..M.counter
    if callback then M.callbacks[command.request_id]=callback end
    require("lobby").request(command)
end
function M.pause(path,expectedSize,callback)
    assert(path==entry and expectedSize==18,"Unsupported original entry point")
    assert(not M.saved[path],"Entry point already adapted")
    local f=StaticFindObject(path);assert(f:IsValid(),"Original selector unavailable")
    -- Callers wait for restoration acknowledgement before unloading this world.
    M.saved[path]=f
    request({type="defer_ai",entry=path,address=string.format("0x%X",f:GetAddress())},callback)
end
function M.restore(path,callback)
    if not M.saved[path] then if callback then callback() end;return end
    M.restoreAll(callback)
end
function M.restoreAll(callback)
    -- The agent retains restoration data across a development Lua reload.
    if M.restoring then if callback then M.restoring[#M.restoring+1]=callback end;return end
    M.restoring={};if callback then M.restoring[1]=callback end
    request({type="restore_ai"},function()
        M.saved[entry]=nil
        local callbacks=M.restoring;M.restoring=nil
        for _,done in ipairs(callbacks) do done() end
    end)
end
function M.poll(value)
    if not value then return end
    for _,event in ipairs(value.events or {}) do
        if event.event=="adapter_ready" or event.event=="command_failed" then
            local callback=M.callbacks[event.request_id]
            if callback then
                M.callbacks[event.request_id]=nil
                if event.error then error("原版适配失败："..event.error) end
                callback(event)
            end
        end
    end
end
function M.probe(log)
    local path=entry:match("^(.-):")
    local _,found,loaded=LoadAsset(path);assert(found and loaded,"Cannot load original selector")
    M.pause(entry,18,function()
        M.restore(entry,function() log("Original AI entry point deferred and restored; game assets unchanged") end)
    end)
end
return M
