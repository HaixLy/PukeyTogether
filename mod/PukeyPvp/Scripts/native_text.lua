local M={}
-- FText's legacy ToString uses the Windows narrow conversion. Route through
-- the native FString return adapter so Chinese survives the JSON boundary.
function M.string(value)
    if type(value)=="string" then return value end
    local converted=StaticFindObject("/Script/Engine.Default__KismetTextLibrary"):Conv_TextToString(value)
    local strings=StaticFindObject("/Script/Engine.Default__KismetStringLibrary")
    local out={};local i=0;local length=strings:Len(converted)
    while i<length do
        local code=strings:GetCharacterAsNumber(converted,i);i=i+1
        if code==0 then break end
        if code>=0xD800 and code<=0xDBFF and i<length then
            local low=strings:GetCharacterAsNumber(converted,i)
            if low>=0xDC00 and low<=0xDFFF then code=0x10000+(code-0xD800)*0x400+low-0xDC00;i=i+1 end
        end
        if code>=0xD800 and code<=0xDFFF then code=0xFFFD end
        out[#out+1]=utf8.char(code)
    end
    return table.concat(out)
end
return M
