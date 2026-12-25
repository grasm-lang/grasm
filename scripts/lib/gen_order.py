"""Order and write-back: calls that print, and places changed while they are
used, by assignment, by a method and through `inout` (scripts/fuzz_writes.py).
program(seed, js) is the source with the functions js of that seed."""
import random
PRE='''type S = { a: i64, l: [i64], t: str }
type E = | Neg(n: i64) | Zed
actor Acc(z: i64) {
    var n: i64 = z
    var l: [i64] = []
    fn add(inout self, k: i64) -> i64 {
        self.n = self.n + k
        self.l.push(k)
        self.n
    }
    fn see(self) -> str { "{self.n} {self.l}" }
}
fn tr(k: i64) -> i64 {
    print("tr {k}")
    k
}
fn inc(inout a: i64, k: i64) -> i64 {
    a = a + k + 1
    a
}
fn old(inout a: i64) -> i64 {
    let o = a
    a = a * 2 + 1
    o
}
fn app(inout l: [i64], k: i64) -> i64 {
    l.push(k)
    l.len()
}
fn drop1(inout l: [i64], k: i64) -> i64 {
    l = [k, l[0]]
    k
}
fn sw(inout a: i64, inout b: i64) -> i64 {
    let c = a
    a = b
    b = c
    a - b
}
fn both(inout l: [i64], inout a: i64, k: i64) -> i64 {
    l[0] = a
    a = l[l.len() - 1] + k
    l.push(k)
    a
}
fn ups(inout s: S, k: i64) -> i64 {
    s.a = s.a + k
    s.l.push(k)
    s.t = s.t + "u"
    s.a
}
fn txt(inout t: str, k: i64) -> i64 {
    t = t + "{k}"
    t.len()
}
fn fin(inout a: i64, k: i64) -> i64 ! E {
    a = a + 1
    if k % 3 == 1 { fail(Neg(k)) }
    if k % 3 == 2 { return a }
    k
}
fn fil(inout l: [i64], k: i64) -> [i64] ! E {
    l.push(k)
    if k % 2 == 1 { fail(Zed) }
    l
}
fn sum(l: [i64]) -> i64 {
    var t = 0
    for x in l { t = t + x }
    t
}
fn mks(k: i64) -> S { S{ a: k, l: [k, 1], t: "t{k}" } }
fn two(a: i64, b: i64) -> i64 { a * 10 + b }
fn three(l: [i64], a: i64, m: [i64]) -> i64 { sum(l) * 100 + a * 10 + sum(m) + m.len() }
fn sa(s: S, k: i64, u: S) -> i64 { s.a * 100 + k * 10 + u.a + u.l.len() }
'''
class G:
    def __init__(g,s): g.r=random.Random(s); g.k=0
    def num(g): return str(g.r.randint(0,4))
    def ipl(g,d):  # an i64 place
        c=['x','y','s.a',lambda:f'xs[{g.ix(d,"xs")}]',lambda:f's.l[{g.ix(d,"s.l")}]',lambda:f'ss[{g.r.randint(0,1)}].a',lambda:f'ss[{g.ix(d,"ss")}].l[0]']
        p=g.r.choice(c); return p if isinstance(p,str) else p()
    def lpl(g,d):
        p=g.r.choice(['xs','xs','ys','s.l',lambda:f'ss[{g.ix(d,"ss")}].l',lambda:f'vv[{g.ix(d,"vv")}]']); return p if isinstance(p,str) else p()
    def ix(g,d,l):
        if d<=0 or g.r.random()<.5: return g.r.choice(['0','0','1','x % 2 * 0','y * 0'])
        return f'({g.i(d-1)}).abs() % 2'
    def i(g,d):
        r=g.r
        if d<=0: return r.choice([g.num(),'x','y','s.a','xs[0]','xs.len()','sum(xs)','ys.len()','s.l.len()','s.t.len()'])
        c=[lambda:f'tr({g.i(d-1)})']*2+[
           lambda:f'inc({g.ipl(d-1)}, {g.i(d-1)})',lambda:f'old({g.ipl(d-1)})',
           lambda:f'app({g.lpl(d-1)}, {g.i(d-1)})',lambda:f'drop1({g.lpl(d-1)}, {g.i(d-1)})',
           lambda:f'both({g.r.choice(["xs","ys"])}, {g.r.choice(["x","y","s.a"])}, {g.i(d-1)})',
           lambda:f'sw({g.r.choice(["x","xs[0]"])}, {g.r.choice(["y","s.a","ys[0]"])})',
           lambda:f'ups({g.r.choice(["s","ss[0]","ss[1]"])}, {g.i(d-1)})',
           lambda:f'txt({g.r.choice(["w","s.t","ss[0].t"])}, {g.i(d-1)})',
           lambda:f'(fin({g.ipl(d-1)}, {g.i(d-1)}) ?? {g.i(d-1)})',
           lambda:f'sum(fil({g.lpl(d-1)}, {g.i(d-1)}) ?? {g.l(d-1)})',
           lambda:f'two({g.i(d-1)}, {g.i(d-1)})',lambda:f'three({g.l(d-1)}, {g.i(d-1)}, {g.l(d-1)})',
           lambda:f'sa({g.s(d-1)}, {g.i(d-1)}, {g.s(d-1)})',
           lambda:f'({g.i(d-1)} {r.choice("+-*")} {g.i(d-1)})',lambda:f'({g.i(d-1)} - {g.i(d-1)})',
           lambda:f'{g.l(d-1)}[{g.r.randint(0,0)}]',lambda:f'{g.l(d-1)}.len()',
           lambda:f'(if {g.b(d-1)} {{ {g.i(d-1)} }} else {{ {g.i(d-1)} }})',
           lambda:f'(match {g.i(d-1)} {{ 0 -> {g.i(d-1)}\n k if k > {g.i(d-1)} -> k\n _ -> {g.i(d-1)} }})',
           lambda:f'"{{{g.i(d-1)}}},{{{g.i(d-1)}}}".len()',
           lambda:f'({{\n{g.st(d-1)}\n{g.i(d-1)}\n}})',
           lambda:f'(m.get(key({g.i(d-1)})) ?? {g.i(d-1)})',
           lambda:f'acc.add({g.i(d-1)})',
           lambda:f'(|q| q + x)({g.i(d-1)})',
           lambda:f'S{{ t: "z", l: {g.l(d-1)}, a: {g.i(d-1)} }}.a',
           lambda:f'pr(({g.i(d-1)}, {g.i(d-1)}))',
        ]
        return r.choice(c)()
    def b(g,d):
        r=g.r
        c=[lambda:f'{g.i(d)} {r.choice(["<",">","==","!="])} {g.i(d)}',lambda:f'{g.l(d)} == {g.l(d)}']
        if d>0: c+=[lambda:f'({g.b(d-1)} {r.choice(["and","or"])} {g.b(d-1)})']
        return r.choice(c)()
    def l(g,d):
        r=g.r
        if d<=0: return r.choice(['xs','ys','s.l','ss[0].l','[1, 2]','vv[0]'])
        return r.choice([lambda:'xs',lambda:'ys',lambda:f'[{g.i(d-1)}, {g.i(d-1)}]',lambda:f'({g.l(d-1)} + {g.l(d-1)})',
            lambda:f'(fil({g.lpl(d-1)}, {g.i(d-1)}) ?? {g.l(d-1)})',lambda:f'({{\n{g.st(d-1)}\n{g.l(d-1)}\n}})',lambda:f'{g.s(d-1)}.l',
            lambda:f'(if {g.b(d-1)} {{ {g.l(d-1)} }} else {{ {g.l(d-1)} }})'])()
    def s(g,d):
        r=g.r
        if d<=0: return r.choice(['s','ss[0]','ss[1]','mks(2)'])
        return r.choice([lambda:'s',lambda:f'ss[{g.ix(d,"ss")}]',lambda:f'S{{ a: {g.i(d-1)}, l: {g.l(d-1)}, t: w }}',lambda:f'S{{ l: {g.l(d-1)}, t: "o", a: {g.i(d-1)} }}',lambda:f'mks({g.i(d-1)})',lambda:f'({{\n{g.st(d-1)}\n{g.s(d-1)}\n}})'])()
    def st(g,d):
        r=g.r; op=lambda:r.choice(['=','=','+=','-=','+='])
        g.k+=1;k=g.k
        asg=lambda pl,op,v:f'{pl(d)} {op} {v}'
        psh=lambda v:f'{g.lpl(d)}.push({v})'
        return r.choice([lambda:asg(g.ipl,op(),g.i(d))]*3+[
            lambda:asg(g.lpl,'=',g.l(d)),lambda:f'{r.choice(["s","ss[0]"])} = {g.s(d)}',
            lambda:psh(g.i(d)),lambda:f'm.set(key({g.i(d)}), {g.i(d)})',lambda:f'vv.push({g.l(d)})',lambda:f'ss.push({g.s(d)})',
            lambda:f'w {r.choice(["=","+="])} "{{{g.i(d)}}}" + w',
            lambda:f'let (p{k}, q{k}) = ({g.i(d)}, {g.i(d)})\nx = p{k} - q{k}',
            lambda:f'let f{k} = |q| q + sum(xs)\n{g.r.choice(["x","s.a","xs[0]"])} = f{k}({g.i(d)})'])()
