-- Multiplayer screens use the game's existing choice and confirm widgets.
local M={}
local menu=require("menu")
local log
local actions
local owner,dialog,standalone
local lobbyKey,editNav
local function valid(o) return o and o:IsValid() end
local function closeDialog()
    lobbyKey=nil
    local parent=owner
    if valid(editNav) then
        editNav:SetAllowAllMenuInput(true)
        if valid(dialog) then editNav:SetActiveWidget(dialog) end
    end
    editNav=nil
    if valid(dialog) then
        if not standalone then dialog:ReturnToParent(false,0) end
        dialog:RemoveFromParent()
    end
    dialog=nil;standalone=false
    if valid(parent) then
        parent:SetIsEnabled(false)
        -- Wait for the mouse release before making the title interactive again.
        ExecuteInGameThreadWithDelay(160,function()
            if valid(parent) and not valid(dialog) then parent:SetIsEnabled(true) end
        end)
    end
end
function M.start(logger,handlers)
    log=logger;actions=handlers
    -- Development hot reload must not leave an unbound modal over the title.
    for _,widget in ipairs(FindAllOf("WB_ChoiseSimple_C") or {}) do
        pcall(function()
            local ours=false
            widget.ChoiceButtons:ForEach(function(_,value)
                local label=value:get().ComponentText:ToString()
                if label=="创建房间" or label=="局域网开房" or label=="异地开房" or label=="房间信息" then ours=true end
            end)
            if ours then widget:ReturnToParent(false,0);widget:RemoveFromParent() end
        end)
    end
end
function M.close() closeDialog();owner=nil end
function M.focus()return valid(dialog) and dialog or nil end
function M.message(title,body,yes,no,onAnswer,waitingText)
    closeDialog();owner=title
    local path="/Game/Bacchus/Art/UI/Setting/WB_Setting_Confirm.WB_Setting_Confirm_C"
    local _,found,loaded=LoadAsset(path)
    assert(found and loaded,"Original confirm dialog is unavailable")
    local pc=FindFirstOf("PlayerController")
    local widgets=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary")
    dialog=widgets:Create(pc,StaticFindObject(path),pc)
    dialog.bAnswerOnClick=false
    dialog:SetMessage(FText(body))
    dialog.YesButton:SetText(FText(yes or "确定"))
    dialog.NoButton:SetText(FText(no or "返回"))
    local current=dialog
    menu.bind(dialog.YesButton,function()
        if current~=dialog then return end
        if waitingText then
            if not current.YesButton:GetIsEnabled() then return end
            current.YesButton:SetIsEnabled(false)
            current.YesButton:SetText(FText(waitingText))
        else closeDialog() end
        if onAnswer then onAnswer(true) end
    end)
    menu.bind(dialog.NoButton,function()
        if current~=dialog then return end
        closeDialog()
        if onAnswer then onAnswer(false) end
    end)
    if valid(owner) and owner:IsA("/Script/UINavigation.UINavWidget") then
        owner:GoToBuiltWidget(dialog,false,false,1000)
    else standalone=true;dialog:AddToPlayerScreen(1250) end
    if valid(owner) then owner:SetIsEnabled(false) end
    local nav=pc:GetComponentByClass(StaticFindObject("/Script/UINavigation.UINavPCComponent"))
    if valid(nav) then
        nav:SetAllowAllMenuInput(true)
        nav:SetActiveWidget(dialog)
    end
    widgets:SetInputMode_UIOnlyEx(pc,dialog.YesButton,0,true)
    return dialog
end
-- Use the original confirmation panel and the same editable controls as chat.
function M.serverAddress(value)
    local address=value:gsub("：",":"):gsub("。","."):gsub("%s+","")
    if address~="" and not address:find(":",1,true) then address=address..":38172" end
    return address
