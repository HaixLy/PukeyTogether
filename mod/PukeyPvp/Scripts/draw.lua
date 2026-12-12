-- Only the authoritative widget is bound to the ability's OnFinishDraw.
-- Mirror its visual cues on the receiving seat without granting items twice.
local M={}
local contexts=require("contexts")
local path="/Game/Bacchus/Art/UI/MainGame/DrawCard/WB_MainGame_DrawCard.WB_MainGame_DrawCard_C"
local cues={"Change To Card","Start Draw","RequestFadeOut"}
local function valid(o) return o and o:IsValid() end

function M.clear()
    if valid(M.replica) then M.replica:RemoveFromParent() end
    M.replica=nil;M.key=nil;M.stage=0;M.source=nil;M.data=nil
end

local function attach(view)
    view:SetRenderOpacity(0)
    if valid(M.source) and M.source:GetAddress()==view:GetAddress() then return end
    local cards={}
    for i,item in ipairs(contexts.array(view:GetPropertyValue("Skill Item Datas V2"))) do
        local source=item.Source
        local drink=valid(source) and source:IsA("/Script/Bacchus.BCS_DrinkDataAsset") and source.DrinkID or nil
        cards[i]={id=item.SkillItemID,drink=drink}
    end
    if #cards==0 then return end
    M.source=view
    M.data={cards=cards,stage=0}
end

function M.setup(remoteDraw)
    RegisterCustomEvent("Construct",function(context)
        if not remoteDraw() then return end
        local view=context:get()
        if view:GetClass():GetFName():ToString()=="WB_MainGame_DrawCard_C" then attach(view) end
    end)
    for index,name in ipairs(cues) do
        RegisterCustomEvent(name,function(context)
            if not remoteDraw() then return end
            local view=context:get()
            if view:GetClass():GetFName():ToString()~="WB_MainGame_DrawCard_C" then return end
            attach(view)
            if M.data then
                M.data.stage=math.max(M.data.stage,index)
            end
        end)
    end
end

function M.capture()
    if not valid(M.source) then
        for _,view in ipairs(FindAllOf("WB_MainGame_DrawCard_C") or {}) do
            if view:IsInViewport() then attach(view);break end
        end
    end
    if not valid(M.source) or not M.source:IsInViewport() then return end
    M.source:SetRenderOpacity(0)
    M.source:SetVisibility(3)
    return M.data
end

function M.project(value,pc,progress,load)
    local data=value.draw
    if not data then
        if M.replica then M.clear() end
        return
    end
    if M.key~=value.sequence then
        M.clear()
        local _,found,loaded=LoadAsset(path)
        assert(found and loaded,"抽牌界面加载失败")
        local view=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary"):Create(pc,StaticFindObject(path),pc)
        local items={}
        for i,card in ipairs(data.cards) do
            local drink=card.drink and load("drink",card.drink) or nil
            items[i]=progress:MakeSkillItemInstance(load("card",card.id),drink)
        end
        view:SetPropertyValue("Skill Item Datas V2",items)
        view:AddToPlayerScreen(20);view:SetVisibility(3)
        M.replica=view;M.key=value.sequence
    end
    while M.stage<data.stage do
        M.stage=M.stage+1
        M.replica[cues[M.stage]](M.replica)
    end
end

function M.inspect()
    local view=M.source or M.replica
    if valid(view) then return {opacity=view:GetRenderOpacity(),visible=view:IsInViewport(),stage=M.data and M.data.stage or M.stage} end
end
return M
