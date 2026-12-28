#if !COST_LIBRARY || COST_CARRIER_TESTS || COST_FIXTURE
#error Compile only the standalone private carrier
#endif
extern alias ML;
using System;
using System.IO;
using Il2Cpp;
using ML::MelonLoader;
using ObserverStudy;
using UnityEngine;
using UnityEngine.UI;
using CC=Il2Cpp.CampaignController;
using Clock=System.Diagnostics.Stopwatch;
using static AdmiralLab.CostPolicy;

[assembly: MelonInfo(typeof(AdmiralLab.CostPilot),"Admiral cost study","1.0.0","Admiral lab")]
[assembly: MelonGame("Game Labs",AdmiralLab.PassagePolicy.Product)]

namespace AdmiralLab
{
    public sealed class CostPilot : MelonMod
    {
        enum Phase { Menu, Selector, Map, Measure, Stopped }
        readonly Clock clock=Clock.StartNew();
        Phase phase;
        CostFiles files;
        string check="admission",waiting;
        int thread,frame,stable;
        long since;
        bool menuReleased,worldReleased,quit;
        IntPtr ui,manager,controller,owner,vessel,token;
        Guid chosen;
        Ship ship;
        static bool Idle => !GameManager.IsLoadingAny && !GameManager.IsLoadingScreenActive;
        static bool Clear => BasePopupWindow.AllActivePopup!=null &&
            BasePopupWindow.AllActivePopup.Count==0 && !BasePopupWindow.IsAnyPopupActive &&
            !MessageBoxUI.IsAnyActive();
        static bool Ready(Button b) => b!=null && b.gameObject.activeInHierarchy &&
            b.isActiveAndEnabled && b.interactable && b.IsInteractable() && b.onClick!=null;

