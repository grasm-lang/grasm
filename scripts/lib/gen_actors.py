"""Actors and interfaces: methods of one name in several types, called on
variables, fields and elements, in loops, closures, handlers and tasks, with
`inout` and `own` arguments (scripts/fuzz_writes.py). program(seed, js) is the
source with the functions js of that seed."""
import random
PRE='''type V = { name: str, k: i64, l: [i64] }
type W = { k: i64, v: V }
type Sh = | Sq(n: i64) | Dot
interface Look {
    fn look(self) -> str
    fn size(self, k: i64) -> i64
    fn grow(self, l: [i64]) -> [i64]
}
fn mkv(k: i64) -> V { V{ name: "a text long enough for the heap {k}", k: k, l: [k, 1] } }
impl Look for V {
    fn look(self) -> str { self.name }
    fn size(self, k: i64) -> i64 { self.k + k + self.l.len() }
    fn grow(self, l: [i64]) -> [i64] { l + self.l }
}
impl Look for W {
    fn look(self) -> str { "w" + self.v.look() }
    fn size(self, k: i64) -> i64 { self.v.size(k) * 2 }
    fn grow(self, l: [i64]) -> [i64] {
        var c = l
        c.push(self.k)
        c
    }
}
impl Look for Sh {
    fn look(self) -> str { match self { Sq(n) -> "sq{n}"
        Dot -> "dot" } }
    fn size(self, k: i64) -> i64 { match self { Sq(n) -> n * k
        Dot -> k } }
    fn grow(self, l: [i64]) -> [i64] { l }
}
impl Look for i64 {
    fn look(self) -> str { "i{self}" }
    fn size(self, k: i64) -> i64 { self + k }
    fn grow(self, l: [i64]) -> [i64] { [self] + l }
}
actor Ca(z: i64) {
    var n: i64 = z
    var l: [i64] = []
    var v: V = mkv(z)
    var vs: [V] = []
    fn add(inout self, k: i64) -> i64 {
        self.n = self.n + k
        self.l.push(k)
        self.n % 1000
    }
    fn put(inout self, v: V) -> i64 {
        self.vs.push(self.v)
        self.v = v
        self.vs.len()
    }
    fn take(inout self) -> V {
        let o = self.v
        self.v = mkv(self.n)
        self.vs = []
        o
    }
    fn at(self, i: i64) -> i64 { if self.l.len() > 0 { self.l[i % self.l.len()] } else { 0 } }
    fn list(self) -> [i64] { self.l }
    fn len(self) -> i64 { self.l.len() + self.vs.len() }
    fn find(self, k: i64) -> V ! str {
        for v in self.vs { if v.k == k { return v } }
        fail("none {k}")
    }
    fn bump(inout self, inout i: i64) -> i64 {
        i = i + 1
        self.n = self.n + i
        i
    }
}
actor Cb(z: i64) {
    var m: Map[str, i64] = {}
    var t: str = "b"
    var n: i64 = z
    fn add(inout self, k: i64) -> i64 {
        self.m.set("k{k % 3}", k)
        self.t = self.t + "{k % 10}"
        self.m.len()
    }
    fn put(inout self, v: V) -> i64 {
        self.t = v.name
        self.n = v.k
        v.l.len()
    }
    fn len(self) -> i64 { self.t.len() }
    fn at(self, i: i64) -> i64 { self.m.get("k{i % 3}") ?? self.n }
}
type H = { c: Ca, d: Cb, k: i64 }
effect Tick { fn tick(k: i64) -> i64 }
fn ticks(k: i64) -> i64 / {Tick} { Tick.tick(k) + Tick.tick(k + 1) }
fn looks[T: Look](x: T, k: i64) -> i64 { x.size(k) + x.look().len() }
fn drive(c: Ca, k: i64) -> i64 {
    c.add(k)
    c.put(mkv(k))
}
fn keep(own v: V) -> V { v }
fn sum(l: [i64]) -> i64 {
    var t = 0
    for x in l { t = t + x }
    t % 1000
}
fn conv(c: Ca, k: i64) -> i64 ! str {
    let v = try c.find(k)
    c.add(v.k)
    v.k
}
'''
class G:
    def __init__(g,s): g.r=random.Random(s); g.k=0
    def ch(g,c): return g.r.choice(c)()
    def ca(g): return g.r.choice(['c','c','h.c','cs[0]','cs[i % 2]','hs[1].c'])
    def cb(g): return g.r.choice(['d','h.d','hs[0].d'])
    def an(g): return g.r.choice([g.ca,g.cb])()
    def V(g,d):
        c=[lambda:'v',lambda:'w.v',lambda:f'mkv({g.i(0)})',lambda:'vs[0]',lambda:'vs[1]']
        if d>0: c+=[lambda:f'{g.ca()}.take()',lambda:f'({g.ca()}.find({g.i(d-1)}) ?? {g.V(d-1)})',lambda:f'keep(mkv({g.i(d-1)}))']
        return g.ch(c)
    def L(g,d):
        c=[lambda:'xs',lambda:f'{g.ca()}.list()',lambda:'v.l']
        if d>0: c+=[lambda:f'{g.lk()}.grow({g.L(d-1)})']
        return g.ch(c)
    def lk(g): return g.r.choice(['v','w','sh','x','w.v','vs[1]','sq'])
    def i(g,d):
        c=[lambda:str(g.r.randint(0,4)),lambda:'x',lambda:'i',lambda:'h.k',lambda:'v.k']
        if d>0: c+=[lambda:f'{g.an()}.add({g.i(d-1)})',lambda:f'{g.an()}.put({g.V(d-1)})',lambda:f'{g.an()}.len()',lambda:f'{g.an()}.at({g.i(d-1)})',
            lambda:f'{g.lk()}.size({g.i(d-1)})',lambda:f'{g.lk()}.look().len()',lambda:f'looks({g.lk()}, {g.i(d-1)})',lambda:f'drive({g.ca()}, {g.i(d-1)})',
            lambda:f'sum({g.L(d-1)})',lambda:f'(conv({g.ca()}, {g.i(d-1)}) ?? {g.i(d-1)})',lambda:f'({g.i(d-1)} + {g.i(d-1)}) % 50',lambda:f'({g.i(d-1)} - {g.i(d-1)}).abs()',
            lambda:f'({g.ca()}.find({g.i(d-1)}) ?? {g.V(d-1)}).k',lambda:f'{g.ca()}.take().l.len()',
            lambda:f'(if {g.i(d-1)} > {g.i(d-1)} {{ {g.i(d-1)} }} else {{ {g.i(d-1)} }})',
            lambda:f'xs.map(|q| {g.an()}.add(q)).sum()' ,lambda:f'(|q| {g.an()}.add(q) + {g.lk()}.size(q))({g.i(d-1)})']
        if d>0: c+=[lambda:f'{g.ca()}.bump({g.r.choice(["x","xs[0]","w.k"])})']*4
        return g.ch(c)
    def st(g,d,loop=False):
        g.k+=1;k=g.k
        c=[lambda:[f'x = {g.i(2)} % 1000'],lambda:[f'xs.push({g.i(2)})'],lambda:[f'v = {g.V(1)}'],lambda:[f'w = W{{ k: {g.i(1)}, v: {g.V(1)} }}'],lambda:[f'vs[1] = {g.V(1)}'],
           lambda:[f'print("{{{g.lk()}.look()}} {{{g.lk()}.size({g.r.randint(0,3)})}}")'],lambda:[f'let p{k} = {g.i(2)}',f'print("{{p{k}}}")'],lambda:[f'{g.an()}.add({g.i(2)})'],lambda:[f'{g.an()}.put({g.V(1)})'],
           lambda:[f'xs[{g.i(0)} % xs.len()] = {g.i(1)}'],lambda:[f'v.l.push({g.i(1)})'],lambda:[f'cs[1] = {g.ca()}'],lambda:[f'sh = Sq({g.i(1)})'],
           lambda:[f'let c = {g.ca()}'],lambda:[f'var n{k} = 0',f'let b{k} = "abcde".to_bytes()',f'while n{k} < b{k}.len() {{',f'{g.an()}.add(b{k}.at(n{k}))',f'x = (x + {g.i(1)}) % 1000',f'n{k} = n{k} + 1','}']]
        if d>0:
            def body(): return sum([g.st(d-1,True) for _ in range(g.r.randint(1,3))],[])
            c+=[lambda:[f'for i in 0..{g.r.randint(1,3)} {{']+body()+['}'],lambda:[f'for i in {g.ca()}.list() {{']+body()+['}'],lambda:[f'if {g.i(1)} > {g.i(1)} {{']+body()+['}'],
              lambda:[f'with Tick handled_by TickHandler{{ tick: |k| {g.i(1)} + k * {g.an()}.add(k) }} {{',f'x = ticks({g.i(1)}) % 1000','}'],
              lambda:[f'var a{k} = 0',f'var b{k} = 0','parallel {',f'spawn {{ a{k} = {g.an()}.add({g.i(0)}) }}',f'spawn {{ b{k} = {g.lk()}.size({g.i(0)}) + {g.an()}.add({g.i(0)}) }}','}',f'print("{{a{k}}} {{b{k}}}")']]
        return g.ch(c)
def fn(seed,j):
    g=G(seed*1000+j); b=['var x = 1','let i = 1','var xs = [3, 4]','var v = mkv(2)','var w = W{ k: 5, v: mkv(6) }','var vs = [mkv(1), mkv(9)]','var sh = Sq(3)','let sq = Dot',
      'let c = Ca(1)','let d = Cb(2)','let h = H{ c: c, d: Cb(4), k: 2 }','let hs = [h, H{ c: Ca(7), d: d, k: 1 }]','var cs = [Ca(3), c]']
    for _ in range(g.r.randint(3,9)): b+=g.st(2)
    b+=['print("{x} {xs} {v} {w} {vs} {sh}")','print("{c.list()} {c.len()} {d.len()} {d.at(1)} {h.d.len()} {cs[0].list()} {hs[1].c.list()} {c.take()}")']
    return f'fn t{j}() {{\n'+'\n'.join(b)+'\n}\n',f't{j}()\n'
def program(seed,js):
    fs=[fn(seed,j) for j in js]
    return PRE+''.join(f for f,_ in fs)+'fn main() {\n'+''.join(c for _,c in fs)+'}\n'
