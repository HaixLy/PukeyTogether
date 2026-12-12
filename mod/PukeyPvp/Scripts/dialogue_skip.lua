-- Removed story speech must not leave an invisible "click to continue" gate.
-- Target selection, choices and player/movie animations retain their own waits.
local M={}
local speech={BCS_ChobiCommand_Dialogue=true,BCS_ChobiCommand_DialogueNoVoice=true,
    BCS_ChobiCommand_VoiceSyncDialogue=true,BCS_ChobiCommand_WaitNext=true,
    BCS_ChobiCommand_AcceptDialogue=true}
function M.tick(pc)
    local library=StaticFindObject("/Script/Engine.Default__SubsystemBlueprintLibrary")
    local scripts=library:GetGameInstanceSubsystem(pc,StaticFindObject("/Script/ChobiScript.CBS_ScriptSubsystem"))
    for _,instance in ipairs(require("contexts").array(scripts.RunningInstances)) do
        local command=instance:GetCurrentCommand()
        if command and command:IsValid() and speech[command:GetClass():GetFName():ToString()] then command:FinishOnNextTick() end
    end
    local dialogue=library:GetWorldSubsystem(pc,StaticFindObject("/Script/Bacchus.BCS_DialogueSubsystem"))
    for _,name in ipairs({"CurrentDialogueVoice","CurrentApproachVoice"}) do
        local voice=dialogue[name]
        if voice and voice:IsValid() then voice:SetVolumeMultiplier(0);voice:Stop() end
    end
end
return M