end
function M.direct(title,submit)
    local address,password
    local form=M.message(title,"加入服务器","连接","返回",function(yes)
        if not yes then M.open(title);return end
        local text=require("native_text").string
        local host=text(address:GetText()):match("^%s*(.-)%s*$")
        local secret=text(password:GetText())
        password:SetText(FText(""))
        submit(M.serverAddress(host),secret)
    end)
    local function control(kind,name)
        return StaticConstructObject(StaticFindObject("/Script/UMG."..kind),form.WidgetTree,FName(name),0x40)
    end
    local message=form.MessageText
    local parent=message:GetParent()
    local box=control("VerticalBox","ServerLayout")
    message:RemoveFromParent()
    parent:AddChild(box)
    box:AddChildToVerticalBox(message)
    local function field(name,hint,mask)
        local edit=control("EditableText",name)
        edit:SetFont(message.Font)
        edit:SetHintText(FText(hint))
        if mask then edit:SetIsPassword(true) end
        edit.ClearKeyboardFocusOnCommit=false
        box:AddChildToVerticalBox(edit)
        return edit
    end
    address=field("ServerAddress","IP:端口  例如 192.168.1.10:38172")
    password=field("ServerPassword","密码（可留空）",true)
    local pc=FindFirstOf("PlayerController")
    local widgets=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary")
    -- UINav otherwise returns focus to the first button after every keystroke.
    editNav=pc:GetComponentByClass(StaticFindObject("/Script/UINavigation.UINavPCComponent"))
    if valid(editNav) then
        editNav:SetAllowAllMenuInput(false)
        editNav:SetActiveWidget(nil)
    end
    ExecuteInGameThreadWithDelay(180,function()
        if form~=dialog or not valid(address) then return end
        widgets:SetInputMode_UIOnlyEx(pc,address,0,true)
        address:SetKeyboardFocus()
        local last=address
        LoopInGameThreadWithDelay(80,function()
            if form~=dialog or not valid(form) then return true end
            if password:HasKeyboardFocus() then last=password
            elseif address:HasKeyboardFocus() then last=address
            else last:SetKeyboardFocus() end
        end)
    end)
end
local function options(title,entries)
    closeDialog();owner=title
    local path="/Game/Bacchus/Art/UI/Choice/WB_ChoiseSimple.WB_ChoiseSimple_C"
    local _,found,loaded=LoadAsset(path);assert(found and loaded,"Original choice dialog is unavailable")
    local widgets=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary")
    local pc=FindFirstOf("PlayerController")
    dialog=widgets:Create(pc,StaticFindObject(path),pc)
    local texts={}
    for i,entry in ipairs(entries) do texts[i]=FText(entry[1]) end
    dialog:SetChoices(texts)
    if valid(owner) then
        owner:GoToBuiltWidget(dialog,false,false,1000)
        owner:SetIsEnabled(false)
    else
        standalone=true;dialog:AddToPlayerScreen(1200)
        local nav=pc:GetComponentByClass(StaticFindObject("/Script/UINavigation.UINavPCComponent"))
        if valid(nav) then nav:SetAllowAllMenuInput(true);nav:SetActiveWidget(dialog) end
    end
    widgets:SetInputMode_UIOnlyEx(pc,dialog,0,true)
    local current=dialog
    ExecuteInGameThreadWithDelay(50,function()
        if current~=dialog or not valid(current) then return end
        for i,button in ipairs(require("contexts").array(current.ChoiceButtons)) do
            local entry=entries[i]
            if entry then
                menu.bind(button,function()
                    if dialog~=current then return end
                    closeDialog()
                    if entry[2] then entry[2](title) end
                end)
            end
        end
    end)
end
local function name(id)
    if not id or id<0 then return "待加入" end
    local data=actions.data()
    return tostring(id+1).."号"..(data and data.owner_id==id and "房主" or "")
end
local function pair(data)
    return name(data.players[1]).." 对 "..name(data.players[2])
end
local settings
local function configure(title,change)
    actions.configure(change,function(data,error)
        if not valid(title) or not title:IsInViewport() then return end
        if error then M.message(title,error,"返回","关闭",function() M.open(title) end);return end
        M.message(title,"对战双方   "..pair(data).."\n房间 "..#data.members.." / "..data.capacity..
            "    酒量 "..data.alcohol_limit.."    手牌 "..data.hand_limit.."\n请上桌的两人重新准备。",
            "返回房间","继续设置",function(back) if back then M.open(title) else settings(title) end end)
    end)