PRE+='''fn pr(p: (i64, i64)) -> i64 {
    let (a, b) = p
    a * 7 - b
}
fn key(k: i64) -> str { "k{k.abs() % 3}" }
'''
def fn(seed,j):
    g=G(seed*1000+j); r=g.r
    b=['var x = 1','var y = 2','var xs = [3, 4]','var ys = [5, 6]','var w = "w"','var s = mks(3)','var ss = [mks(1), mks(2)]','var vv = [[7, 8], [9, 1]]','var m = {"k0": 4, "k1": 5}','let acc = Acc(1)']
    n=r.randint(1,4)
    loop=r.random()<.3
    if loop: b.append('for z in 0..2 {')
    for _ in range(n):
        b.append(g.st(r.randint(0,3)))
        if r.random()<.4: b.append(f'print("{{x}} {{y}} {{xs}} {{ys}}")')
    if loop: b.append('}')
    b+=['print("{x} {y} {xs} {ys} {w}")','print("{s} {ss} {vv} {m} {acc.see()}")']
    return f'fn t{j}() {{\n'+'\n'.join(b)+'\n}\n',f't{j}()\n'
def program(seed,js):
    fs=[fn(seed,j) for j in js]
    return PRE+''.join(f for f,_ in fs)+'fn main() {\n'+''.join(c for _,c in fs)+'}\n'
