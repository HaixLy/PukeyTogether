-- Replay the original first-person hand widgets once per authoritative phase.
local M={}
local root="/Game/Bacchus/Art/Character/Player/Media/"
local path="/Game/Bacchus/Art/UI/PlayerAnimation/WB_PlayerAnimation.WB_PlayerAnimation_C"
local function valid(o)return o and o:IsValid() end
function M.clear()
    if valid(M.view) then M.view:RemoveFromParent() end
    M.view=nil;M.key=nil
end
local function show(pc,name,frames,loop,key,frame)
    if M.key==key and valid(M.view) then
        -- Correct a stalled replica without rewinding a locally advancing clip.
        if frame and M.view.CurrentFrame+5<frame then M.view.CurrentFrame=frame end
        return
    end
    M.clear()
    local _,found,loaded=LoadAsset(path);assert(found and loaded,"原版手部动画无法加载")
    local asset,ok,ready=LoadAsset(root..name.."."..name);assert(ok and ready,"原版手部动画纹理无法加载")
    local view=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary"):Create(pc,StaticFindObject(path),pc)
    view.Texture2DArray=asset;view.MaxFrame=frames;view.Loop=loop
    -- Native clips hold their last frame until the next cue.
    view:SetPropertyValue("Auto Remove When Finished",false)
    view.UseFadeInAnimation=loop
    view:AddToPlayerScreen(10);view:SetVisibility(3);M.view=view;M.key=key
    if frame and frame>0 then view.CurrentFrame=math.min(frame,frames-1) end
end
local clips={T2DArray_Player_WaitCheer="hold",T2DArray_Player_Cheer="cheer",T2DArray_Player_Drink="drink"}
function M.capture(data)
    local motion,frame
    for _,view in ipairs(FindAllOf("WB_PlayerAnimation_C") or {}) do
        if view:IsInViewport() and valid(view.Texture2DArray) then
            local cue=clips[view.Texture2DArray:GetFName():ToString()]
            if cue and data.host.count==0 then view:SetRenderOpacity(0) end
            if cue and (not motion or cue=="drink" or motion=="hold") then
                motion=cue
                frame=view.CurrentFrame
            end
        end
    end
    data.motion=motion
    if motion=="drink" then data.drinking=true end
    data.frame=frame
end
function M.update(value,pc)
    local data=value.settlement
    if data then
        if data.guest.count==0 then M.clear()
        elseif data.motion=="drink" then
            show(pc,"T2DArray_Player_Drink",35,false,"drink:"..value.turn,data.frame)
        elseif data.motion=="cheer" then
            show(pc,"T2DArray_Player_Cheer",24,false,"cheer:"..value.turn,data.frame)
        elseif data.motion=="hold" then
            show(pc,"T2DArray_Player_WaitCheer",1,true,"hold:"..value.turn)
        else M.clear() end
    elseif require("interaction").holdVisible(value,1) then
        show(pc,"T2DArray_Player_WaitCheer",1,true,"hold:"..value.turn)
    elseif M.key then M.clear() end
end
function M.inspect()
    return {key=M.key,visible=valid(M.view) and M.view:IsInViewport() or false}
end
return M
