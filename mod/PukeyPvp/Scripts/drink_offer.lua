-- Only the three bottles already displayed on the public board are shared.
-- Never send the rest of DrinkDeck or an association with shuffled cup IDs.
local M={}
local bonusPath="/Game/Bacchus/Art/UI/MainGame/WB_MainGame_DrinkDeckBonus.WB_MainGame_DrinkDeckBonus_C"
local function valid(o) return o and o:IsValid() end
function M.capture()
    local board=FindFirstOf("BP_DrinkBoard_C")
    if not valid(board) then return end
    local options=require("contexts").array(board:GetPropertyValue("Drink Options"))
    if #options~=3 then return end
    local offer={}
    for i,drink in ipairs(options) do
        if not valid(drink) then return end
        offer[i]={id=drink.DrinkID,alcohol=drink.Alcohol,final=drink.FinalAlcohol,tp=drink.TP}
    end
    return offer
end
function M.clear()
    if valid(M.bonus) then M.bonus:RemoveFromParent() end
    if valid(M.board) then M.board:Hide() end
    M.board=nil
    M.bonus=nil
    M.key=nil
end
function M.project(value,g,pc,load)
    local offer=value.drink_offer
    if not offer or #offer~=3 then
        if M.key then M.clear() end
        return
    end
    local keys={value.turn}
    for _,record in ipairs(offer) do
        keys[#keys+1]=table.concat({record.id,record.alcohol,record.final,record.tp},":")
    end
    local key=table.concat(keys,"/")
    if M.key==key and valid(M.board) then return end
    local board=FindFirstOf("BP_DrinkBoard_C")
    if not valid(board) then return end
    local items={}
    for i,record in ipairs(offer) do
        local item=g:MakeDuplicatedDrinkDataAsset(load("drink",record.id))
        item.Alcohol=record.alcohol
        item.FinalAlcohol=record.final
        item.TP=record.tp
        items[i]=item
    end
    if valid(M.bonus) then M.bonus:RemoveFromParent() end
    g.DrinkDeck=items
    board:Show()
    M.board=board
    M.key=key
    local _,found,loaded=LoadAsset(bonusPath)
    if found and loaded then
        M.bonus=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary"):Create(pc,StaticFindObject(bonusPath),pc)
        M.bonus:AddToPlayerScreen(20)
        M.bonus:SetVisibility(3)
    end
end
return M
