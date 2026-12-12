-- Projection must not invoke native pickup logic on behalf of another player.
local M={}
local function valid(o)return o and o:IsValid() end
function M.apply(glass,record,owner,value)
    local unclaimed=record.selected_by<0
    local rollback=unclaimed and (valid(glass.SelectedBy) or glass.IsSelected)
    if unclaimed then
        if valid(glass.SelectedBy) then glass:Deselect() end
        if rollback then
            glass.IsSelected=false;glass.IsFocused=false
            local sprite=glass.PaperFlipbook_Glass
            if valid(sprite) then
                sprite.OnFinishedPlaying:Remove(glass,"FinishedPickAnimation")
                sprite:SetFlipbook(glass:GetPropertyValue("Flipbook Loop"))
                sprite:SetLooping(true);sprite:Play()
            end
        end
    else glass.SelectedBy=owner end
    glass.WaitSelectForSkill=require("interaction").skillTarget(value,record)
    glass:SetActorHiddenInGame(record.hidden or record.selected_by==1)
    glass:SetActorEnableCollision(not value.watching and not record.hidden and unclaimed and not not record.on_board)
    return rollback
end
return M
