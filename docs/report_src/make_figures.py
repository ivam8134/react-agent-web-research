import sys, math, json
sys.path.insert(0,'data')
from results30 import *
import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime
BG="#F7F7F5"; OR="#F58235"; BL="#4F86C6"; LV="#9B87D4"; GR="#67A88A"; TX="#343434"; GY="#B9B9B4"
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.facecolor":BG,"figure.facecolor":BG,"savefig.facecolor":BG,
 "axes.edgecolor":TX,"axes.labelcolor":TX,"text.color":TX,"xtick.color":TX,"ytick.color":TX,"axes.spines.top":False,"axes.spines.right":False})
T=["factual","comparative","multi-hop"]
def idx(t): return [i for i,x in enumerate(TYPES) if x==t]
def mean(v): return sum(v)/len(v)
stats={}
# Fig success
fig,ax=plt.subplots(figsize=(6.2,2.75)); w=.27
labs=["overall"]+T
for k,(name,ok,col) in enumerate([("Plain LLM (no tools)",BA_OK,LV),("Search-once baseline",SB_OK,BL),("ReAct agent",AG_OK,OR)]):
    v=[mean(ok)]+[mean([ok[i] for i in idx(t)]) for t in T]
    xs=[x+(k-1)*w for x in range(4)]
    b=ax.bar(xs,v,w,color=col,label=name)
    for r,val,n in zip(b,v,[30,10,10,10]): ax.text(r.get_x()+r.get_width()/2,val+.02,f"{val:.2f}\n({round(val*n)}/{n})",ha="center",fontsize=6.5)
ax.set_xticks(range(4)); ax.set_xticklabels(labs); ax.set_ylim(0,1.3); ax.set_ylabel("Success rate (manual review)")
ax.legend(frameon=False,loc="upper center",ncol=3,fontsize=7.5); plt.tight_layout(); plt.savefig("figures/fig_success.pdf"); plt.close()
# Fig human score
fig,ax=plt.subplots(figsize=(6.2,2.55))
for k,(name,hs,col) in enumerate([("Plain LLM (no tools)",BA_HS,LV),("Search-once baseline",SB_HS,BL),("ReAct agent",AG_HS,OR)]):
    v=[mean(hs)]+[mean([hs[i] for i in idx(t)]) for t in T]
    xs=[x+(k-1)*w for x in range(4)]
    b=ax.bar(xs,v,w,color=col,label=name)
    for r,val in zip(b,v): ax.text(r.get_x()+r.get_width()/2,val+.07,f"{val:.2f}",ha="center",fontsize=7)
ax.set_xticks(range(4)); ax.set_xticklabels(labs); ax.set_ylim(0,6.0); ax.set_ylabel("Mean human score (1--5)".replace("--","-"))
ax.legend(frameon=False,loc="upper center",ncol=3,fontsize=7.5); plt.tight_layout(); plt.savefig("figures/fig_human.pdf"); plt.close()
# Fig steps
fig,ax=plt.subplots(figsize=(6.2,2.25))
v=[mean(STEPS)]+[mean([STEPS[i] for i in idx(t)]) for t in T]
b=ax.bar(labs,v,.55,color=BL)
for r,val in zip(b,v): ax.text(r.get_x()+r.get_width()/2,val+.12,f"{val:.1f}",ha="center",fontsize=8.5)
ax.axhline(8,color=OR,ls="--",lw=1); ax.text(3.45,8.12,"step limit = 8",ha="right",color=OR,fontsize=8)
ax.set_ylim(0,9.4); ax.set_ylabel("Mean steps per question"); plt.tight_layout(); plt.savefig("figures/fig_steps.pdf"); plt.close()
# Fig outcome matrix
cats={"both correct":0,"agent only":0,"baseline only":0,"both wrong":0}
bytype={t:dict(cats) for t in T}
for i,t in enumerate(TYPES):
    a,b_=AG_OK[i],BA_OK[i]
    c="both correct" if a and b_ else "agent only" if a else "baseline only" if b_ else "both wrong"
    cats[c]+=1; bytype[t][c]+=1
fig,ax=plt.subplots(figsize=(6.2,2.25)); left=np.zeros(3)
for c,col in zip(["both correct","agent only","baseline only","both wrong"],[GR,OR,LV,GY]):
    vals=np.array([bytype[t][c] for t in T]); ax.barh(T,vals,left=left,color=col,label=f"{c} ({cats[c]})")
    for j,(l,vv) in enumerate(zip(left,vals)):
        if vv: ax.text(l+vv/2,j,str(vv),ha="center",va="center",color="white" if col!=GY else TX,fontsize=9,fontweight="bold")
    left+=vals
