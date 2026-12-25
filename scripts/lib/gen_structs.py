"""Structs kept as their words (P: a text and a list in it, Q: held in boxes, R:
a list of them) and boxed ones (B: in options, tuples, maps, structs, closures,
`inout`, `own`): copied, moved, overwritten, returned, put in and taken out
(scripts/fuzz_writes.py). program(seed, js) is the source with the functions js
of that seed."""
import random
PRE='''type P = { name: str, k: i64, l: [i64] }
type Q = { l: [i64], name: str, f: f64, k: i64 }
type R = { ps: [P], qs: [Q], name: str }
type B = { name: str, k: i64, l: [i64] }
type N = { b: B, bs: [B], o: Option[B], n: i64 }
type U = | One(b: B) | Two(b: B, c: B) | Nil
type E = | Bad(b: B) | Txt(s: str)
fn st(k: i64) -> str { "a text long enough for the heap {k}" }
fn li(k: i64) -> [i64] { [k, k + 1, k * 2] }
fn mkp(k: i64) -> P { P{ name: st(k), k: k, l: li(k) } }
fn mkq(k: i64) -> Q { Q{ name: st(k), k: k, l: li(k), f: 1.5 } }
fn mkb(k: i64) -> B { B{ name: st(k), k: k, l: li(k) } }
fn mkn(k: i64) -> N { N{ b: mkb(k), bs: [mkb(1), mkb(k)], o: Some(mkb(k)), n: k } }
fn manyp(k: i64) -> [P] {
    var ps: [P] = []
    for i in 0..k % 4 + 1 { ps.push(mkp(i)) }
    ps
}
fn manyq(k: i64) -> [Q] {
    var qs: [Q] = []
    for i in 0..k % 4 + 1 { qs.push(mkq(i)) }
    qs
}
fn manyb(k: i64) -> [B] { (0..k % 4 + 1).map(|i| mkb(i)) }
fn onep(p: P) -> i64 { p.k + p.name.len() + p.l[1] }
fn oneq(q: Q) -> i64 { q.k + q.name.len() + q.l[1] }
fn oneb(b: B) -> i64 { b.k + b.name.len() + b.l[1] }
fn txt(s: str) -> i64 { s.len() }
fn sum(l: [i64]) -> i64 {
    var t = 0
    for x in l { t = t + x }
    t
}
fn totp(ps: [P]) -> i64 {
    var t = 0
    for p in ps {
        t = t + onep(p)
        for x in p.l { t = t + x }
    }
    t % 1000
}
fn totq(qs: [Q]) -> i64 {
    var t = 0
    for q in qs {
        t = t + oneq(q)
        let l = q.l
        for x in l { t = t + x }
    }
    t % 1000
}
fn totb(bs: [B]) -> i64 { bs.map(|b| oneb(b)).sum() % 1000 }
fn passp(p: P) -> P { p }
fn passq(q: Q) -> Q { q }
fn passb(b: B) -> B { b }
fn eatb(own b: B) -> i64 { oneb(b) }
fn eatl(own bs: [B]) -> [B] {
    var c = bs
    c.push(mkb(6))
    c
}
fn pickp(a: P, b: P, c: i64) -> P { if c > 2 { a } else { b } }
fn pickq(a: Q, b: Q, c: i64) -> Q {
    if c > 2 { return a }
    var d = b
    d.k = c
    d
}
fn pickb(a: B, b: B, c: i64) -> B {
    if c > 2 { return a }
    var d = b
    d.k = c
    d
}
fn findp(ps: [P], c: i64) -> P {
    for i in 0..ps.len() {
        let p = ps[i]
        let r = mkp(c)
        if p.k >= c { return p }
        if r.k == 4 { return r }
    }
    mkp(9)
}
fn findq(qs: [Q], c: i64) -> Q {
    for q in qs {
        var w = q
        w.name = st(c)
        if q.k >= c { return q }
        if w.k + 1 >= c { return w }
    }
    qs[0]
}
fn lastq(qs: [Q]) -> Q {
    var b = qs[0]
    for q in qs { b = q }
    b
}
fn swapq(qs: [Q]) -> [Q] {
    var c = qs
    let t = c[0]
    c[0] = c[c.len() - 1]
    c[c.len() - 1] = t
    c
}
fn tryp(ps: [P], c: i64) -> i64 ! E {
    let p = ps[0]
    let q = mkp(c)
    if c > 2 { fail(Txt("{p.name}")) }
    onep(p) + onep(q)
}
fn tryq(qs: [Q], c: i64) -> i64 ! E {
    var q = qs[0]
    for i in 0..3 {
        q = mkq(i)
        let r = qs[i % qs.len()]
        if i == c { fail(Txt(r.name)) }
        q = r
    }
    oneq(q)
}
fn tryb(bs: [B], c: i64) -> B ! E {
    let b = bs[0]
    let d = mkb(c)
    if c > 2 { fail(Bad(b)) }
    if c == 1 { return d }
    b
}
fn deepq(qs: [Q], c: i64) -> i64 ! E {
    let q = lastq(qs)
    let n = try tryq(qs, c)
    n + oneq(q)
}
fn chgb(inout b: B, k: i64) -> i64 {
    let o = b
    b = B{ name: st(k), k: o.k + k, l: b.l }
    b.l.push(k)
    b.l.len() + o.l.len()
}
fn chgl(inout bs: [B], b: B) -> i64 {
    bs[0] = b
    bs.push(bs[0])
    bs.len()
}
fn swpb(inout a: B, inout b: B) -> i64 {
    let t = a
    a = b
    b = t
    a.k
}
fn optb(o: Option[B]) -> i64 { match o { Some(b) -> oneb(b)
    None -> 0 } }
fn unw(u: U) -> B { match u { One(b) -> b
    Two(b, c) if b.k > 1 -> c
    Two(b, _) -> b
    Nil -> mkb(0) } }
fn fste(e: E) -> i64 { match e { Bad(b) -> oneb(b)
    Txt(s) -> s.len() } }
'''
NM=['a','b','c','d','e']
class G:
    def __init__(g,s): g.r=random.Random(s); g.k=0
    def pk(g,env,t,mut=False):
        c=[];seen=set()
        for n,ty,m in reversed(env):
            if n in seen: continue
            seen.add(n)
            if ty==t and (m or not mut): c.append(n)
        return g.r.choice(c) if c else None
    def ix(g,env,l): return f'{g.pk(env,"i") or g.r.randint(0,4)} % {l}.len()'
    def e(g,t,env,d): return getattr(g,'e_'+t)(env,d)
    def ch(g,c): return g.r.choice(c)()
    def common(g,t,env,d):
        r=g.r; c=[]
        v=g.pk(env,t)
        if v: c+=[lambda:v]*4
        if d>0:
            c+=[lambda:f'(if {g.e("i",env,0)} > {g.e("i",env,0)} {{ {g.e(t,env,d-1)} }} else {{ {g.e(t,env,d-1)} }})']
            def blk():
                q=r.choice(NM); T=r.choice([t,t,'P','Q','B'])
                return f'({{\nlet {q} = {g.e(T,env,d-1)}\n{g.e(t,env+[(q,T,False)],d-1)}\n}})'
            c+=[blk,lambda:f'(match {g.e("i",env,0)} % 3 {{ 0 -> {g.e(t,env,d-1)}\n _ -> {g.e(t,env,d-1)} }})']
        return c
    def e_i(g,env,d):
        r=g.r; v=g.pk(env,'i'); c=[lambda:str(r.randint(0,5))]
        if v: c+=[lambda:v]*3
        for T,o in (('P','onep'),('Q','oneq'),('B','oneb')):
            x=g.pk(env,T)
            if x: c+=[lambda x=x:f'{x}.k',lambda x=x:f'{x}.name.len()',lambda x=x:f'{x}.l[1]',lambda x=x,o=o:f'{o}({x})',lambda x=x:f'{x}.l.len()']
        for T,o in (('PL','totp'),('QL','totq'),('BL','totb')):
            x=g.pk(env,T)
            if x: c+=[lambda x=x,o=o:f'{o}({x})',lambda x=x:f'{x}.len()',lambda x=x:f'{x}[{g.ix(env,x)}].k']
        if d>0:
            c+=[lambda:f'onep({g.e("P",env,d-1)})',lambda:f'oneq({g.e("Q",env,d-1)})',lambda:f'oneb({g.e("B",env,d-1)})',lambda:f'totp({g.e("PL",env,d-1)})',lambda:f'totq({g.e("QL",env,d-1)})',lambda:f'totb({g.e("BL",env,d-1)})',
             lambda:f'optb({g.e("O",env,d-1)})',lambda:f'eatb({g.e("B",env,d-1)})',lambda:f'sum({g.e("Q",env,d-1)}.l)',lambda:f'txt({g.e("Q",env,d-1)}.name)',
             lambda:f'(match tryq({g.e("QL",env,d-1)}, {g.e("i",env,0)}) {{ Ok(v) -> v\n Err(x) -> fste(x) }})',
             lambda:f'(tryp({g.e("PL",env,d-1)}, {g.e("i",env,0)}) ?? {g.e("i",env,0)})',
             lambda:f'(deepq({g.e("QL",env,d-1)}, {g.e("i",env,0)}) ?? {g.e("i",env,0)})']
        return g.ch(c)
    def e_P(g,env,d):
        c=g.common('P',env,d)+[lambda:f'mkp({g.e("i",env,0)})',lambda:f'P{{ k: {g.e("i",env,0)}, name: st({g.e("i",env,0)}), l: li({g.e("i",env,0)}) }}']
        l=g.pk(env,'PL'); r=g.pk(env,'R')
        if l: c+=[lambda:f'{l}[{g.ix(env,l)}]']*3
        if r: c+=[lambda:f'{r}.ps[{g.ix(env,r+".ps")}]']*2
        if d>0: c+=[lambda:f'passp({g.e("P",env,d-1)})',lambda:f'pickp({g.e("P",env,d-1)}, {g.e("P",env,d-1)}, {g.e("i",env,0)})',lambda:f'findp({g.e("PL",env,d-1)}, {g.e("i",env,0)})']
        return g.ch(c)
    def e_Q(g,env,d):
        c=g.common('Q',env,d)+[lambda:f'mkq({g.e("i",env,0)})']
        l=g.pk(env,'QL'); r=g.pk(env,'R'); q=g.pk(env,'Q'); b=g.pk(env,'B')
        if l: c+=[lambda:f'{l}[{g.ix(env,l)}]']*3
        if r: c+=[lambda:f'{r}.qs[{g.ix(env,r+".qs")}]']*2
        if q: c+=[lambda:f'Q{{ name: {q}.name, k: 3, l: {q}.l, f: {q}.f }}']*2
        if b: c+=[lambda:f'Q{{ name: {b}.name, k: 3, l: {b}.l, f: 2.0 }}']*2
        if d>0: c+=[lambda:f'passq({g.e("Q",env,d-1)})',lambda:f'pickq({g.e("Q",env,d-1)}, {g.e("Q",env,d-1)}, {g.e("i",env,0)})',lambda:f'findq({g.e("QL",env,d-1)}, {g.e("i",env,0)})',lambda:f'lastq({g.e("QL",env,d-1)})']
        return g.ch(c)
    def e_PL(g,env,d):
        c=g.common('PL',env,d)+[lambda:f'manyp({g.e("i",env,0)})',lambda:f'[{g.e("P",env,0)}, {g.e("P",env,0)}]']
        r=g.pk(env,'R')
        if r: c+=[lambda:f'{r}.ps']*3
        return g.ch(c)
    def e_QL(g,env,d):
        c=g.common('QL',env,d)+[lambda:f'manyq({g.e("i",env,0)})',lambda:f'[{g.e("Q",env,0)}, {g.e("Q",env,0)}]']
        r=g.pk(env,'R')
        if r: c+=[lambda:f'{r}.qs']*3
        if d>0: c+=[lambda:f'swapq({g.e("QL",env,d-1)})']
        return g.ch(c)
    def e_R(g,env,d):
        return g.ch(g.common('R',env,d)+[lambda:f'R{{ ps: {g.e("PL",env,0)}, qs: {g.e("QL",env,0)}, name: st(1) }}'])
    def e_B(g,env,d):
        c=g.common('B',env,d)+[lambda:f'mkb({g.e("i",env,0)})']
        l=g.pk(env,'BL'); q=g.pk(env,'B'); n=g.pk(env,'N'); o=g.pk(env,'O'); m=g.pk(env,'M'); t=g.pk(env,'T')
        if l: c+=[lambda:f'{l}[{g.ix(env,l)}]']*2+[lambda:f'({l}.first() ?? mkb(1))',lambda:f'({l}.last() ?? mkb(1))']
        if q: c+=[lambda:f'B{{ name: {q}.name, k: 3, l: {q}.l }}',lambda:f'(|x| if x.k > 2 {{ x }} else {{ {q} }})({g.e("B",env,0)})']
        if n: c+=[lambda:f'{n}.b',lambda:f'{n}.bs[{g.ix(env,n+".bs")}]',lambda:f'({n}.o ?? {n}.b)']
        if o: c+=[lambda:f'({o} ?? mkb(2))',lambda:f'(match {o} {{ Some(z) -> z\n None -> mkb(4) }})']
        if m: c+=[lambda:f'({m}.get("a") ?? mkb(2))',lambda:f'(match {m}.get("b") {{ Some(z) -> z\n None -> mkb(4) }})']
        if t: c+=[lambda:f'({{\nlet (z, _) = {t}\nz\n}})']
        if d>0: c+=[lambda:f'passb({g.e("B",env,d-1)})',lambda:f'pickb({g.e("B",env,d-1)}, {g.e("B",env,d-1)}, {g.e("i",env,0)})',lambda:f'(tryb({g.e("BL",env,d-1)}, {g.e("i",env,0)}) ?? {g.e("B",env,d-1)})',
             lambda:f'(match tryb({g.e("BL",env,d-1)}, {g.e("i",env,0)}) {{ Ok(v) -> v\n Err(Bad(z)) -> z\n Err(Txt(_)) -> mkb(1) }})',
             lambda:f'unw(One({g.e("B",env,d-1)}))',lambda:f'unw(Two({g.e("B",env,d-1)}, {g.e("B",env,d-1)}))']
        return g.ch(c)
    def e_BL(g,env,d):
        c=g.common('BL',env,d)+[lambda:f'manyb({g.e("i",env,0)})',lambda:f'[{g.e("B",env,0)}, {g.e("B",env,0)}]']
        n=g.pk(env,'N'); l=g.pk(env,'BL')
        if n: c+=[lambda:f'{n}.bs']*2
        if l: c+=[lambda:f'({l} + [{g.e("B",env,0)}])',lambda:f'{l}.map(|z| B{{ name: z.name, k: z.k + 1, l: z.l }})',lambda:l]
        if d>0: c+=[lambda:f'eatl({g.e("BL",env,d-1)})']
        return g.ch(c)
    def e_O(g,env,d):
        return g.ch(g.common('O',env,d)+[lambda:f'Some({g.e("B",env,d-1 if d>0 else 0)})']*2+[lambda:f'manyb(2).first()'])
    def e_N(g,env,d):
        return g.ch(g.common('N',env,d)+[lambda:f'mkn({g.e("i",env,0)})',lambda:f'N{{ b: {g.e("B",env,0)}, bs: {g.e("BL",env,0)}, o: {g.e("O",env,0)}, n: 2 }}'])
    def e_T(g,env,d): return g.ch(g.common('T',env,d)+[lambda:f'({g.e("B",env,0)}, {g.e("i",env,0)})'])
    def e_M(g,env,d): return g.ch(g.common('M',env,d)+[lambda:f'{{"a": {g.e("B",env,0)}, "b": {g.e("B",env,0)}}}'])
    def stm(g,env,d,loop):
        r=g.r;k=r.random()
        if k<.42:
            n=r.choice(NM); t=r.choice(['i','P','P','PL','Q','Q','QL','R','B','B','BL','N','O','T','M']); m=r.random()<.55
            e=g.e(t,env,1 if r.random()<.7 else 2); env.append((n,t,m)); return [f"{'var' if m else 'let'} {n} = {e}"]
        if k<.70:
            c=[]; I=lambda x:g.ix(env,x)
            v={t:g.pk(env,t,True) for t in ('P','PL','Q','QL','R','B','BL','N','O','T','M')}
            if v['P']: c+=[lambda:f"{v['P']} = {g.e('P',env,1)}"]
            if v['PL']: x=v['PL']; c+=[lambda:f"{x}[{I(x)}] = {g.e('P',env,1)}",lambda:f"{x}.push({g.e('P',env,1)})",lambda:f"{x}.push({x}[0])",lambda:f"{x} = {g.e('PL',env,1)}"]
            if v['Q']: q=v['Q']; c+=[lambda:f"{q} = {g.e('Q',env,1)}",lambda:f"{q} = {q}",lambda:f"{q}.name = {g.r.choice(['st(3)',q+'.name','\"s\"'])}",lambda:f"{q}.l = {g.r.choice(['li(3)',q+'.l','[1, 2]'])}",lambda:f"{q}.k = {g.e('i',env,1)}",lambda:f"{q}.name = {q}.name + \"x\""]
            if v['QL']: y=v['QL']; c+=[lambda:f"{y}[{I(y)}] = {g.e('Q',env,1)}",lambda:f"{y}[{I(y)}] = {y}[{I(y)}]",lambda:f"{y}.push({g.e('Q',env,1)})",lambda:f"{y}.push({y}[0])",lambda:f"{y} = {g.e('QL',env,1)}"]
            if v['R']: z=v['R']; c+=[lambda:f"{z} = {g.e('R',env,1)}"]
            if v['B']: b=v['B']; c+=[lambda:f"{b} = {g.e('B',env,1)}",lambda:f"{b}.name = st(2)",lambda:f"{b}.l.push({g.e('i',env,1)})",lambda:f"{b}.l[1] = {g.e('i',env,1)}",lambda:f"{b}.l = {g.e('B',env,1)}.l",lambda:f"let g9 = chgb({b}, {g.e('i',env,0)})",lambda:f"{b} = {b}"]
            if v['BL']: w=v['BL']; c+=[lambda:f"{w}[{I(w)}] = {g.e('B',env,1)}",lambda:f"{w}.push({g.e('B',env,1)})",lambda:f"{w}[{I(w)}].k = {g.e('i',env,1)}",lambda:f"{w}[{I(w)}].l.push(4)",lambda:f"{w}[{I(w)}].name = {g.e('B',env,1)}.name",lambda:f"let g9 = chgl({w}, {g.e('B',env,1)})",lambda:f"let g9 = chgb({w}[{I(w)}], {g.e('i',env,0)})",lambda:f"let g9 = {w}.pop()",lambda:f"{w} = {g.e('BL',env,1)}"]
            if v['N']: n=v['N']; c+=[lambda:f"{n}.b = {g.e('B',env,1)}",lambda:f"{n}.b.k = 4",lambda:f"{n}.b.l.push(3)",lambda:f"{n}.bs.push({n}.b)",lambda:f"{n}.o = {g.e('O',env,1)}",lambda:f"{n}.o = None",lambda:f"let g9 = chgb({n}.b, 1)",lambda:f"let g9 = chgl({n}.bs, {n}.b)",lambda:f"{n}.b = {n}.bs[0]"]
            if v['O']: o=v['O']; c+=[lambda:f"{o} = {g.e('O',env,1)}",lambda:f"{o} = None"]
            if v['T']: t=v['T']; c+=[lambda:f"{t} = {g.e('T',env,1)}"]
            if v['M']: m=v['M']; c+=[lambda:f"{m}.set(\"a\", {g.e('B',env,1)})",lambda:f"{m} = {g.e('M',env,1)}"]
            if v['B'] and v['BL']: c+=[lambda:f"let g9 = swpb({v['B']}, {v['BL']}[{I(v['BL'])}])"]
            if c: return [r.choice(c)()]
        if k<.82 and d>0:
            q=r.choice(NM); L=r.choice(['P','Q','B','i','i']); b=[]
            if L=='i': h=f'0..{r.randint(1,4)}'; T='i'
            else: h=g.e(L+'L',env,0); T=L
            e2=env+[(q,T,False)]
            for _ in range(r.randint(1,4)): b+=g.stm(e2,d-1,True)
            return [f"for {q} in {h} {{"]+b+["}"]
        if k<.87 and loop: return [f"if {g.e('i',env,1)} > {g.e('i',env,1)} {{ {r.choice(['break','continue'])} }}"]
        if k<.92 and d>0:
            b=[];e2=list(env)
            for _ in range(r.randint(1,3)): b+=g.stm(e2,d-1,loop)
            if r.random()<.3: b.append(f"return {g.e('i',e2,1)}")
            return [f"if {g.e('i',env,1)} > {g.e('i',env,1)} {{"]+b+["}"]
        g.k+=1
        return [f"let p{g.k} = {g.e('i',env,2)}",f'print("{{p{g.k}}}")']