end
local function paged(title,entries,back,page)
    page=page or 1
    local items={}
    for i=page,math.min(page+2,#entries) do items[#items+1]=entries[i] end
    if #entries>3 then
        items[#items+1]={"下一页",function() paged(title,entries,back,page+3>#entries and 1 or page+3) end}
    end
    items[#items+1]={"返回",back}
    options(title,items)
end
local function choose(title,first)
    local data=actions.data()
    if not data then return end
    local entries={}
    for _,member in ipairs(data.members) do
        local id=member.id
        if member.online and id~=first then
            local label=first and (name(first).." 对 "..name(id)) or ("甲方 · "..name(id))
            entries[#entries+1]={label,function()
                if first then configure(title,{players={first,id}}) else choose(title,id) end
            end}
        end
    end
    paged(title,entries,first and choose or settings)
end
local function limits(title,field,label,values)
    local entries={}
    for _,value in ipairs(values) do
        entries[#entries+1]={label.." "..value,function() configure(title,{[field]=value}) end}
    end
    paged(title,entries,settings)
end
local function contenders(title)
    local data=actions.data()
    if not data then return end
    if #data.members<2 then
        M.message(title,"请等待至少两名成员加入。","返回","关闭",function() settings(title) end)
        return
    end
    options(title,{{"指定两人",choose},{"随机抽两人",function() configure(title,{random=true}) end},{"返回",settings}})
end
settings=function(title)
    local data=actions.data()
    if not data or not data.owner then return end
    local capacities={}
    for i=math.max(2,#data.members),8 do capacities[#capacities+1]=i end
    options(title,{
        {"选人 · "..pair(data),contenders},
        {"人数上限 "..data.capacity,function() limits(title,"capacity","人数上限",capacities) end},
        {"酒量上限 "..data.alcohol_limit,function() limits(title,"alcohol_limit","酒量上限",{15,19,25,30}) end},
        {"基础手牌上限 "..data.hand_limit,function() limits(title,"hand_limit","基础手牌上限",{3,4,5,6}) end},
        {"返回",M.open}
    })
end
local function busyRoom(data)
    return data and (data.phase=="playing" or data.phase=="initializing")
end
function M.meshStatus(value)
    local status=value and value.mesh_status
    if type(status)=="string" and status~="" then return status end
end
local function inviteChoices(value)
    local data=value and value.room
    if not data then return {} end
    local mesh=value.mesh_invite
    if type(mesh)=="string" and mesh:match("^pukey%+mesh://%S+$") then
        return data.owner and {{label="异地邀请",invite=mesh,mesh=true}} or {}
    end
    -- Only the room creator can share an internet invite. The LAN address on
    -- an internet guest's room record is not a usable substitute.
    if M.meshStatus(value) then return {} end
    if data.owner and not data.dedicated and type(value.invite_choices)=="table" then
        local choices={}
        for _,choice in ipairs(value.invite_choices) do
            if type(choice)=="table" and type(choice.label)=="string" and choice.label~="" and
               type(choice.invite)=="string" and choice.invite:match("^pukey://%S+$") then
                choices[#choices+1]=choice
            end
        end
        return choices
    end
    -- Dedicated servers, LAN guests, and older bridges supply one address.
    if type(data.invite)=="string" and data.invite~="" and not data.invite:match("^pukey%+mesh://") then
        return {{label="房间地址",invite=data.invite}}
    end
    return {}
end
function M.inviteSummary(value)
    local choices=inviteChoices(value)
    if #choices==0 then return M.meshStatus(value) or "暂无可分享的房间地址。" end
    if choices[1].mesh then return M.meshStatus(value) or "异地邀请已就绪。","复制异地邀请" end
    if #choices==1 then return choices[1].invite,"复制房间地址" end
    return "可分享地址："..#choices.." 个","选择房间地址"
end
function M.copyInvite(title,value,back,done)
    local data=value and value.room
    if not data then return end
    local function current()
        local fresh=actions.state(true)
        local active=fresh and fresh.room
        if active and active.id==data.id and active.owner_id==data.owner_id and active.member==data.member
            and active.owner==data.owner and busyRoom(active)==busyRoom(data) then return fresh end
    end
    local function expired()
        M.message(title,"房间、房主或可用邀请已变化，请重新查看。","返回","关闭",function(yes)
            if yes then back(title) end
        end)
    end
    local choices=inviteChoices(value)
    local function copy(choice)
        for _,available in ipairs(inviteChoices(current())) do
            if available.invite==choice.invite then
                StaticFindObject("/Script/LowEntryExtendedStandardLibrary.Default__LowEntryExtendedStandardLibrary"):ClipboardSet(available.invite)
                log("Copied room invite at user's request")
                done(title,available.mesh)
                return
            end
        end
        expired()
    end
    if #choices==1 then copy(choices[1]);return end
    if #choices==0 or not current() then expired();return end
    local entries={}
    for _,choice in ipairs(choices) do
        entries[#entries+1]={choice.label,function() copy(choice) end}
    end
    paged(title,entries,back)
end
local function backToRoom(title)
    if valid(title) then M.open(title) else M.close() end
end
local function runAdmin(title,op,target,prompt)
    local original=actions.data()
    if not original or not original.owner then return end
    local function perform()
        if op=="transfer" then
            local value=actions.state(true)
            local data=value and value.room
            if not data or data.id~=original.id or data.owner_id~=original.owner_id
                or not data.owner or M.meshStatus(value) then return end
        end
        actions.manage({type="manage",op=op,target=target,room_id=original.id},function(data,err)
            if not data or data.id~=original.id or (not title and not busyRoom(data)) then return end
            if title and (not valid(title) or not title:IsInViewport() or busyRoom(data)) then return end
            local result=err
            if not result then
                if op=="transfer" then result="房主已转让给 "..(target+1).."号。\n"..(data.dedicated and "服务器地址保持不变。" or "邀请地址已更新，请使用房间信息中的新地址。")
                elseif op=="kick" then result="已移出 "..(target+1).."号，本房间不再接受该成员加入。"
                elseif op=="mute" then result=(target+1).."号已禁言。"
                else result=(target+1).."号已解除禁言。" end
            end
            M.message(title,result,data.owner and "继续管理" or "确定",title and "返回房间" or "返回对局",function(again)
                if again and data.owner then M.manage(title) else backToRoom(title) end
            end)
        end)
    end
    if not prompt then perform();return end
    M.message(title,prompt,"确认","取消",function(yes)
        if yes then perform() else M.manage(title) end
    end)
end
local function memberOptions(title,id)
    local value=actions.state()
    local data=value and value.room
    if not data or not data.owner then return end
    local target
    for _,m in ipairs(data.members) do if m.id==id then target=m end end
    if not target then M.manage(title);return end
    local label=name(id)
    local seated=data.players[1]==id or data.players[2]==id
    local entries={}
    entries[#entries+1]={(target.muted and "解除禁言 · " or "禁言 · ")..label,function()
        runAdmin(title,target.muted and "unmute" or "mute",id)
    end}
    if target.online and not M.meshStatus(value) then
        entries[#entries+1]={"转让房主 · "..label,function()
            runAdmin(title,"transfer",id,"将房主转让给 "..label..(data.dedicated and "？\n服务器地址和席位保持不变。" or "？\n所有人将自动连接新房主，房间地址会变化。"))
        end}
    end
    entries[#entries+1]={"移出房间 · "..label,function()
        local warning=seated and busyRoom(data) and "该玩家正在对战，本局将结束，不计胜负。\n" or ""
        runAdmin(title,"kick",id,"移出 "..label.."？\n"..warning.."该成员将无法再加入本房间。")
    end}
    entries[#entries+1]={"返回",M.manage}
    options(title,entries)
end
function M.manage(title)
    local value=actions.state()
    local data=value and value.room
    if not data or not data.owner then return end
    local entries={}
    if busyRoom(data) then
        entries[#entries+1]={"结束本局",function()
            runAdmin(title,"end",nil,"结束本局并返回房间？\n不计胜负，保留房间成员与设置。")
        end}
    end
    for _,member in ipairs(data.members) do
        local id=member.id
        if id~=data.member then
            local role=id==data.players[1] and "甲方" or id==data.players[2] and "乙方" or "观众"
            entries[#entries+1]={name(id).." · "..role..(member.muted and " · 禁言" or "")..(member.online and "" or " · 离线"),
                function() memberOptions(title,id) end}
        end
    end
    if busyRoom(data) then
        local _,copyLabel=M.inviteSummary(value)
        if copyLabel then
            entries[#entries+1]={copyLabel,function()
                M.copyInvite(title,value,M.manage,function(t,mesh)
                    M.message(t,mesh and "已复制异地邀请。" or "已复制当前房间地址。","继续管理","返回对局",
                        function(again) if again then M.manage(t) end end)
                end)
            end}
        end
    end
    if #entries==0 then
        M.message(title,"暂无其他成员。","返回房间","关闭",function(yes) if yes then backToRoom(title) end end)
    else paged(title,entries,backToRoom) end
end
local function signature(data)
    return table.concat({data.revision,data.owner_id,data.seat,#data.members,tostring(data.ready[1]),tostring(data.ready[2])},"/")
end
function M.refresh(data)
    if not lobbyKey or not valid(dialog) or not dialog:IsInViewport() then return end
    if not data or data.phase=="initializing" or data.phase=="playing" then M.close();return end
    if signature(data)~=lobbyKey and valid(owner) then M.open(owner) end
end
function M.open(title)
    local data=actions.data()
    if not data then
        options(title,{{"局域网开房",actions.host},{"异地开房",actions.hostMesh},{"加入服务器",actions.direct},
            {"剪贴板加入房间",actions.join},{"返回"}})
        return
    end
    local entries={}
    if data.seat<2 then
        local label=data.ready[data.seat+1] and "已准备" or "准备开始"
        entries[1]={label.." · "..name(data.member),function(t) actions.ready(t,data.revision) end}
    end
    if data.owner then
        entries[#entries+1]={"房间设置",settings}
        entries[#entries+1]={"房主管理",M.manage}
    end
    entries[#entries+1]={data.seat==2 and ("观战 · "..name(data.member)) or ("房间信息 "..#data.members.."/"..data.capacity),actions.info}
    entries[#entries+1]={"离开房间",actions.leave}
    entries[#entries+1]={"返回"}
    options(title,entries)
    lobbyKey=signature(data)
end
return M
