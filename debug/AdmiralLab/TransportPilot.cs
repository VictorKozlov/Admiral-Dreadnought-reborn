using System;
using System.IO;
using Il2Cpp;
using UnityEngine.UI;
using CC = Il2Cpp.CampaignController;
using Step = AdmiralLab.TransportRoute.Step;

namespace AdmiralLab
{
    // The normal UI callbacks retain the game's load-complete and save behavior.
    internal sealed class TransportPilot
    {
        readonly TransportRoute route=new TransportRoute();
        IntPtr manager,ui;

        static bool Clear => BasePopupWindow.AllActivePopup!=null &&
            BasePopupWindow.AllActivePopup.Count==0 && !BasePopupWindow.IsAnyPopupActive &&
            !MessageBoxUI.IsAnyActive();

        static bool Ready(Button b) => b!=null && b.gameObject.activeInHierarchy &&
            b.isActiveAndEnabled && b.interactable && b.IsInteractable() && b.onClick!=null;

        public bool AtOpening(StudyRun plan) {
            Step step=route.Current;
            if (step>=Step.Opening) return true;
            var gm=GameManager.Instance;
            if (gm==null || G.ui==null) { route.Wait(); return false; }
            if (manager!=IntPtr.Zero && (gm.Pointer!=manager || G.ui.Pointer!=ui) ||
                GameManager.IsBattle)
                throw new InvalidDataException("Transport route lost its game context");

            if (gm.savePending || gm.startWaitCampaignSaves || GameManager.IsLoadingAny || !Clear) {
                route.Wait();
                return false;
            }

            switch (step) {
                case Step.MenuLoading:
                case Step.MapLoading:
                    Release(plan,gm,step);
                    break;
                case Step.Menu:
                    Continue(gm);
                    break;
                case Step.Selector:
                    Select(plan,gm);
                    break;
            }
            return false;
        }

        void Release(StudyRun plan,GameManager gm,Step step) {
            bool map=step==Step.MapLoading;
            bool world=GameManager.IsCampaign && GameManager.IsWorld;
            var button=G.ui.loadingUiButton;
            bool visible=G.ui.loadingUi!=null && G.ui.loadingUi.activeInHierarchy;
            if (!map && GameManager.IsMainMenu && !world && !GameManager.IsLoadingScreenActive &&
                G.ui.mainMenuUi!=null && G.ui.mainMenuUi.activeInHierarchy) {
                route.Advance(step,G.ui.mainMenuUi.Pointer);
                return;
            }
            bool allowed=GameManager.IsLoadingScreenActive &&
                BurstPolicy.MayRelease(GameManager.IsMainMenu,world,map,gm.currentCampaignSlotIndex,
                    GameManager.IsLoadingAny,visible,Ready(button),gm.savePending,!Clear,false);
            if (!allowed) { route.Wait(); return; }
            if (!route.Advance(step,button.Pointer)) return;
            if (map) {
                if (CC.Instance==null || CC.Instance.StartYear!=plan.Year ||
                    CC.Instance.CurrentDate.turn!=plan.FromTurn)
                    throw new InvalidDataException("Unexpected loaded campaign");
                plan.ReadOpening(plan.FromTurn);
            }
            button.onClick.Invoke();
        }

        void Continue(GameManager gm) {
            if (!GameManager.IsMainMenu || GameManager.IsCampaign || GameManager.IsWorld ||
                GameManager.IsLoadingScreenActive || G.ui.mainMenuUi==null ||
                !G.ui.mainMenuUi.activeInHierarchy) {
                route.Wait();
                return;
            }
            Button button=null;
            foreach (var candidate in G.ui.mainMenuUi.GetComponentsInChildren<Button>(true)) {
                if (candidate==null || candidate.gameObject.name!="Continue") continue;
                if (button!=null) throw new InvalidDataException("Ambiguous Continue control");
                button=candidate;
            }
            if (!Ready(button)) { route.Wait(); return; }
            if (!route.Advance(Step.Menu,button.Pointer)) return;
            manager=gm.Pointer;
            ui=G.ui.Pointer;
            button.onClick.Invoke();
        }

        void Select(StudyRun plan,GameManager gm) {
            var window=G.ui.SaveLoad;
            if (!GameManager.IsMainMenu || GameManager.IsCampaign || GameManager.IsWorld ||
                GameManager.IsLoadingScreenActive || window==null || !window.gameObject.activeInHierarchy ||
                window.SaveSlots==null || window.SaveSlots.Count<=StudyRun.Slot) {
                route.Wait();
                return;
            }
            if (!route.Advance(Step.Selector,window.Pointer)) return;

            int matches=0,occupied=0;
            UISaveBattleSlot entry=null;
            foreach (var item in window.SaveSlots) {
                if (item==null || item.SlotIndex!=StudyRun.Slot) continue;
                entry=item;
                matches++;
            }
            var saves=gm.campaignSaves;
            if (entry==null || !entry.isActiveAndEnabled || !entry.gameObject.activeInHierarchy ||
                saves==null || saves.Length!=10 || saves[StudyRun.Slot]==null ||
                gm.loaded==null || gm.loaded.Length!=10)
                throw new InvalidDataException("Missing registered transport slot");

            foreach (var save in saves) if (save!=null) occupied++;
            var action=window.customSlotSelectedAciton;
            bool binding=action!=null && action.Target!=null && action.Target.Pointer==ui &&
                action.Method!=null && action.Method.Name=="<MainMenuUI>b__442_16" &&
                window.customSlotDeleteAction==null;
            if (!BurstPolicy.Selector(entry.SlotIndex,matches,(int)window.currentType,window.isSaveMode,
                    window.allowLoadOnEmpty,entry.IsEmpty(),entry.isEmpty,gm.loaded[StudyRun.Slot],
                    occupied,entry.IsCustomBattle,binding))
                throw new InvalidDataException("Unexpected transport save selector");
            var opening=saves[StudyRun.Slot];
            if (opening.CampaignVersion!=BurstPolicy.Version || opening.StartYear!=plan.Year ||
                opening.CurrentDate.turn!=plan.FromTurn || opening.CreateOwnFleet || opening.CampaignCompleted)
                throw new InvalidDataException("Unexpected transport save header");
            plan.ReadOpening(plan.FromTurn);
            window.DoAction(entry);
        }

        public bool WaitingToDispatch => route.Current==Step.Opening;

        public void Dispatch(bool admitted) {
            if (!admitted || !Clear || !Ready(G.ui.NextTurnButton) || !route.Dispatch(admitted))
                throw new InvalidDataException("Unready transport dispatch");
            G.ui.NextTurn(false);
        }
    }
}
