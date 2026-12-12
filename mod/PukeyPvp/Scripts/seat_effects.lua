-- Original Player-only skip effects belong to the human who cast the card.
local M={skipped={false,false}}
-- The host's native turn cleanup only ages cards in the live hand. Record
-- guest instances before settlement so replacement cards keep their full life.
function M.beforeDrinks(session,turn,items)
    if session.expiryTurn==turn then return end
    session.expiryTurn=turn
    session.timedCards={}
    for _,item in ipairs(items) do
        if item.bAutoRemove and item.AutoRemoveRemainTurn>0 then
            session.timedCards[item:GetAddress()]=item.AutoRemoveRemainTurn
        end
    end
end
function M.beforeDraw(session,guest,items)
    local timed=session.timedCards
    if not timed then return end
    session.timedCards=nil
    for _,item in ipairs(items) do
        local previous=timed[item:GetAddress()]
        if previous and item.bAutoRemove then
            local left=math.min(previous-1,item.AutoRemoveRemainTurn)
            if left<=0 then guest:RemoveCurrentSkillItem(item)
            else item.AutoRemoveRemainTurn=left end
        end
    end
end
function M.reset()M.skipped={false,false};M.breakOwner=nil end
function M.noteBreak(seat)M.breakOwner=seat end
function M.finishBreak(tagged,clearNativePlayerSkip)
    if tagged and M.breakOwner then
        M.skipped[M.breakOwner]=true
        if M.breakOwner==2 then clearNativePlayerSkip() end
    end
    M.breakOwner=nil
end
return M
