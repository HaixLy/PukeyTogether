-- The native public dialogs always read the active progress object. Lend
-- them only the chooser's purse, keeping drinkers and private hands in place.
local M={}
local deck="GA_MainGameState_PlayDrinkToBoard_C"
local rules="GA_MainGameState_SuggestChangeRules_C"

function M.sync(session)
    local window=session.choice
    if not window then return end
    local current=window.progress.CurrentCoins
    local reward=window.phase==deck and math.max(0,current-window.balance) or 0
    if window.actor==1 then
        window.guest.CurrentCoins=current
        window.hostBalance=window.hostBalance+reward
    elseif reward>0 then
        window.guest.CurrentCoins=window.guest.CurrentCoins+reward
    end
    window.balance=current
    return window.actor
end

function M.close(session)
    if not session or not session.choice then return end
    M.sync(session)
    local window=session.choice
    if window.actor==1 then window.progress.CurrentCoins=window.hostBalance end
    session.choice=nil
end

function M.open(session,progress,phase,turn)
    if phase~=deck and phase~=rules then return end
    if session.choice then return M.sync(session) end
    assert(progress.active==1,"公共选项出现时手牌上下文异常")
    local actor=(session.firstPlayer+turn)%2
    if phase==rules then
        -- Empty rule checks do not consume the other player's next proposal.
        actor=session.nextProposal or (1-session.firstPlayer)
        session.nextProposal=1-actor
    end
    local original,guest=progress.original,progress.seats[2]
    local hostBalance=original.CurrentCoins
    if actor==1 then original.CurrentCoins=guest.CurrentCoins end
    session.choice={actor=actor,phase=phase,progress=original,guest=guest,
        hostBalance=hostBalance,balance=original.CurrentCoins}
    return actor
end
return M
