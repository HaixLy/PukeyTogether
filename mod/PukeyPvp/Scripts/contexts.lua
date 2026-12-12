-- Native progress instances and save slots. Offsets are tied to the verified
-- Shipping SHA256 in native_net.py; no code bytes are changed.
local M={}
local class="/Script/Bacchus.BCS_PlayerProgressSubsystem"
local registered=false
local fields={"bStartNewGame","bStartFromRetry","CurrentGameLevel","bIsMultipleOfTenRound",
    "BaseHandLimit","CurrentCoins","CurrentAlcoholMax","PersistentAlcoholMaxBonus","CurrentLP","CurrentMaxLP",
    "CurrentPlayerLevel","CurrentTotalXP","CurrentRunAlcoholConsumed","CurrentSoulCapacity","CurrentSoulVariety",
    "CurrentRound","ClearedRound","CurrentLevelWinCount","InitialActiveTrickCount","InitialActiveTrickCountBonus",
    "CurrentEachRoundWinCounts","MainGameRule","PlayerLevelDataTable","UnlockedDrinks","UnlockedSkillItems",
    "CurrentSkillItems","RetiredSkillItems","SkillItemRanks","SeenSkillRanks","SaveData","NormalSaveData","ChallengeSaveData"}
local function array(value)
    if type(value)=="table" then
        local result={}
        for i,item in ipairs(value) do result[i]=type(item)=="userdata" and item:get() or item end
        return result
    end
    local result={};value:ForEach(function(_,item) result[#result+1]=item:get() end);return result
end
function M.register()
    if registered then return end
    RegisterCustomProperty({Name="PvpNormalSlot",Type=PropertyTypes.StrProperty,BelongsToClass=class,OffsetInternal=1016})
    RegisterCustomProperty({Name="PvpChallengeSlot",Type=PropertyTypes.StrProperty,BelongsToClass=class,OffsetInternal=1032})
    RegisterCustomProperty({Name="PvpDirty",Type=PropertyTypes.ByteProperty,BelongsToClass=class,OffsetInternal=0x41A})
    registered=true
end
function M.inspect(log)
    M.register()
    local pc=FindFirstOf("PlayerController")
    local library=StaticFindObject("/Script/Engine.Default__SubsystemBlueprintLibrary")
    local cls=StaticFindObject(class)
    local original=library:GetGameInstanceSubsystem(pc,cls)
    log("Native save slots: normal="..original.PvpNormalSlot:ToString().." challenge="..original.PvpChallengeSlot:ToString())
    return original
end
function M.create(roomId,seat)
    M.register()
    assert(type(roomId)=="string" and roomId:match("^%x+$") and #roomId==32,"Invalid room identity")
    local pc=FindFirstOf("PlayerController")
    local library=StaticFindObject("/Script/Engine.Default__SubsystemBlueprintLibrary")
    local cls=StaticFindObject(class)
    local original=library:GetGameInstanceSubsystem(pc,cls)
    local gi=StaticFindObject("/Script/Engine.Default__GameplayStatics"):GetGameInstance(pc)
    local context=StaticConstructObject(cls,gi,FName("PvpSeat"..seat.."_"..roomId.."_"..os.time().."_"..math.random(0,0x7fffffff)),0xC0)
    local save=StaticConstructObject(StaticFindObject("/Script/Bacchus.BCS_SaveGame"),context,FName("PvpSave"),0x40)
    context.SaveData=save;context.NormalSaveData=save;context.ChallengeSaveData=save
    context.PvpNormalSlot="Pvp_"..roomId.."_"..seat..(M.namespace or "")
    context.PvpChallengeSlot="PvpChallenge_"..roomId.."_"..seat..(M.namespace or "")
    assert(context.PvpNormalSlot:ToString():match("^Pvp_%x+_"),"Save slot isolation failed")
    local baseline=M.session and M.session.backup or original
    context.MainGameRule=baseline.MainGameRule
    context.PlayerLevelDataTable=baseline.PlayerLevelDataTable
    context.BaseHandLimit=baseline.BaseHandLimit
    context.CurrentAlcoholMax=baseline.MainGameRule.InitialAlcoholMax
    context.CurrentCoins=baseline.MainGameRule.InitialCoins
    context.CurrentPlayerLevel=1;context.CurrentGameLevel=1
    context.CurrentLP=baseline.CurrentMaxLP;context.CurrentMaxLP=baseline.CurrentMaxLP
    -- Rule.InitialUnlockedDrinks contains soft references; the subsystem array
    -- contains loaded objects. Copy only arrays with identical element types.
    context.UnlockedDrinks=baseline.UnlockedDrinks
    context.UnlockedSkillItems=baseline.UnlockedSkillItems
    return context
end
function M.copy(target,source)
    for _,field in ipairs(fields) do target:SetPropertyValue(field,source:GetPropertyValue(field)) end
    target.PvpNormalSlot=source.PvpNormalSlot:ToString()
    target.PvpChallengeSlot=source.PvpChallengeSlot:ToString()
    target.PvpDirty=source.PvpDirty
end
function M.begin(roomId,log)
    local original=M.inspect(log)
    assert(not original:IsSaving() and not original:IsLoading(),"请等待单机存档完成后再开始")
    local gi=original:GetOuter()
    local backup=M.session and M.session.backup
    if not backup then
        backup=StaticConstructObject(StaticFindObject(class),gi,FName("PvpOriginalBackup_"..os.time().."_"..math.random(0,0x7fffffff)),0xC0)
        M.copy(backup,original)
        assert(#array(backup.CurrentSkillItems)==#array(original.CurrentSkillItems),"Native backup failed")
    end
    local first=M.create(roomId,0);local second=M.create(roomId,1)
    first:ResetCurrentSkillItemsToInitial();second:ResetCurrentSkillItemsToInitial()
    M.copy(original,first)
    assert(original.PvpNormalSlot:ToString()==first.PvpNormalSlot:ToString(),"PvP save route failed")
    M.session={original=original,backup=backup,seats={first,second},active=1,roomId=roomId}
    log("Native PvP session projected into original subsystem; independent save route active")
    return M.session
end
function M.returnTitle(log)
    local returning=M.session
    local pc=FindFirstOf("PlayerController")
    StaticFindObject("/Script/Engine.Default__GameplayStatics"):OpenLevel(pc,FName("/Game/Bacchus/Maps/Boot"),true,"")
    local function restoreWhenReady()
        if not M.session or M.session~=returning then return end
        local gameplay=StaticFindObject("/Script/Engine.Default__GameplayStatics")
        local level=gameplay:GetCurrentLevelName(M.session.original,true)
        local name=type(level)=="string" and level or level:ToString()
        if name=="Boot" and not M.session.original:IsSaving() then
            M.restore(log)
        else ExecuteInGameThreadWithDelay(500,restoreWhenReady) end
    end
    ExecuteInGameThreadWithDelay(500,restoreWhenReady)
end
function M.restore(log)
    local session=M.session
    if not session then return true end
    if session.original:IsSaving() then return false end
    M.copy(session.original,session.backup)
    assert(session.original.PvpNormalSlot:ToString()=="GameData","Single-player save route restore failed")
    M.session=nil;log("Restored original single-player progress and save route")
    return true
end
function M.recover(log)
    if M.session then return end
    local original=M.inspect(log)
    if not original.PvpNormalSlot:ToString():match("^Pvp_") then return end
    local backup
    for _,object in ipairs(FindAllOf("BCS_PlayerProgressSubsystem") or {}) do
        if object:GetFName():ToString():match("^PvpOriginalBackup_") and object.PvpNormalSlot:ToString()=="GameData" then
            if not backup or object:GetFName():ToString()>backup:GetFName():ToString() then backup=object end
        end
    end
    assert(backup,"Cannot recover original progress backup")
    M.session={original=original,backup=backup,seats={},active=1}
    log("Recovered rooted single-player backup after development reload")
end
function M.inspectBattle(log)
    local pc=FindFirstOf("PlayerController")
    local lib=StaticFindObject("/Script/Engine.Default__SubsystemBlueprintLibrary")
    local game=lib:GetWorldSubsystem(pc,StaticFindObject("/Script/Bacchus.BCS_MainGameSubsystem"))
    log("Battle subsystem="..game:GetFullName().." phase="..game.CurrentPhase.." turn="..game.CurrentTurn)
    for _,key in ipairs({"Player","Bartender","MainGameDirector","Board"}) do
        local object=game[key]
        log("Battle "..key.."="..(object:IsValid() and object:GetFullName() or "none"))
    end
    for _,name in ipairs({"GA_MainGameState_ChoiseSkillItem_C","GA_MainGameState_SelectGlassPlayer_C","GA_MainGameState_SelectGlassBartender_C"}) do
        for _,object in ipairs(FindAllOf(name) or {}) do
            if not object:GetFName():ToString():match("^Default__") then
                log("Ability "..object:GetFullName())
            end
        end
    end
    return game
end
function M.skipIntro(log)
    local pc=FindFirstOf("PlayerController")
    local library=StaticFindObject("/Script/Engine.Default__SubsystemBlueprintLibrary")
    local script=library:GetGameInstanceSubsystem(pc,StaticFindObject("/Script/ChobiScript.CBS_ScriptSubsystem"))
    script:AbortAll()
    local game=M.inspectBattle(log)
    log("Native battle Start="..tostring(game:Start(true)))
end
function M.loadBattle(log)
    local session=M.session or M.begin("00000000000000000000000000000003",log)
    session.original.bStartNewGame=false;session.original.bStartFromRetry=false
    local pc=FindFirstOf("PlayerController")
    StaticFindObject("/Script/Engine.Default__GameplayStatics"):OpenLevel(pc,
        FName("/Game/Bacchus/Maps/Sandbox/MainGame/LV_Sandbox_MainGame"),true,"Pvp=1")
    log("Opened original battle map with isolated PvP progress")
end
function M.probe(log)
    local original=M.inspect(log)
    local before=original.PvpNormalSlot:ToString()
    local context=M.create("00000000000000000000000000000001",0)
    assert(#array(context.CurrentSkillItems)==0,"Transient hand not empty")
    log("Transient save slot="..context.PvpNormalSlot:ToString().." original="..before)
    -- Explicitly save only initialized test data. Native constructor defaults
    -- were verified to save; populated progress is tested separately.
    assert(context:AsyncSaveData(),"Native isolated save request failed")
    assert(original.PvpNormalSlot:ToString()==before,"Original slot changed")
    log("Requested native isolated save; original slot unchanged")
    local a=M.create("00000000000000000000000000000002",0)
    local b=M.create("00000000000000000000000000000002",1)
    local asset=LoadAsset("/Game/Bacchus/Gameplay/MainGame/SkillItem/DA_SkillItemV2_0001.DA_SkillItemV2_0001")
    a:AddCurrentSkillItemAllowOverLimit(asset)
    b.CurrentSkillItems=a.CurrentSkillItems
    assert(#array(b.CurrentSkillItems)==1,"Native hand projection failed")
    b:ClearCurrentSkillItems()
    assert(#array(a.CurrentSkillItems)==1,"Projection shared hand storage")
    assert(#array(b.CurrentSkillItems)==0,"Projected hand clear failed")
    log("Native hand projection verified: independent array storage")
    local coin=original.CurrentCoins
    local handCount=#array(original.CurrentSkillItems)
    M.begin("00000000000000000000000000000004",log)
    assert(original.PvpNormalSlot:ToString():match("^Pvp_"),"Save route was not projected")
    assert(M.restore(log),"Session restore delayed by save")
    assert(original.CurrentCoins==coin and #array(original.CurrentSkillItems)==handCount,"Original progress restore failed")
    log("Native session projection and single-player restoration verified")
end
M.array=array
return M
