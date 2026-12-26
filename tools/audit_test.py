"""What an audit of 0.5 found: runs that were killed or forgotten, and what others do in between.
usage: audit_test.py BCLONES. Needs cc, and on Linux strace."""
import json, os, shutil, subprocess as sp, sys
from system import MAC, build, folder, full, hit, load
B = os.path.abspath(sys.argv[1]); R = folder("baudit-"); E = os.path.realpath(R if MAC else __import__("tempfile").mkdtemp(prefix=".baudit-", dir=os.path.expanduser("~"))); fails = total = 0; T=1700000000*10**9; K="node_modules/p"
def new(n,base=R): D=f"{base}/{n}{'-disk' if base != R else ''}"; [os.makedirs(f"{D}/{s}") for s in ("home","state","cache","w")]; return D
def b(D,*a,pre=(),**e): return sp.run([*pre,B,*a],env={**os.environ,"HOME":D+"/home","XDG_STATE_HOME":D+"/state","XDG_CACHE_HOME":D+"/cache",**e},capture_output=True,text=True,timeout=80)
def put(p,d=b"A"*4096,t=T): os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"wb").write(d); os.utime(p,ns=(t,t)); return p
def proj(D,**names): return {q:[put(f"{D}/w/{q}/{K}/{n[0]}")]+[os.link(f"{D}/w/{q}/{K}/{n[0]}",f"{D}/w/{q}/{K}/{x}") or f"{D}/w/{q}/{K}/{x}" for x in n[1:]] for q,n in names.items()}
rd=lambda p: open(p,"rb").read(); same=os.path.samefile; J=lambda p: json.loads(p.stdout) if p.stdout[:1]=="{" else {}
def temps(D): return [n for _,ds,fs in os.walk(D+"/w") for n in ds+fs if ".bclones-tmp" in n]
def res(n,good,info=""):
    global fails, total
    total += 1
    if not good: fails += 1; print("FAILED:", n, str(info)[:700])
