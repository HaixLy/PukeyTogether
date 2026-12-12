-- Original in-battle choice and coin widgets, executed only by the host.
local M={serial=0,nonce=string.format("%08X",math.random(0,0x7fffffff))}
local text=require("native_text").string
local menu=require("menu")
local choices="/Game/Bacchus/Art/UI/Choice/"
local coinRoot="/Game/Bacchus/Art/UI/MainGame/CoinFlip/"
local coinPressed="BndEvt__WB_CoinFlip_Button_24_K2Node_ComponentBoundEvent_0_OnButtonPressedEvent__DelegateSignature"
local pairPressed={
 "BndEvt__WB_Choise_NavButtonLeft_K2Node_ComponentBoundEvent_7_OnPressedEvent__DelegateSignature",
 "BndEvt__WB_Choise_NavButtonRight_K2Node_ComponentBoundEvent_6_OnPressedEvent__DelegateSignature"}
local function valid(o)return o and o:IsValid() end
local function visible(o)return valid(o) and o:IsInViewport() end
local function first(name)
    -- Administration uses the same native list widget as card events. Its
    -- choices must stay local and must never replace the live table event.
    local modal=require("room").focus()
    for _,view in ipairs(FindAllOf(name) or {}) do
        if visible(view) and (not modal or modal:GetAddress()~=view:GetAddress()) then return view end
    end
