-- A single presentation rule for the native host and the remote client.
local M={}
function M.canPick(value,cup)
    return not not (not value.watching and value.actor==1 and value.winner==nil and not value.special_event
        and (value.normal_pick or value.selecting) and cup and cup.selectable
        and cup.on_board and not cup.hidden and cup.selected_by<0)
end
function M.handVisible(value,seat)
    if not value or value.watching or value.actor~=seat or value.winner~=nil or value.normal_pick or value.selecting or value.skill_busy or value.skill_visual or value.special_event then return false end
    local phase=value.phase or ""
    return not not (value.discard or phase:find("SelectTrickCard") or phase:find("ChoiseSkillItem"))
end
function M.skillTarget(value,cup)
    return not not (value.selecting and not value.normal_pick and cup.selectable and cup.selected_by<0)
end
function M.holdVisible(value,seat)
    if not value.normal_pick or value.actor==seat then return false end
    for _,cup in ipairs(value.glasses or {}) do if cup.selected_by==seat then return true end end
    return false
end
return M
