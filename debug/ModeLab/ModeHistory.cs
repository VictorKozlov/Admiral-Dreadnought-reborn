using System;
using System.Collections.Generic;
using Il2Cpp;
using static AdmiralLab.ModePlan;

namespace AdmiralLab
{
    // ECO-03. Only called for an excluded pilot. Never call Report, GetAllReports,
    // ToStore, Refresh or any scrolling input. These observations remain private.
    internal static class ModeHistory
    {
        internal static object Read(int month) {
            var r=G.ui.LogReporter;
            if(r==null || r.reports==null)return new {schema=1,month,available=false};
            int n=r.reports.Count;
            Require(n>=0 && n<=10001,"unrecognized report count");
            var rows=new List<object>();
            long characters=0;
            for(int i=0;i<n;i++) {
                var line=r.reports[i];
                string value=line?.Text?.text;
                characters+=value?.Length??0;
                if(characters>4000000)break;
                rows.Add(new {
                    index=i,alignment=line?.Aligement,player=line?.PlayerData,text=value,
                    active=line!=null && line.gameObject.activeInHierarchy,
                    enabled=line?.Text!=null && line.Text.isActiveAndEnabled
                });
            }
            var scroll=r.m_Scrollbar;
            return new {schema=1,month,available=true,count=n,cap=r.maxLineSaved,
                attached=r.Root==null?(int?)null:r.Root.childCount,
                scrollbar=scroll!=null && scroll.gameObject.activeInHierarchy,
                can_scroll=scroll!=null && scroll.IsInteractable(),size=scroll?.size,
                pending=r.needRefresh || r.pendingRefresh>0,complete=rows.Count==n,rows};
        }
    }
}