def fn(seed,j):
    g=G(seed*1000+j); r=g.r; env=[];ps=[];args=[]
    A={'P':'mkp(3)','Q':'mkq(3)','PL':'ps','QL':'qs','B':'b','BL':'bs','N':'mkn(2)','i':'2'}
    TY={'P':'P','Q':'Q','PL':'[P]','QL':'[Q]','B':'B','BL':'[B]','N':'N','i':'i64'}
    for n in r.sample(NM,3):
        t=r.choice(list(A)); ps.append(f'{n}: {TY[t]}'); env.append((n,t,False)); args.append(A[t])
    b=[]
    for _ in range(r.randint(3,9)): b+=g.stm(env,2,False)
    for t,o in (('P','onep'),('Q','oneq'),('B','oneb'),('PL','totp'),('QL','totq'),('BL','totb')):
        x=g.pk(env,t)
        if x: g.k+=1; b.append(f'let p{g.k} = {o}({x})\nprint("{{p{g.k}}}")')
    for t in ('N','O','T','M','B'):
        x=g.pk(env,t)
        if x: b.append(f'print("{{{x}}}")')
    b.append(g.e('i',env,1))
    return f"fn t{j}({', '.join(ps)}) -> i64 {{\n"+'\n'.join(b)+'\n}\n', f'print("{{t{j}({", ".join(args)})}} {{totp(ps)}} {{totq(qs)}} {{totb(bs)}} {{oneb(b)}}")\n'
def program(seed,js):
    fs=[fn(seed,j) for j in js]
    return PRE+''.join(f for f,_ in fs)+'fn main() {\nlet ps = manyp(3)\nlet qs = manyq(3)\nlet bs = manyb(3)\nlet b = mkb(7)\n'+''.join(c for _,c in fs)+'}\n'