end
local function labels(view)
    local result={}
    for _,button in ipairs(require("contexts").array(view.ChoiceButtons)) do
        result[#result+1]=text(button.ComponentText)
    end
    return result
end
local function create(pc,path)
    local _,found,loaded=LoadAsset(path);assert(found and loaded,"原版事件界面无法加载")
    return StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary"):Create(pc,StaticFindObject(path),pc)
end
local function inputProxy(pc)
    if not valid(M.input) then
        local instance=StaticFindObject("/Script/Engine.Default__GameplayStatics"):GetGameInstance(pc)
        local path="/Game/Bacchus/Gameplay/Character/Fam/Ability/GA_Fam_SelectGlass.GA_Fam_SelectGlass_C"
        M.input=StaticConstructObject(StaticFindObject(path),instance,FName("PvpCoinInput_"..os.time()),0xC0)
    end
    return M.input
end
local function detachSource()
    if M.source and valid(M.source.view) and M.source.data and M.source.data.kind=="coin" and valid(M.input) then
        M.source.view.Button_24.OnPressed:Remove(M.input,"K2_ActivateAbility")
    end
    M.source=nil
end
function M.capture(actor,publicActor,deckAbility)
    local view=first("WB_CoinFlipResult_C");local kind="coin_result"
    if not view then view=first("WB_CoinFlip_C");kind="coin" end
    if not view then view=first("BCS_ChoiceListWidget");kind="list" end
    if not view then view=first("WB_Choise_C");kind="pair" end
    if not view then detachSource();return end
    local data={kind=kind,actor=actor,labels={}}
    if kind=="pair" then
        if publicActor then data.actor=publicActor() or actor end
        data.labels={text(view.Text_Left),text(view.Text_Right)}
        data.money=view.UseMoney;data.cost=view.UseMoneyCount
        if valid(deckAbility) then
            data.reroll=deckAbility.RerollCount
            data.cost=deckAbility.RerollCost
        end
        data.money_right=view.UseMoneyRight;data.cost_right=view.UseMoneyCountRight
        data.proposals={}
        for _,proposal in ipairs(FindAllOf("WB_MainGame_SuggestFamRule_C") or {}) do
            if visible(proposal) and valid(proposal:GetPropertyValue("Skill Item Data")) then
                data.proposals[#data.proposals+1]=require("rules").assetId(proposal:GetPropertyValue("Skill Item Data"))
            end
        end
        -- The partner can use the native library's generic dialog class rather
        -- than WB_MainGame_SuggestFamRule. Read its semantic ID from that same
        -- library, instead of depending on the presentation widget's class.
        if #data.proposals==1 then
            local partner=StaticFindObject("/Script/Bacchus.Default__BCS_FamRuleUILibrary"):GetSuggestedFamSkillPartnerID(FindFirstOf("PlayerController"))
            if type(partner)=="number" and partner>0 and partner~=data.proposals[1] then data.proposals[2]=partner end
        end
        data.proposal=data.proposals[1]
    elseif kind=="list" then data.labels=labels(view)
    elseif kind=="coin" then
        local current,maximum={},{};view:GetCurrentFlipbookFrame(current,maximum)
        data.frame=current.Current or 0;data.frames=maximum.Max or current.Max or view.WB_PaperFlipbook_C_0.FlipbookAnimation:GetNumFrames()
        data.animation=view.CoinFlipAnimation
    else data.front=view.IsFront;data.actor=-1 end
    local signature=table.concat({kind,view:GetAddress(),table.concat(data.labels,"\n"),
        table.concat(data.proposals or {},","),tostring(data.cost),tostring(data.cost_right),
        tostring(data.reroll),M.priceRevision or 0},":")
    if not M.source or M.source.signature~=signature then
        detachSource()
        M.serial=M.serial+1;M.source={view=view,signature=signature,id="event-"..M.nonce.."-"..M.serial}
        if kind=="coin" then
            view.Button_24:SetVisibility(0)
            view.Button_24.OnPressed:Add(inputProxy(FindFirstOf("PlayerController")),"K2_ActivateAbility")
        end
    end
    data.id=M.source.id;M.source.data=data
    if M.source.consumed then data.actor=-1 end
    view:SetIsEnabled(data.actor==0)
    return data
end
function M.apply(action)
    local source=M.source
    assert(source and not source.consumed and visible(source.view) and source.id==action.event_id,"特殊事件已变化，请等待同步")
    local data=source.data;local view=source.view
    if data.kind=="pair" then
        local name=assert(pairPressed[action.choice+1],"事件选项无效")
        local cost=action.choice==0 and data.money and data.cost or action.choice==1 and data.money_right and data.cost_right or 0
        assert(require("contexts").session.original.CurrentCoins>=cost,"金币不足，不能选择该选项")
        source.consumed=true;view[name](view)
    elseif data.kind=="list" then
        assert(action.choice<#data.labels,"事件选项不存在")
        source.consumed=true;view.OnChoiceSelected:Broadcast(action.choice)
    elseif data.kind=="coin" then
        assert(action.choice==0,"硬币操作无效")
        if action.frame~=nil then
            assert(action.frame>=0 and action.frame<=data.frames,"硬币动画已变化")
            view.WB_PaperFlipbook_C_0.Counter=action.frame
        end
        source.consumed=true;view[coinPressed](view)
        local pc=FindFirstOf("PlayerController")
        local global=StaticFindObject("/Script/Engine.Default__SubsystemBlueprintLibrary"):GetWorldSubsystem(pc,StaticFindObject("/Script/Bacchus.BCS_GlobalAbilitySystem"))
        global:SendGameplayEventToAll({TagName=FName("Bacchus.Input.Next")},{})
    else error("事件正在展示结果") end
end
function M.clear()
    detachSource()
    if valid(M.view) and M.current and M.current.kind=="coin" and valid(M.input) then M.view.Button_24.OnPressed:Remove(M.input,"K2_ActivateAbility") end
    if valid(M.view) then M.view:RemoveFromParent() end
    for _,proposal in ipairs(M.proposalViews or {}) do if valid(proposal) then proposal:RemoveFromParent() end end
    M.view=nil;M.current=nil;M.proposalViews={}
end
function M.owns(view)return valid(M.view) and M.view:GetAddress()==view:GetAddress() end
function M.focus(seat)return seat==1 and M.view or M.source and M.source.view end
function M.update(event,pc,seat)
    if not event then M.clear();return end
    if not M.current or M.current.id~=event.id then
        M.clear();M.current=event
        local path=event.kind=="pair" and choices.."WB_Choise.WB_Choise_C" or
            event.kind=="list" and choices.."WB_ChoiseSimple.WB_ChoiseSimple_C" or
            coinRoot..(event.kind=="coin" and "WB_CoinFlip.WB_CoinFlip_C" or "WB_CoinFlipResult.WB_CoinFlipResult_C")
        local view=create(pc,path);M.view=view
        local proposals=event.proposals or (event.proposal and {event.proposal}) or {}
        for index,proposal in ipairs(proposals) do
            local name=proposal=="Deck" and "DA_FamSkillItem_Deck" or string.format("DA_FamSkillItem_%04d",proposal)
            local asset,found,loaded=LoadAsset("/Game/Bacchus/Gameplay/MainGame/SkillItem/FamSkill/"..name.."."..name)
            assert(found and loaded,"事件规则资产无法加载")
            local display=create(pc,"/Game/Bacchus/Art/UI/MainGame/FamRule/WB_MainGame_SuggestFamRule.WB_MainGame_SuggestFamRule_C")
            display:SetPropertyValue("Skill Item Data",asset);display:AddToPlayerScreen(55);display:SetVisibility(3)
            display:SetRenderTranslation({X=0,Y=(index-#proposals)*240})
            M.proposalViews[#M.proposalViews+1]=display
        end
        if event.kind=="pair" then
            view.Text_Left=FText(event.labels[1]);view.Text_Right=FText(event.labels[2])
            view.UseMoney=event.money;view.UseMoneyCount=event.cost
            view.UseMoneyRight=event.money_right;view.UseMoneyCountRight=event.cost_right
        elseif event.kind=="list" then
            local values={};for _,label in ipairs(event.labels) do values[#values+1]=FText(label) end
            view:SetChoices(values)
        elseif event.kind=="coin" then
            view.CoinFlipAnimation=event.animation
            view.Button_24.OnPressed:Add(inputProxy(pc),"K2_ActivateAbility")
        else view.IsFront=event.front end
        view:AddToPlayerScreen(1050)
        if seat==2 and (event.kind=="pair" or event.kind=="list") then view:SetVisibility(1) end
        if event.kind=="coin" then view.Button_24:SetVisibility(0) end
        ExecuteInGameThreadWithDelay(50,function()
            if M.view~=view or not valid(view) then return end
            local buttons=event.kind=="pair" and {view.NavButtonLeft,view.NavButtonRight} or
                event.kind=="list" and require("contexts").array(view.ChoiceButtons) or {}
            for index,button in ipairs(buttons) do menu.bind(button,function()
                if M.current and M.current.id==event.id and event.actor==seat then M.send({event_id=event.id,choice=index-1}) end
            end) end
        end)
    end
    if valid(M.view) then
        M.view:SetIsEnabled(event.actor==seat)
        if event.kind=="coin" then M.view.WB_PaperFlipbook_C_0.Counter=event.frame end
    end
end
function M.activation(object)
    if not valid(M.input) or object:GetAddress()~=M.input:GetAddress() then return false end
    if M.source and not M.source.consumed and M.source.data.actor==0 and M.source.data.kind=="coin" then
        local frame=M.source.view.WB_PaperFlipbook_C_0.Counter
        M.apply({event_id=M.source.id,choice=0,frame=frame})
        return true
    end
    if valid(M.view) and M.current and M.current.kind=="coin" and M.current.actor==1 then
        local frame=M.view.WB_PaperFlipbook_C_0.Counter
        M.send({event_id=M.current.id,choice=0,frame=(M.current.frames or 0)>0 and frame<=M.current.frames and frame or nil})
    end
    return true
end
function M.setup(send)
    -- Consecutive offers can share the widget, labels, and even the price.
    RegisterCustomEvent("Update Use Money Count",function(context)
        if M.source and valid(M.source.view) and M.source.view:GetAddress()==context:get():GetAddress() then
            M.priceRevision=(M.priceRevision or 0)+1
        end
    end)
    M.send=send
    RegisterCustomEvent(coinPressed,function(context)
        if valid(M.view) and context:get():GetAddress()==M.view:GetAddress() and M.current and M.current.actor==1 then
            local frame=M.view.WB_PaperFlipbook_C_0.Counter
            M.send({event_id=M.current.id,choice=0,frame=(M.current.frames or 0)>0 and frame<=M.current.frames and frame or nil})
        end
    end)
end
function M.inspect()return {visible=visible(M.view),current=M.current,source=M.source and M.source.data} end
return M
