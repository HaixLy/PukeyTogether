-- Public rule projection and the opponent-relative special-drink value.
local M={}
local function valid(o)return o and o:IsValid() end
-- These native abilities operate on the one hand currently in PlayerProgress.
-- The initial rule application already resolved them for the host.
local handEffects={
    [7]="/Script/Bacchus.BCS_FamSkillAbility_ChangeAllTricksRandom",
    [12]="/Script/Bacchus.BCS_FamSkillAbility_LockRandomTrickType",
    [15]="/Game/Bacchus/Gameplay/MainGame/SkillItem/Skill/Ability/FamSkilllAbility/GA_FamSkillEffect_Hangover.GA_FamSkillEffect_Hangover_C",
    [18]="/Script/Bacchus.BCS_FamSkillAbility_SealRandomTricks"
}
function M.assetId(item)
    local name=item:GetFName():ToString()
    return name=="DA_FamSkillItem_Deck" and "Deck" or tonumber(name:match("^DA_FamSkillItem_(%d+)$"))
end
function M.capture(g)
    local ids={}
    for _,item in ipairs(require("contexts").array(g.CurrentFamSkills)) do
        local id=M.assetId(item);if id then ids[#ids+1]=id end
    end
    if #ids==0 and valid(g.CurrentFamSkill) then local id=M.assetId(g.CurrentFamSkill);if id then ids[1]=id end end
    return {skills=ids,gauge=g.FamRuleGauge,maximum=g:GetFamRuleGaugeMax()}
end
function M.applyGuestHand(g)
    if M.handTurn~=g.CurrentTurn then
        M.handTurn=g.CurrentTurn
        M.applied={}
    end
    local library=StaticFindObject("/Script/Bacchus.Default__BCS_AbilitySystemFunctionLibrary")
    for _,id in ipairs(M.capture(g).skills) do
        local path=handEffects[id]
        if path and not M.applied[id] then
            local ability=StaticFindObject(path)
            if not valid(ability) and id==15 then
                LoadAsset(path)
                ability=StaticFindObject(path)
            end
            assert(valid(ability),"未找到手牌规则 "..id)
            M.applied[id]=true
            library:GiveAbilityAndActivateOnceWithEventData(g.MainGameDirector.AbilitySystem,ability,{},0,-1)
        end
    end
end
function M.project(g,value)
    if not value then return end
    local signature=table.concat(value.skills,",")..":"..value.gauge
    if M.signature==signature then return end;M.signature=signature
    local items={}
    for _,id in ipairs(value.skills) do
        assert(id=="Deck" or type(id)=="number" and id>=0 and id<10000,"无效规则")
        local name=id=="Deck" and "DA_FamSkillItem_Deck" or string.format("DA_FamSkillItem_%04d",id)
        local item,found,loaded=LoadAsset("/Game/Bacchus/Gameplay/MainGame/SkillItem/FamSkill/"..name.."."..name)
        assert(found and loaded,"原版规则资产无法加载");items[#items+1]=item
    end
    g.CurrentFamSkills=items;g.CurrentFamSkill=items[1] or nil;g.FamRuleGauge=value.gauge
    g.OnChangedFamRuleGauge:Broadcast(value.gauge,value.maximum)
    local library=StaticFindObject("/Script/Bacchus.Default__BCS_FamRuleUILibrary")
    for _,view in ipairs(FindAllOf("WB_MainGame_CurrentFamRule_C") or {}) do
        if not view:GetFName():ToString():match("^Default__") then library:ApplyCurrentFamSkillsToHud(view) end
    end
end
function M.prepareSettlement(g,glasses)
    -- Freeze both opponent values before either native drink animation updates
    -- alcohol; vanilla's fixed Bartender reference would copy the guest itself.
    local player=g.Player.DrinkerStatus.AlcoholCurrent
    local bartender=g.Bartender.DrinkerStatus.AlcoholCurrent
    for _,glass in ipairs(glasses or {}) do
        if valid(glass) and valid(glass.SelectedBy) and glass.DrinkData.bAlcoholFollowsBartender then
            local data=g:MakeDuplicatedDrinkDataAsset(glass.DrinkData)
            data.bAlcoholFollowsBartender=false
            data.Alcohol=glass.SelectedBy:GetAddress()==g.Player:GetAddress() and bartender or player
            data.DefaultAlcohol=data.Alcohol;glass.DrinkData=data;glass["Update Text"](glass)
        end
    end
end
function M.reset()
    M.signature=nil
    M.handTurn=nil
    M.applied=nil
end
return M
