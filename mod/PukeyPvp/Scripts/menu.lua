local M={callbacks={},button=nil,title=nil}
local function valid(o) return o and o:IsValid() end
local function slotData(slot)
    return {padding={Left=slot.Padding.Left,Top=slot.Padding.Top,Right=slot.Padding.Right,Bottom=slot.Padding.Bottom},
        size={Value=slot.Size.Value,SizeRule=slot.Size.SizeRule},h=slot.HorizontalAlignment,v=slot.VerticalAlignment}
end
local function restoreSlot(slot,data)
    slot:SetPadding(data.padding);slot:SetSize(data.size)
    slot:SetHorizontalAlignment(data.h);slot:SetVerticalAlignment(data.v)
end
function M.bind(component,callback)
    M.callbacks[component:GetAddress()]={name=component:GetFullName(),callback=callback}
end
function M.style(button,template,label)
    for _,field in ipairs({"Button Style","FontSize","bUseTextColor","TextDefaultColor","TextNavigatedColor",
        "NormalStyleRowName","NavigatedStyleRowName","bUseNavigatedStyleRow","FontOverride","bOverride_Font",
        "StyleOverride","bOverride_Style"}) do
        button:SetPropertyValue(field,template:GetPropertyValue(field))
    end
    button.NavButton:SetStyle(template.NavButton.WidgetStyle)
    button.NavText:SetFont(template.NavText.Font)
    button.NavText:SetColorAndOpacity(template.NavText.ColorAndOpacity)
    button:SetText(FText(label))
    button.NavText:SetText(FText(label))
    button.bUseTextColor=true
    button.TextDefaultColor={R=0.8,G=0.01,B=0.25,A=1}
    button.TextNavigatedColor={R=1,G=1,B=1,A=1}
end
function M.start(log,onPressed)
    RegisterHook("/Script/UINavigation.UINavComponent:OnButtonClicked",function(context)
        local object=context:get()
        local entry=M.callbacks[object:GetAddress()]
        if entry and entry.name==object:GetFullName() then ExecuteInGameThreadWithDelay(1,function()
            local ok,error=pcall(entry.callback)
            if not ok then log("Native menu callback failed: "..tostring(error)) end
        end) end
    end)
    LoopInGameThreadWithDelay(500,function()
        local ok,error=pcall(function()
            local title
            for _,candidate in ipairs(FindAllOf("WB_Title_C") or {}) do
                if candidate:IsInViewport() then title=candidate;break end
            end
            if not valid(title) or not valid(title.Button_NewGame) then return end
            if valid(M.button) and M.title==title:GetAddress() then return end
            local template=title.Button_NewGame
            local parent=template:GetParent()
            assert(parent:IsA("/Script/UMG.VerticalBox"),"Unexpected original menu layout")
            local existing
            for i=0,parent:GetChildrenCount()-1 do
                local child=parent:GetChildAt(i)
                if child:IsA(template:GetClass()) and child.ComponentText:ToString()=="多人游戏" then existing=child end
            end
            local button=existing
            if not valid(button) then
                local widgets=StaticFindObject("/Script/UMG.Default__WidgetBlueprintLibrary")
                local pc=FindFirstOf("PlayerController")
                button=widgets:Create(pc,template:GetClass(),pc)
                button:SetPropertyValue("In Width Override",template:GetPropertyValue("In Width Override"))
                button:SetPropertyValue("In Height Override",template:GetPropertyValue("In Height Override"))
                button.FontSize=template.FontSize
                button.ParentWidget=title
                button:SetText(FText("多人游戏"))
                local ordered={}
                for i=0,parent:GetChildrenCount()-1 do
                    local child=parent:GetChildAt(i)
                    local data=slotData(child.Slot)
                    ordered[#ordered+1]={widget=child,layout=data}
                    if child:GetAddress()==template:GetAddress() then
                        ordered[#ordered+1]={widget=button,layout=data}
                    end
                end
                parent:ClearChildren()
                for _,entry in ipairs(ordered) do
                    local slot=parent:AddChildToVerticalBox(entry.widget)
                    restoreSlot(slot,entry.layout)
                end
                button:SetText(FText("多人游戏"))
                log("Inserted original-style multiplayer button below New Game")
            end
            M.style(button,template,"多人游戏")
            M.button=button;M.title=title:GetAddress()
            M.bind(button,function() onPressed(title,button) end)
        end)
        if not ok and M.error~=tostring(error) then M.error=tostring(error);log("Native menu error: "..M.error) end
    end)
end
function M.inspect(log)
    local title=FindFirstOf("WB_Title_C")
    if not title:IsValid() then return end
    local button=title.Button_NewGame
    if not button:IsValid() then return end
    local parent=button:GetParent()
    log("Title NewGame parent="..parent:GetFullName().." slot="..button.Slot:GetFullName())
    for _,name in ipairs({"Button_NewGame","Button_Continue","Button_Setting","Button_Exit","Button_Challenge"}) do
        local item=title[name]
        if item:IsValid() then
            log("Title item "..name.." text="..item.NavText:GetText():ToString().." parent="..item:GetParent():GetFullName())
        end
    end
end
return M