KILL=lambda call,k: hit(R, call, "SIGKILL", k)
build(R, "worst_moment", *["inject"] * MAC); WM=R+"/worst_moment.so"; W=load(WM,MODE="run")
try:
    D=new("1a"); p=proj(D,a="f",b="f"); a,c=p["a"][0],p["b"][0]; b(D,"save","--apply",D+"/w"); b(D,"undo",KILL="1",RUN=f"rm '{c}' && printf NEW > '{c}'",**W); u=b(D,"undo","--json"); res("1a new file, undo killed",rd(c)==b"NEW" and not temps(D),(u.stdout,temps(D)))
    D=new("1b"); p=proj(D,a="f",b="f"); a,c=p["a"][0],p["b"][0]; b(D,"save","--apply",D+"/w"); b(D,"undo",KILL="1",RUN=f"printf EDITED > '{a}'",**W); u=b(D,"undo","--json"); res("1b edit, undo killed",rd(a)==b"EDITED" and not same(a,c) and (rd(c)==rd(a) or J(u)["left_under_temporary_names"]==1 and J(u)["complete"] is False),u.stdout)
    D=new("2"); p=proj(D,a="f",b="f"); c=p["b"][0]; b(D,"save","--apply","-t1",D+"/w",KILL="1",RUN=f"for f in {p['a'][0]} {c}; do rm $f && mkdir $f && echo S > $f/keep; done",**W); u=b(D,"undo","--json"); res("2 folder caught",not temps(D) or J(u)["left_under_temporary_names"]==1 and "may be yours" in u.stderr and sum("keep" in fs for _,_,fs in os.walk(D+"/w"))==2,(temps(D),u.stdout))
    D=new("3a",E); p=proj(D,a=["f1","f2","f3","f4","f5"],b=["f1","f2"]); f,g=p["b"]; b(D,"save","--apply",D+"/w"); b(D,"undo",**KILL("syncfs",1)); [os.makedirs(D+"/w/"+q) for q in ("e1","e2")]; b(D,"save","--apply",D+"/w/e1",D+"/w/e2"); os.unlink(f); put(f); os.link(f,D+"/w/precious"); u=b(D,"undo","--json"); res("3a copy inode reused",not same(g,D+"/w/precious"),u.stdout)
    D=new("3b"); p=proj(D,a=["f1","f2","f3"],b=["f1","f2"]); f,g=p["b"]; b(D,"save","--apply",D+"/w"); b(D,"undo",**KILL("renameat2",2)); o=[q for q in (f,g) if not same(q,p["a"][0])]; s=[q for q in (f,g) if same(q,p["a"][0])]; res("3b setup",len(o)==1,o); os.link(o[0],D+"/w/precious"); u=b(D,"undo","--json"); res("3b copy linked elsewhere",not same(s[0],D+"/w/precious"),u.stdout)
    D=new("3c"); p=proj(D,a=["f1","f2","f3"],b=["f1","f2"]); f,g=p["b"]; b(D,"save","--apply",D+"/w"); b(D,"undo",**KILL("renameat2",2)); s=[q for q in (f,g) if same(q,p["a"][0])]; os.setxattr(s[0],"user.s",b"1"); u=b(D,"undo","--json"); res("3c attribute since",os.listxattr(s[0])==["user.s"],u.stdout)
    for base in dict.fromkeys((R,E)):
        D=new("4",base); p=proj(D,a=["f1","f2","f3"],b=["f1","f2"]); f,g=p["b"]; b(D,"save","--apply",D+"/w"); b(D,"undo",**KILL("renameat2",2)); b(D,"save","--apply",D+"/w"); u=[b(D,"undo","--json").stdout for _ in "12"]; res("4 save, killed undo, save, undos",same(f,g) and not same(f,p["a"][0]),u)
    D=new("6a"); p=proj(D,a="x",b="x",c="x"); f=p["b"][0]; b(D,"save","--apply",D+"/w/a",D+"/w/b"); b(D,"save","--apply",D+"/w"); os.unlink(f); put(f,b"NEW",175*10**16); b(D,"undo","--forget"); u=b(D,"undo","--json"); res("6a forget, new file's date",os.stat(f).st_mtime_ns==175*10**16,u.stdout)
    D=new("6b"); p=proj(D,a="x",b="x",c="x"); f=p["b"][0]; b(D,"save","--apply",D+"/w/a",D+"/w/b"); b(D,"delete","--apply",D+"/w/b","--keep",D+"/w/a"); put(f,b"NEW",175*10**16); os.link(f,D+"/w/precious"); j=J(b(D,"undo","--forget","--json")); u=b(D,"undo","--json"); res("6b forget a delete, new file linked",same(f,D+"/w/precious") and os.stat(f).st_mtime_ns==175*10**16 and j.get("there_again")==0,(j,u.stdout))
    D=new("7"); p=proj(D,a="x",b="x",c=["x1","x2","x3","x4","x5"]); b(D,"save","--apply",D+"/w/a",D+"/w/b"); b(D,"save","--apply",D+"/w"); v=b(D,"undo","--json",RUN=f"printf EDITED > '{p['c'][0]}'",**W); v2=J(v).get("complete") or b(D,"undo","--json").stdout; u=b(D,"undo","--json"); res("7 retry, then older undo",not same(p["a"][0],p["b"][0]),(v.stdout,v.stderr,v2,u.stdout))
    for how,cmd,chk in (("chmod","chmod 700 {f}",lambda f: os.stat(f).st_mode&0o777==0o700),("xattr",("xattr -w user.s 1 '{f}'" if MAC else "python3 -c \"import os; os.setxattr('{f}','user.s',b'1')\""),lambda f: "user.s" in os.listxattr(f))):
        D=new("8a"+how); p=proj(D,a=["f","g"],b="f"); f=p["b"][0]; os.chmod(f,0o644); [os.chmod(q,0o644) for q in p["a"]]; b(D,"save","--apply",D+"/w",RUN=cmd.format(f=f),**W); res("8a save, "+how,chk(f))
        D=new("8b"+how); [put(f"{D}/w/{q}/f") for q in ("keep","copy")]; f=D+"/w/copy/f"; b(D,"delete","--apply",D+"/w/copy","--keep",D+"/w/keep",RUN=cmd.format(f=f),**W); res("8b delete, "+how,os.path.exists(f) and chk(f))
        D=new("8c"+how); p=proj(D,a="f",b="f"); f=p["b"][0]; b(D,"save","--apply",D+"/w"); u=b(D,"undo","--json",**load(WM,AT="syncfs",RUN=cmd.format(f=f))); res("8c undo, "+how,chk(f) and chk(p["a"][0]),u.stdout)
    D=new("9a"); k=put(D+"/w/keep/f"); os.makedirs(D+"/w/copy"); os.link(k,D+"/w/copy/f"); os.setxattr(k,"user.s",b"1"); b(D,"delete","--apply",D+"/w/copy","--keep",D+"/w/keep"); os.removexattr(k,"user.s"); u=J(b(D,"undo","--json")); res("9a same file lost its attribute",u.get("original_changed")==1,u)
    D=new("9b"); k,f=put(D+"/w/keep/f"),put(D+"/w/copy/f1"); [os.setxattr(q,"user.o",b"1") for q in (k,f)]; os.link(f,D+"/w/copy/f2"); b(D,"delete","--apply",D+"/w/copy","--keep",D+"/w/keep"); put(f); os.chmod(f,os.stat(k).st_mode&0o777); os.link(f,D+"/w/precious"); u=J(b(D,"undo","--json")); g=D+"/w/copy/f2"; res("9b new file with one of the names",os.path.exists(g) and not same(g,f) and os.listxattr(g)==["user.o"],u)
    D=new("10"); [put(f"{D}/w/{q}") for q in ("keep/f","copy/f1")]; os.link(D+"/w/copy/f1",D+"/w/copy/f2"); open(R+"/ed.py","w").write("import os,sys\np=sys.argv[1]; s=os.stat(p); f=open(p,'r+b'); f.write(b'CHANGED!'); f.close(); os.utime(p,ns=(s.st_atime_ns,s.st_mtime_ns))\n"); b(D,"delete","--apply",D+"/w/copy","--keep",D+"/w/keep",NO_LEASE="1",RUN=f"python3 {R}/ed.py {D}/w/copy/f1",**W); res("10 no lease, first of two names",len(os.listdir(D+"/w/copy"))==2,os.listdir(D+"/w/copy"))
    D=new("11"); p=proj(D,a="f1",b="f1",c=["f1","f2","f3","f4","f5"]); b(D,"save","--apply",D+"/w/a",D+"/w/b"); b(D,"save","--apply",D+"/w"); b(D,"undo"); b(D,"undo",**load(WM,KILL="1",MODE="none")); u=b(D,"undo","--json"); res("11 undo killed after another undo",not temps(D) and J(u).get("complete") is not None and not same(p["a"][0],p["b"][0]),(temps(D),u.stdout))
    D=new("12"); [os.makedirs(f"{D}/w/{q}") for q in ("keep","copy")]; [os.symlink("orig",f"{D}/w/{q}/l") for q in ("keep","copy")]; l=D+"/w/copy/l"; b(D,"delete","--apply",D+"/w/copy","--keep",D+"/w/keep",KILL="1",RUN=f"ln -sfn IMPORTANT {l}",**W); os.path.lexists(l) or os.symlink("orig",l); b(D,"undo","--json"); res("12 other link aside","IMPORTANT" in [os.readlink(f"{D}/w/copy/{n}") for n in os.listdir(D+"/w/copy")])
    D=new("13"); p=proj(D,a="x",b="x",c=["x1","x2","x3","x4","x5"]); b(D,"save","--apply",D+"/w/a",D+"/w/b"); b(D,"save","--apply",D+"/w"); b(D,"undo","--forget"); u=b(D,"undo","--json"); res("13 save, save, forget, undo",u.returncode==0 and J(u).get("complete") is True and not same(p["a"][0],p["b"][0]),u.stdout)
    D=new("14"); [put(f"{D}/w/{q}/node_modules/{i}/{k}",b"%d"%(i*9+k)*30) for q in "ab" for i in range(200) for k in range(5)]; r=[J(b(D,"save","--json","-t","32",D+"/w",pre=("sh","-c",f'ulimit -n {n}; exec "$@"',"sh"))) for n in (16,20,1024)]; res("14 few open files",r[0].get("files")==r[1].get("files")==r[2]["files"]==1000 and r[0]["unread"]==0,[x.get("files") for x in r])
    D=new("18"); proj(D,a="f",b="f"); b(D,"save","--apply",D+"/w"); r=sp.run([B,"undo","--forget","--json"],stdout=full(),env={**os.environ,"XDG_STATE_HOME":D+"/state"},stderr=-3).returncode; res("18 forget with a lost answer",r==1,r)
    # Somebody works on, long after a run was killed right after its first change of places.
    DIE=load(WM,KILL="1",MODE="none"); later=(["undo","--json"],["undo","--forget"],["save","--apply",None])
    def go(D,a): return b(D,*[D+"/w" if q is None else q for q in a])
    for base in dict.fromkeys((R,E)):
        for act in ("save","undo"):
            for how in ("edit","chmod","replace","edit the other","delete","delete the other project"):
                for i,a in enumerate(later):
                    D=new(f"L{act}{how}{i}".replace(" ","-"),base); p=proj(D,a="x",b="x"); x,y=p["a"][0],p["b"][0]; act=="undo" and b(D,"save","--apply","-t1",D+"/w"); b(D,act,*(["--apply","-t1",D+"/w"] if act=="save" else []),**DIE); __import__("time").sleep(.03); t=y if rd(y)==rd(x) else x
                    if how.startswith("delete the"): open(y,"ab").write(b"MINE"); shutil.rmtree(D+"/w/a")
                    elif how=="edit": open(y,"ab").write(b"MINE")
                    elif how=="edit the other": open(x,"ab").write(b"MINE")
                    elif how=="chmod": os.chmod(y,0o751)
                    elif how=="delete": os.unlink(y)
                    else: os.unlink(y); put(y,b"MINE",T+5)
                    was=(rd(y),os.stat(y).st_mode) if os.path.exists(y) else None; other=rd(x) if os.path.exists(x) else None; u=go(D,a); now=(rd(y),os.stat(y).st_mode) if os.path.exists(y) else None
                    res(f"{act} killed, then {how}, then {a[0]} {a[1]}, {base}",now==was and (other is None or rd(x)==other) and (not temps(D) or (act=="undo" and how.startswith("delete the") and "may be yours" in u.stderr)),(was and was[0][-8:],now and now[0][-8:],temps(D),u.stdout,u.stderr))
    # An unfinished copy.
    for then in ("delete","replace","nothing"):
        D=new("half"+then); p=proj(D,a="x",b="x",c="x"); y=p["b"][0]; [put(q[0],b"A"*3000000) for q in p.values()]; b(D,"save","--apply",D+"/w/a",D+"/w/b"); b(D,"save","--apply",D+"/w"); b(D,"undo",**KILL("write",4)); had=temps(D)
        if then=="delete": [os.unlink(q[0]) for q in p.values() if q is not p["a"]]
        if then=="replace": [(os.unlink(q[0]),put(q[0],b"NEW")) for q in p.values() if q is not p["a"]]
        u=[J(b(D,"undo","--json")) for _ in "12"]; ok_=(not os.path.exists(y)) if then=="delete" else rd(y)==(b"NEW" if then=="replace" else b"A"*3000000); res(f"an unfinished copy, then {then}",bool(had) and ok_ and not temps(D) and u[1].get("complete") is True,(had,u))
    D=new("moved"); p=proj(D,a="x",b="x",c="x"); b(D,"save","--apply",D+"/w/a",D+"/w/b"); b(D,"save","--apply",D+"/w"); b(D,"undo","--forget"); os.rename(D+"/w/b",D+"/w/b2"); u=b(D,"undo","--json"); res("forget, then a project moves",J(u).get("complete") is False and J(u)["moved"]>0,u.stdout)
    D=new("replaced"); p=proj(D,a="x",b="x",c="x"); b(D,"save","--apply",D+"/w/a",D+"/w/b"); y=p["b"][0]; os.unlink(y); put(y); b(D,"save","--apply",D+"/w"); b(D,"undo","--forget"); u=b(D,"undo","--json"); res("a replaced file, save and forget",u.returncode==0 and not same(p["a"][0],y),u.stdout)
    # What comes out of a change of places that is taken back is looked at.
    D=new("newest"); p=proj(D,a="x",b="x"); y=p["b"][0]; w=lambda s: f"printf {s} > '{y}.n'; mv '{y}.n' '{y}'"; b(D,"save","--apply","-t1",D+"/w",KILL="1",RUN=w("N1"),**W); b(D,"undo",RUN=w("NEWEST"),**W); res("a newer file while an older one goes back",any(rd(f"{D}/w/b/{K}/{n}")==b"NEWEST" for n in os.listdir(f"{D}/w/b/{K}")),[rd(f"{D}/w/b/{K}/{n}")[:9] for n in os.listdir(f"{D}/w/b/{K}")])
    if not MAC:
        D=new("link"); p=proj(D,a=["x","x1","x2"],b=["f","g"]); x=p["a"][0]; b(D,"save","--apply","-t1",D+"/w",**load(WM,LINK="2",RUN=" ".join(f"printf OTHER > '{q}.n'; mv '{q}.n' '{q}';" for q in p["a"]))); res("the kept file is replaced between two links",[rd(q) for q in p["b"]]==[b"A"*4096]*2,[rd(q)[:9] for q in p["b"]])
        D=new("link2"); p=proj(D,a=["x","x1","x2"],b=["f","g"]); f,g=p["b"]; b(D,"save","--apply","-t1",D+"/w"); u=b(D,"undo","--json",**load(WM,LINK="1",RUN=f"for q in '{f}' '{g}'; do [ -e \"$q\" ] && printf OTHER > '{D}/n' && mv '{D}/n' \"$q\" && break; done")); res("a name is replaced before undo links to it",sorted(rd(q)[:5] for q in (f,g)) in ([b"AAAAA",b"OTHER"],[b"AAAAA",b"AAAAA"]),([rd(q)[:9] for q in (f,g)],u.stdout))
        D=new("link3"); [put(f"{D}/w/{q}") for q in ("keep/f","copy/f1")]; os.link(D+"/w/copy/f1",D+"/w/copy/f2"); b(D,"delete","--apply",D+"/w/copy","--keep",D+"/w/keep"); c=D+"/w/copy"; u=b(D,"undo","--json",**load(WM,LINK="1",RUN=f"q=$(ls {c} | head -1); printf OTHER > '{D}/n' && mv '{D}/n' {c}/$q")); res("a name is replaced before the undo of a delete links to it",sorted(rd(f"{c}/{n}")[:5] for n in os.listdir(c))==[b"AAAAA",b"OTHER"],([rd(f"{c}/{n}")[:9] for n in os.listdir(c)],u.stdout))
        for names in ("x",["x","y"]):
            D=new("open%d"%len(names)); p=proj(D,a=["x","z","w"],b=names); y=p["b"][-1]; b(D,"save","--apply",D+"/w"); h=open(y,"ab"); u=b(D,"undo","--json"); h.write(b"LOG"); h.close(); res(f"undo of a file that is open for writing, {names}",rd(y).endswith(b"LOG") and J(u).get("complete") is False,u.stdout); u=b(D,"undo","--json"); res("undo after it was closed",J(u).get("complete") is True and rd(y).endswith(b"LOG") and not same(y,p["a"][0]) and not temps(D),u.stdout)
    # A change of permissions of a whole folder gives everything in it the same time of change.
    def swapped(D): return next(f"{r}/x" for r,ds,fs in os.walk(D+"/w") for n in fs+ds if ".bclones-tmp" in n)
    D=new("all1"); proj(D,a="x",b="x"); b(D,"save","--apply","-t1",D+"/w",**DIE); y=swapped(D); open(y,"ab").write(b"MINE"); shutil.rmtree(D+"/w/"+("b" if "/w/a/" in y else "a")); sp.run(["chmod","-R","o+r",D+"/w"]); u=b(D,"undo","--json"); res("save killed, edit, delete, chmod of all",rd(y).endswith(b"MINE"),u.stdout)
    D=new("all2"); proj(D,a="x",b="x"); b(D,"save","--apply",D+"/w"); b(D,"undo",**DIE); y=swapped(D); o=y.replace("/w/a/","/w/b/") if "/w/a/" in y else y.replace("/w/b/","/w/a/"); open(o,"ab").write(b"OTHER"); sp.run(["chmod","-R","o+r",D+"/w"]); u=b(D,"undo","--json"); res("undo killed, an edit of the other one, chmod of all",not rd(y).endswith(b"OTHER"),u.stdout)
    D=new("twice"); p=proj(D,a="x",b="x"); b(D,"save","--apply",D+"/w"); proj(D,c=["x","x1","x2","x3"]); b(D,"save","--apply","-t1",D+"/w",**DIE); y=swapped(D); o=y.replace("/w/a/","/w/b/") if "/w/a/" in y else y.replace("/w/b/","/w/a/"); open(o,"ab").write(b"OTHER"); os.unlink(y); put(y); [b(D,"save","--apply",D+"/w") for _ in "12"]; res("a leftover goes over a new file",not rd(y).endswith(b"OTHER"))
    D=new("renamed"); p=proj(D,a="x",b="x",c="x"); b(D,"save","--apply",D+"/w"); os.rename(D+"/w/b",D+"/w/b2"); proj(D,d="x"); b(D,"save","--apply",D+"/w"); b(D,"undo","--forget"); u=b(D,"undo","--json"); res("renamed, saved, forgotten",J(u).get("complete") is False,u.stdout)
    D=new("gone"); p=proj(D,a="x",b="x"); b(D,"save","--apply","-t1",D+"/w",**DIE); y=swapped(D); sp.run(["chmod","-R","o-r",os.path.dirname(y)]); os.unlink(y); b(D,"undo"); res("a deleted file comes back",not os.path.exists(y))
    # An edit right after undo put its copy in place. It comes too late for the copy, and has no other file.
    for how in ("touched","no lease"):
        for q in "ab":
            D=new(f"after{q}{how[:2]}"); p=proj(D,a="x",b="x"); b(D,"save","--apply","-t1",D+"/w"); how=="touched" and os.chmod(p["a"][0],0o664); y=p[q][0]; u=b(D,"undo","--json",**load(WM,AFTER="1",RUN=f"printf MINE >> '{y}'",**({"NO_LEASE":"1"} if how=="no lease" else {}))); res(f"an edit right after undo changed places, {q}, {how}",any(rd(z[0]).endswith(b"MINE") for z in p.values()) and not temps(D),u.stdout)
    # A new file that has the inode number of a copy, under its temporary name.
    D=new("number",E); p=proj(D,a="x",b="x"); b(D,"save","--apply",D+"/w"); b(D,"undo",**KILL("renameat2",1)); t=next(f"{r}/{n}" for r,_,fs in os.walk(D+"/w") for n in fs if ".bclones-tmp" in n); open(t,"wb").write(b"PRECIOUS"); u=b(D,"undo","--json"); res("a user's file with the number of a copy",any(rd(f"{r}/{n}")==b"PRECIOUS" for r,_,fs in os.walk(D+"/w") for n in fs) and J(u).get("complete") is False,u.stdout)
    if not MAC:
        D=new("full"); proj(D,a="x",b="x",c="x"); b(D,"save","--apply",D+"/w"); u=b(D,"undo","--json",pre=("strace","-f","-o","/dev/null","-e","inject=fsync:error=ENOSPC:when=2")); res("no room for the log",J(u).get("still_shared")==2,u.stdout); res("undo after that",J(b(D,"undo","--json")).get("complete") is True)
    print(f"{total - fails} of {total} checks passed")
finally: shutil.rmtree(R); shutil.rmtree(E, ignore_errors=True)
sys.exit(bool(fails))