        public override void OnInitializeMelon() {
            try {
                thread=Environment.CurrentManagedThreadId;
                files=CostFiles.Admit(Path.GetDirectoryName(Environment.ProcessPath),
                    Application.persistentDataPath,Application.productName);
                if(files==null)return;
                Log("admit");
                check="source";
                files.LockSource();
                Log("locked");
            } catch {
                if(files!=null) Stop(check);
                else LoggerInstance.Warning("Cost study admission refused");
            }
        }
        void Log(string name) => files.Log(name,phase.ToString(),frame,clock.ElapsedMilliseconds);
        void Reset() { stable=0; waiting=null; token=IntPtr.Zero; }
        bool Stable(string state,IntPtr pointer,int frames) {
            if(state!=waiting || token!=pointer) { Reset(); waiting=state; token=pointer; }
            return ++stable>=frames;
        }
        void Move(Phase next) {
            Reset();
            phase=next;
            since=clock.ElapsedMilliseconds;
        }
        void Stop(string reason) {
            if(phase==Phase.Stopped)return;
            Move(Phase.Stopped);
            try { files.Stop(reason,since); }
            catch { LoggerInstance.Warning("Incomplete cost receipt"); }
            LoggerInstance.Msg("Cost study stopped "+reason);
        }
        public override void OnApplicationQuit() {
            if(files!=null) Stop("external exit");
        }
        void QuitIfSafe() {
            // A stock quit from a campaign can save. Never request one from
            // an unverified world or during a transition.
            if(quit || clock.ElapsedMilliseconds-since<900 || !Idle || GameManager.Instance==null ||
               GameManager.Instance.savePending || GameManager.Instance.startWaitCampaignSaves ||
               GameManager.IsBattle || G.ui==null || G.ui.nextTurnCoroutine!=null ||
               G.ui.nextTurnDelayed>0)return;
            if(files.Verified) {
                if(!Guard())return;
            } else if(!GameManager.IsMainMenu || GameManager.IsCampaign || GameManager.IsWorld)return;
            quit=true;
            Application.Quit();
        }
        public override void OnUpdate() {
            if(files==null)return;
            frame++;
            try {
                if(phase==Phase.Stopped) { QuitIfSafe(); return; }
                if(clock.ElapsedMilliseconds-since>90000 || clock.ElapsedMilliseconds>240000) {
                    Stop("timeout"); return;
                }
                check="context";
                Require(thread==Environment.CurrentManagedThreadId);
                if(GameManager.Instance==null || G.ui==null) { Reset(); return; }
                Require(!GameManager.IsBattle && (ui==IntPtr.Zero || (ui==G.ui.Pointer &&
                        manager==GameManager.Instance.Pointer)));
                if(phase!=Phase.Selector && Release())return;
                if(phase==Phase.Menu) Menu();
                else if(phase==Phase.Selector) Select();
                else if(phase==Phase.Map) Map();
            } catch { Stop(check); }
        }
        bool Release() {
            if(!GameManager.IsLoadingScreenActive)return false;
            check="loading";
            var gm=GameManager.Instance;
            var button=G.ui.loadingUiButton;
            bool map=phase==Phase.Map;
            if(!MayRelease(GameManager.IsMainMenu,GameManager.IsCampaign && GameManager.IsWorld,
                map,gm.currentCampaignSlotIndex,GameManager.IsLoadingAny,
                G.ui.loadingUi!=null && G.ui.loadingUi.activeInHierarchy,Ready(button),
                gm.savePending,!Clear,map?worldReleased:menuReleased)) { Reset(); return true; }
            if(!Stable("loading",button.Pointer,5))return true;
            if(map) Require(CC.Instance!=null && CC.Instance.StartYear==Year && CC.Instance.CurrentDate.turn==0);
            files.Boundary();
            if(map) worldReleased=true;
            else menuReleased=true;
            Log(map?"release map":"release menu");
            Reset();
            button.onClick.Invoke();
            return true;
        }
        void Menu() {
            check="menu";
            var gm=GameManager.Instance;
            if(!Idle || !GameManager.IsMainMenu || GameManager.IsWorld || GameManager.IsCampaign ||
                gm.savePending || gm.startWaitCampaignSaves || !Clear || G.ui.mainMenuUi==null ||
                !G.ui.mainMenuUi.activeInHierarchy) { Reset(); return; }
            Button button=null;
            foreach(var candidate in G.ui.mainMenuUi.GetComponentsInChildren<Button>(true)) {
                if(candidate==null || candidate.gameObject.name!="Continue")continue;
                Require(button==null);
                button=candidate;
            }
            if(!Ready(button)) { Reset(); return; }
            if(!Stable("continue",button.Pointer,10))return;
            files.Boundary();
            ui=G.ui.Pointer;
            manager=gm.Pointer;
            Log("continue");
            Move(Phase.Selector);
            button.onClick.Invoke();
        }
        void Select() {
            check="selector";
            var gm=GameManager.Instance;
            var w=G.ui.SaveLoad;
            if(!Idle || gm.startWaitCampaignSaves || gm.savePending || w==null ||
                !w.gameObject.activeInHierarchy || !Clear || w.SaveSlots==null ||
                w.SaveSlots.Count<=Slot) { Reset(); return; }
            Require(!GameManager.IsWorld && !GameManager.IsCampaign);
            if(!Stable("selector",w.Pointer,7))return;
            int matches=0,occupied=0;
            UISaveBattleSlot entry=null;
            for(int i=0;i<w.SaveSlots.Count;i++) {
                var item=w.SaveSlots[i];
                if(item!=null && item.SlotIndex==Slot) { matches++; entry=item; }
            }
            Require(entry!=null && entry.gameObject.activeInHierarchy && entry.isActiveAndEnabled);
            var saves=gm.campaignSaves;
            Require(saves!=null && saves.Length==10 && saves[Slot]!=null && gm.loaded!=null && gm.loaded.Length==10);
            for(int i=0;i<saves.Length;i++) if(saves[i]!=null)occupied++;
            var action=w.customSlotSelectedAciton;
            bool binding=action!=null && action.Target!=null && action.Target.Pointer==ui &&
                action.Method!=null && action.Method.Name=="<MainMenuUI>b__442_16" &&
                w.customSlotDeleteAction==null;
            Require(Selector(entry.SlotIndex,matches,(int)w.currentType,w.isSaveMode,w.allowLoadOnEmpty,
                entry.IsEmpty(),entry.isEmpty,gm.loaded[Slot],occupied,entry.IsCustomBattle,binding));
            check="store";
            chosen=SelectHull(saves[Slot]);
            files.Boundary();
            Log("select");
            Move(Phase.Map);
            w.DoAction(entry);
        }
        static Guid Id(Il2CppSystem.Guid value) => Guid.ParseExact(value.ToString("D"),"D");
        static Guid SelectHull(CC.Store snapshot) {
            Require(snapshot.CampaignVersion==CostPolicy.Version && !snapshot.CreateOwnFleet &&
                snapshot.Players!=null && snapshot.Players.Count>0 && snapshot.Players.Count<=1024 &&
                (snapshot.Events==null || snapshot.Events.Count==0) && snapshot.Ships!=null &&
                snapshot.Ships.Count==RegisteredShips);
            int main=0;
            for(int i=0;i<snapshot.Players.Count;i++) {
                var p=snapshot.Players[i];
                Require(p!=null);
                if(!p.isMain && p.name!=CostPolicy.Nation)continue;
                main++;
                Require(OpeningControls(snapshot.StartYear,snapshot.CurrentDate.turn,(int)snapshot.Difficulty,
                    (int)snapshot.DesignsUsage,(int)snapshot.CampaignDesignsUsage,snapshot.CampaignCompleted,
                    p.isMain && p.isMajor && !p.isAi && !p.isDisabled,p.name,p.cash,p.techBudget,
                    p.trainingBudget,p.TransportCapacityBudget,p.TransportCapacity,p.conscriptionPencentArmyBudget));
            }
            Require(main==1);
            var pick=new Pick();
            for(int i=0;i<snapshot.Ships.Count;i++) {
                var s=snapshot.Ships[i];
                Require(s!=null);
                pick.Read(s.playerName,(int)s.status,Id(s.id));
            }
            return pick.Finish();
        }
        static bool Free() => Idle && GameManager.IsCampaign && GameManager.IsWorld &&
            GameManager.IsWorldMap && !GameManager.IsBattle && !GameManager.Instance.savePending &&
            !GameManager.Instance.startWaitCampaignSaves && Clear && G.ui.nextTurnCoroutine==null &&
            G.ui.nextTurnDelayed==-1 && G.ui.CampaignEventWindow!=null && !G.ui.CampaignEventWindow.IsActive &&
            Ready(G.ui.NextTurnButton) && G.ui.CanProcessNextTurn();
        static bool Identity(Player p,CC c) => GameManager.Instance.currentCampaignSlotIndex==Slot &&
            c!=null && !c.IsFinished && !c.UseHistoricalAi && p!=null && p.data!=null && p.events!=null &&
            p.events.Count==0 && OpeningControls(c.StartYear,c.CurrentDate.turn,(int)c.Difficulty,
                (int)c.SharedDesignsUsage,(int)c.designsUsage,c.CampaignCompleted,
                p.isMain && p.isMajor && !p.isAi && !p.isDisabled,p.data.name,p.cash,p.techBudget,
                p.trainingBudget,p.transportCapacityBudget,p.transportCapacity,p.conscriptionPencentArmyBudget);
        Ship Resolve() {
            var all=Ship.AllShips;
            Require(all!=null && all.Count>0 && all.Count<=100000);
            Ship result=null;
            for(int i=0;i<all.Count;i++) {
                var item=all[i];
                if(item==null || Id(item._id_k__BackingField)!=chosen)continue;
                Require(result==null);
                result=item;
            }
            Require(result!=null);
            return result;
        }
        bool Guard() {
            if(thread!=Environment.CurrentManagedThreadId || !Free() || G.ui.Pointer!=ui ||
                GameManager.Instance.Pointer!=manager)return false;
            var p=G.ui.GetPlayer();
            var c=CC.Instance;
            return Identity(p,c) && c.Pointer==controller && p.Pointer==owner && ship!=null &&
                ship.Pointer==vessel && ship._player_k__BackingField!=null &&
                ship._player_k__BackingField.Pointer==owner && (int)ship._status_k__BackingField==Normal &&
                !ship.isErased && !ship.isDesign && Id(ship._id_k__BackingField)==chosen;
        }
        void Map() {
            check="world";
            if(!Free()) { Reset(); return; }
            var c=CC.Instance;
            var p=G.ui.GetPlayer();
            Require(Identity(p,c));
            if(!Stable("map",c.Pointer,8))return;
            controller=c.Pointer;
            owner=p.Pointer;
            check="resolve";
            ship=Resolve();
            vessel=ship.Pointer;
            Require(Guard());
            check="boundary";
            files.ConfirmWorld();
            Log("world");
            Move(Phase.Measure);
            check="kernel";
            Log("measure");
            string report=ObserverCost.Run(ship,thread,Guard,files.Plan.Attach);
            check="exit";
            Require(Guard() && Resolve().Pointer==vessel);
            files.Cost(report);
            Log("measured");
            Stop("complete");
        }
    }
}