ax.invert_yaxis(); ax.set_xlabel("Number of questions"); ax.legend(frameon=False,ncol=4,fontsize=7.5,loc="lower center",bbox_to_anchor=(.5,1.0))
plt.tight_layout(); plt.savefig("figures/fig_outcomes.pdf"); plt.close()
# Fig tools usage
cnt={"search":0,"read":0,"calc":0}
for s in TOOLS:
    for t in s.split(): cnt[t]+=1
unnec=sum(1 for i,s in enumerate(TOOLS) if "calc" in s.split() and not EXPECT_CALC[i])
fig,ax=plt.subplots(figsize=(6.2,1.95))
b=ax.bar(list(cnt),list(cnt.values()),.5,color=[BL,GR,LV])
for r,val in zip(b,cnt.values()): ax.text(r.get_x()+r.get_width()/2,val+1,str(val),ha="center",fontsize=9)
ax.set_ylabel("Executed tool calls (30 questions)"); ax.set_ylim(0,max(cnt.values())+12); plt.tight_layout(); plt.savefig("figures/fig_tools.pdf"); plt.close()
# Fig time vs steps
ts=[datetime.strptime(s,"%H:%M:%S") for s in SAVED]; dur=[]
for i in range(1,30):
    d=(ts[i]-ts[i-1]).total_seconds()
    if d<0: d+=86400
    dur.append(d)
st=STEPS[1:]; r=np.corrcoef(st,dur)[0,1]
fig,ax=plt.subplots(figsize=(6.2,2.35))
ax.scatter(st,[d/60 for d in dur],color=BL,s=28,zorder=3)
z=np.polyfit(st,[d/60 for d in dur],1); xs=np.linspace(2,8,10); ax.plot(xs,z[0]*xs+z[1],color=OR,lw=1.5)
ax.set_xlabel("Steps taken by the agent"); ax.set_ylabel("Wall-clock time (min)"); ax.set_xlim(1.5,8.5)
plt.tight_layout(); plt.savefig("figures/fig_time.pdf"); plt.close()
# Failure categories
fc={"reasoning mistake":2,"wrong final answer":2,"max steps reached":1,"tool error":1}
fig,ax=plt.subplots(figsize=(6.2,1.7))
ks=list(fc)[::-1]; ax.barh(ks,[fc[k] for k in ks],color=OR,height=.55)
for j,k in enumerate(ks): ax.text(fc[k]+.04,j,str(fc[k]),va="center")
ax.set_xlim(0,2.6); ax.set_xlabel("Wrong agent answers (6 in total)"); ax.set_xticks([0,1,2]); plt.tight_layout(); plt.savefig("figures/fig_failures.pdf"); plt.close()
# derived stats
def wilson(k,n,z=1.96):
    p=k/n; d=1+z*z/n; c=p+z*z/(2*n); m=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)); return (c-m)/d,(c+m)/d
from math import comb
n=cats["agent only"]+cats["baseline only"]; k=min(cats["agent only"],cats["baseline only"])
p=min(1,2*sum(comb(n,i) for i in range(k+1))/2**n)
out={"counts":cats,"bytype":bytype,"agent_ci":wilson(sum(AG_OK),30),"base_ci":wilson(sum(BA_OK),30),"mcnemar_p":p,
 "tool_calls":cnt,"unnecessary_calc_questions":unnec,"dur_total_min":sum(dur)/60,"dur_mean_s":sum(dur)/len(dur),
 "dur_median_s":float(np.median(dur)),"dur_min_s":min(dur),"dur_max_s":max(dur),"corr_steps_time":float(r),
 "dur_by_q":dur,"steps_ge8":sum(1 for s in STEPS if s==8),"total_steps":sum(STEPS),"first_to_last_min":(ts[-1]-ts[0]).total_seconds()%86400/60}
def mcn(x,y):
    a=sum(1 for i,j in zip(x,y) if i and not j); b=sum(1 for i,j in zip(x,y) if j and not i); n=a+b; k=min(a,b)
    return a,b,min(1,2*sum(comb(n,i) for i in range(k+1))/2**n)
out["sb_ci"]=wilson(sum(SB_OK),30)
out["agent_vs_sb"]=mcn(AG_OK,SB_OK); out["sb_vs_base"]=mcn(SB_OK,BA_OK)
out["sb_bytype"]={t:sum(SB_OK[i] for i in idx(t)) for t in T}; out["sb_hs_bytype"]={t:mean([SB_HS[i] for i in idx(t)]) for t in T}
out["sb_hs"]=mean(SB_HS); out["sb_abstain_wrong"]=None
json.dump(out,open("data/derived.json","w"),indent=1); print(json.dumps(out,indent=1))
