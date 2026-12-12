-- Follow the original result widget. Its arrays contain example drinks until
-- Show Result runs, so never publish them on construction or during a peek.
local M={}
local path="/Game/Bacchus/Art/UI/MainGame/DrinkResult/WB_MainGame_DrinkResult.WB_MainGame_DrinkResult_C"
local function valid(o) return o and o:IsValid() end

function M.clear()
    if valid(M.view) then M.view:RemoveFromParent() end
    M.view=nil
    M.displayed={}
    M.source=nil
    M.pending={}
    M.data=nil
end

function M.begin(g,counts)
    M.clear()
    M.data={turn=g.CurrentTurn,host={before=g.Player.DrinkerStatus.AlcoholCurrent,count=counts[1]},
        guest={before=g.Bartender.DrinkerStatus.AlcoholCurrent,count=counts[2]}}
end

function M.reveal(view,side)
    if not M.data or view:GetClass():GetFName():ToString()~="WB_MainGame_DrinkResult_C" then return end
    M.source=view
    M.pending[side]=true
end

function M.capture(turn)
    local data=M.data
    if not data or data.turn~=turn then return end
    if valid(M.source) then
        for side in pairs(M.pending) do
            local field=side=="host" and "Drinked Player" or "Drinked Fam"
            local drinks={}
            for _,drink in ipairs(require("contexts").array(M.source:GetPropertyValue(field))) do
                if valid(drink) and #drinks<data[side].count then
                    drinks[#drinks+1]={id=drink.DrinkID,power=side=="host" and drink.ResultAlcohol or drink.FinalAlcohol}
                end
            end
            data[side].drinks=drinks
            M.pending[side]=nil
        end
    end
    return data
end

local function showSide(view,role,drinks,load)
    if not drinks or #drinks==0 or M.displayed[role] then return end
    for i=1,math.min(2,#drinks) do
        local record=drinks[i]
        local index=i==1 and "00" or "01"
        local image=view["Image_Drink_"..role.."_"..index]
        image:SetBrushFromTexture(load("drink",record.id).Icon,false)
        image:SetVisibility(3)
        view["Show Number Imager"](view,view["Number"..role..index],record.power)
    end
    view:PlayAnimation(view["FadeIn_"..role],0,1,0,1,false)
    M.displayed[role]=true
end

function M.project(data,pc,load)
    if not data or not (data.guest.drinks or data.host.drinks) then
        if M.view then M.clear() end
        return
    end
    if M.turn~=data.turn or not valid(M.view) then
        M.clear()
        local _,found,loaded=LoadAsset(path)
        assert(found and loaded,"原版饮酒结算界面无法加载")
        M.view=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary"):Create(pc,StaticFindObject(path),pc)
        M.view:AddToPlayerScreen(20)
        M.view:SetVisibility(3)
        M.turn=data.turn
    end
    showSide(M.view,"Player",data.guest.drinks,load)
    showSide(M.view,"Fam",data.host.drinks,load)
end

function M.score(value,seat)
    if seat==2 then
        return string.format("左侧  %d / %d     右侧  %d / %d",value.opponent.alcohol,value.opponent.limit,value.you.alcohol,value.you.limit)
    end
    local mine=seat==0 and value.opponent or value.you
    local theirs=seat==0 and value.you or value.opponent
    return string.format("你  %d / %d     对方  %d / %d",mine.alcohol,mine.limit,theirs.alcohol,theirs.limit)
end

function M.label(value,seat)
    local data=value.settlement
    if not data then return "正在结算…" end
    if data.host.drinks or data.guest.drinks then
        local function delta(side,status)
            if side.count==0 then return "跳过" end
            if not side.drinks then return "结算中" end
            return string.format("%+d",status.alcohol-side.before)
        end
        local host=delta(data.host,value.opponent)
        local guest=delta(data.guest,value.you)
        if seat==2 then return "醉酒度变化   左侧 "..host.."    右侧 "..guest end
        return "醉酒度变化   你 "..(seat==0 and host or guest).."    对方 "..(seat==0 and guest or host)
    end
    if seat==2 then
        if data.host.count==0 then return "左侧跳过饮酒" end
        if data.guest.count==0 then return "右侧跳过饮酒" end
        if data.motion=="drink" then
            if data.host.count==2 then return "左侧双杯饮酒" end
            if data.guest.count==2 then return "右侧双杯饮酒" end
        end
    end
    local own=seat==0 and data.host or data.guest
    if own.count==0 then return seat==2 and "右侧跳过饮酒" or "你跳过饮酒，等待对方结算" end
    if data.motion=="drink" then return own.count==2 and "双杯饮酒" or "正在饮酒" end
    if data.motion=="cheer" then return "碰杯" end
    if data.drinking or value.camera==2 then return "正在计算醉酒度…" end
    return "选杯完成，准备结算"
end
return M
