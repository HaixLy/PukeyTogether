"""Exercise the native turn hooks without launching the game."""
from pathlib import Path
import unittest

from lupa.lua54 import LuaRuntime


SCRIPTS = Path(__file__).resolve().parents[1] / "mod" / "PukeyPvp" / "Scripts"


class AlternatingPicksTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.globals().scripts = SCRIPTS.as_posix()
        self.lua.execute("""
            package.path=scripts.."/?.lua;"..package.path
            turns=require("turns")
            tricks="GA_MainGameState_SelectTrickCard"
            hostPick="GA_MainGameState_SelectGlassPlayer"
            guestPick="GA_MainGameState_SelectGlassBartender"
            aiEntry="/Game/Bacchus/Gameplay/Character/Fam/Ability/GA_Fam_SelectGlass.GA_Fam_SelectGlass_C:K2_ActivateAbility"
            local transitionEntry="/Script/Bacchus.BCS_MainGameStateAbility:TransitionToNextState"
            hooks={}
            local function noop() end
            local function valid() return true end
            local contexts=require("contexts")
            contexts.recover=noop
            contexts.copy=noop
            local bytecode=require("bytecode")
            bytecode.pause=function(_,_,callback) callback() end
            bytecode.restoreAll=noop

            function RegisterHook(path,pre) hooks[path]=pre;return 1,2 end
            function UnregisterHook(path) hooks[path]=nil end
            function LoadAsset() return nil,true,true end
            function FindFirstOf() end
            function FName(name) return name end
            function StaticFindObject(path)
                if path=="/Script/Engine.Default__SubsystemBlueprintLibrary" then
                    return {GetWorldSubsystem=function() return gameState end}
                end
                return path:match("/([^/]+)%.[^/]+$")
            end
            function StaticConstructObject()
                return {GetPropertyValue=noop,SetPropertyValue=noop,GetOwner=noop}
            end
            function FindAllOf() return {} end
            function ExecuteInGameThreadWithDelay(_,callback) callback() end

            function startMatch(first)
                turns.disable()
                contexts.session={original={GetOuter=noop},seats={{},{}}}
                gameState={CurrentTurn=0,GlassPlacementHandler={GlassesOnBoard={}},
                    Player={IsValid=valid,DrinkerStatus=StaticConstructObject()},
                    Bartender={IsValid=valid,DrinkerStatus=StaticConstructObject()},
                    MainGameDirector={AbilitySystem={GetGameplayTagCount=function()
                        return gameState.skipTag or 0
                    end}}}
                turns.enable(noop,first)
                assert(turns.enabled)
            end

            local address=0
            function activate(name)
                address=address+1
                local key=address
                local fname={ToString=function() return name end}
                local obj={GetAddress=function() return key end,IsValid=valid,
                    GetFName=function() return fname end,
                    GetClass=function() return {GetFName=function() return fname end} end}
                turns.onAbility(obj)
                return obj
            end
            function invoke(path,obj) hooks[path]({get=function() return obj end}) end
            function checkTransition(obj,expected)
                invoke(transitionEntry,obj)
                assert(obj.NextStateAbilityClass==expected,tostring(obj.NextStateAbilityClass))
            end
            function shuffle(turn)
                gameState.CurrentTurn=turn
                activate("GA_MainGameState_ShuffleDrinksOnBoard_C")
            end
            function finishHandPair(turn,expected,reverse)
                shuffle(turn)
                checkTransition(activate(tricks.."_C"),tricks)
                assert(turns.active==2)
                gameState.bIsReverseGlassSelect=reverse or false
                local guest=activate(tricks.."_C")
                checkTransition(guest,expected)
                assert(turns.active==1)
                assert(not gameState.bIsReverseGlassSelect)
                return guest
            end
        """)

    def test_lottery_seed_and_actual_pick_rounds(self):
        self.lua.execute("""
            for seed=0,1 do
                startMatch(seed)
                local first=seed==0 and hostPick or guestPick
                local second=seed==0 and guestPick or hostPick
                shuffle(2)
                finishHandPair(6,first)
                finishHandPair(9,second)
                finishHandPair(10,first)
            end
        """)

    def test_reverse_is_local_and_duplicate_round_reuses_resolved_order(self):
        self.lua.execute("""
            startMatch(0)
            finishHandPair(0,hostPick)
            local guest=finishHandPair(1,hostPick,true)
            shuffle(1)
            checkTransition(guest,hostPick)
            assert(turns.active==1)
            finishHandPair(2,hostPick)
            finishHandPair(3,guestPick)
        """)

    def test_duplicate_host_transition_waits_for_guest_activation(self):
        self.lua.execute("""
            startMatch(0)
            shuffle(4)
            local hand=activate(tricks.."_C")
            checkTransition(hand,tricks)
            checkTransition(hand,tricks)
            assert(turns.active==2)
            turns.onAbility(hand) -- The engine may reuse the ability instance.
            checkTransition(hand,hostPick)
            assert(turns.active==1)
        """)

    def test_rematch_reseeds_at_same_native_turn_number(self):
        self.lua.execute("""
            startMatch(0)
            finishHandPair(0,hostPick)
            startMatch(0)
            finishHandPair(0,hostPick)
            startMatch(1)
            finishHandPair(0,guestPick)
        """)

    def test_guest_skip_ends_native_selector_and_consumes_one_round(self):
        self.lua.execute("""
            startMatch(1)
            shuffle(0)
            checkTransition(activate(tricks.."_C"),tricks)
            activate("GA_SkillEffect_SelectGlass_RemoveGlass_C")
            gameState.skipTag=1
            local skipAbility=activate("GA_SkillEffect_SkipSelectGlass_C")
            skipAbility.K2_CancelAbility=function() gameState.skipTag=0 end
            checkTransition(activate(tricks.."_C"),guestPick)
            assert(gameState.skipTag==0)
            local guest=activate("GA_Fam_SelectGlass_C")
            guest.K2_EndAbility=function(self) self.ended=true end
            invoke(aiEntry,guest)
            assert(guest.ended and turns.waitingGlass==nil)
            turns.recordPick({GetAddress=function() return 99 end},1,hostPick.."_C")
            assert(turns.selectionsComplete())
            finishHandPair(1,hostPick)
        """)


if __name__ == "__main__":
    unittest.main()
