"""Texts, byte buffers, builders and lists built in place, with other holders
taken before and after, in loops left by break, continue, return, try and fail
(scripts/fuzz_writes.py). program(seed, js) is the source with the functions js
of that seed."""
import random
PRE='''type H = { s: str, b: bytes, l: [i64], k: i64, o: StrBuilder, w: ByteBuilder }
type E = | Bad(s: str) | Num(k: i64)
fn txt(k: i64) -> str { "text {k} long enough for the heap" }
fn buf(k: i64) -> bytes { "0123456789{k}".to_bytes() }
fn chk(k: i64) -> i64 ! E { if k % 5 == 4 { fail(Num(k)) } else { k } }
fn chs(s: str, k: i64) -> str ! E { if k % 4 == 3 { fail(Bad(s + "!")) } else { s + "." } }
fn addt(inout s: str, k: i64) -> i64 {
    for i in 0..k % 4 {
        if i == 2 { return s.len() }
        s = s + "{i}"
    }
    s = s + ";"
    s.len()
}
fn addf(inout s: str, k: i64) -> i64 ! E {
    for i in 0..4 {
        s += "f"
        let v = try chk(k + i)
        s += "{v}"
    }
    s.len()
}
fn setb(inout b: bytes, k: i64) -> i64 {
    if b.len() == 0 { return 0 }
    b.set(k.abs() % b.len(), 65 + k.abs() % 20)
    b.len()
}
fn addo(inout o: StrBuilder, k: i64) -> i64 {
    let c = o
    for i in 0..k % 4 {
        if i == 2 { return c.len() }
        o.push_str("{i};")
    }
    o.len() + c.len()
}
fn addw(inout w: ByteBuilder, k: i64) -> i64 ! E {
    let c = w
    for i in 0..3 {
        w.push_byte(48 + i)
        w.push_byte(97 + try chk(k + i))
    }
    if w.len() > 0 { w.set(0, 35) }
    w.len() - c.len()
}
fn built(k: i64) -> StrBuilder {
    let o = str_builder()
    var p = o
    p.push_str(txt(k))
    p
}
fn build(n: i64, stop: i64) -> str {
    var s = ""
    for i in 0..n {
        s = s + "a{i}" + ","
        if i == stop { return s }
    }
    s + "end"
}
fn buildf(n: i64, stop: i64) -> str ! E {
    var s = "x"
    var i = 0
    while i < n {
        s = s + try chs("y", i + stop)
        i = i + 1
    }
    s
}
fn hash(b: bytes) -> i64 {
    var h = 7
    var i = 0
    while i < b.len() {
        h = (h * 31 + b.at(i)) % 1000003
        i = i + 1
    }
    h
}
fn sum(l: [i64]) -> i64 {
    var t = 0
    for x in l { t = (t * 3 + x) % 1000003 }
    t
}
fn fst(r: str ! E) -> str { match r { Ok(s) -> s
    Err(Bad(s)) -> s
    Err(Num(k)) -> "n{k}" } }
'''
class G:
    def __init__(g,s): g.r=random.Random(s); g.k=0; g.iv=['x']
    def ch(g,c): return g.r.choice(c)()
    def sv(g): return g.r.choice(['s','s','t','h.s','ss[0]','ss[1]'])
    def bv(g): return g.r.choice(['b','b','c','h.b'])
    def lv(g): return g.r.choice(['l','l','m','h.l'])
    def ov(g): return g.r.choice(['o','o','q','h.o'])
    def wv(g): return g.r.choice(['w','w','r','h.w'])
    def i(g,d):
        v=g.r.choice(g.iv)
        c=[lambda:str(g.r.randint(0,6)),lambda:v,lambda:v]
        if d>0: c+=[lambda:f'{g.sv()}.len()',lambda:f'{g.bv()}.len()',lambda:f'{g.lv()}.len()',lambda:f'({g.i(d-1)} + {g.i(d-1)}) % 11',lambda:f'sum({g.l(d-1)})',lambda:f'hash({g.b(d-1)})',
            lambda:(lambda b:f'(if {b}.len() > 0 {{ {b}.at({g.i(0)} % {b}.len()) }} else {{ 0 }})')(g.bv()),lambda:f'(chk({g.i(d-1)}) ?? {g.i(d-1)})',lambda:f'addt({g.sv()}, {g.i(d-1)})',lambda:f'(addf({g.sv()}, {g.i(d-1)}) ?? 3)',lambda:f'setb({g.bv()}, {g.i(d-1)})',
            lambda:f'{g.ov()}.len()',lambda:f'addo({g.ov()}, {g.i(d-1)})',lambda:f'(addw({g.wv()}, {g.i(d-1)}) ?? 5)',lambda:(lambda w:f'(if {w}.len() > 0 {{ {w}.at({g.i(0)} % {w}.len()) }} else {{ 0 }})')(g.wv())]
        return g.ch(c)
    def s(g,d):
        c=[lambda:g.sv(),lambda:g.sv(),lambda:'"lit"',lambda:'"%s{%s}"'%(g.r.choice(['','q']),g.i(0)),lambda:f'txt({g.i(0)})']
        if d>0: c+=[lambda:f'({g.s(d-1)} + {g.s(d-1)})',lambda:f'({g.s(d-1)} + {g.s(d-1)} + "-")',lambda:f'build({g.i(0)} % 6, {g.i(0)})',lambda:f'(buildf({g.i(0)} % 6, {g.i(0)}) ?? {g.s(d-1)})',lambda:f'fst(buildf(4, {g.i(0)}))',lambda:f'fst(chs({g.s(d-1)}, {g.i(0)}))',
            lambda:f'{g.ov()}.to_str()',lambda:f'{g.wv()}.to_str()',lambda:f'built({g.i(0)}).to_str()',
            lambda:f'{g.b(d-1)}.to_str()',lambda:f'{g.s(d-1)}.to_upper()',lambda:f'({{\nlet u = {g.sv()}\n{g.sv()} = u + "z"\nu\n}})',lambda:f'(if {g.i(0)} > {g.i(0)} {{ {g.s(d-1)} }} else {{ {g.s(d-1)} }})',lambda:'"{%s}{%s}"'%(g.sv(),g.sv())]
        return g.ch(c)
    def b(g,d):
        c=[lambda:g.bv(),lambda:g.bv(),lambda:f'buf({g.i(0)})',lambda:f'bytes_filled({g.i(0)} % 9, 66)']
        if d>0: c+=[lambda:f'{g.wv()}.to_bytes()',lambda:f'{g.s(d-1)}.to_bytes()',lambda:f'{g.b(d-1)}.concat({g.b(d-1)})',lambda:(lambda b:f'{b}.slice({b}.len() / 3, {b}.len())')(g.bv()),lambda:(lambda b:f'{b}.slice(0, {b}.len() / 2)')(g.bv())]
        return g.ch(c)
    def l(g,d):
        c=[lambda:g.lv(),lambda:g.lv(),lambda:f'[{g.i(0)}, {g.i(0)}]']
        if d>0: c+=[lambda:f'({g.l(d-1)} + {g.l(d-1)})',lambda:f'{g.b(d-1)}.to_list()',lambda:f'{g.lv()}.map(|q| q + 1)']
        return g.ch(c)
    def exit(g):
        return g.r.choice([f'if {g.i(1)} % 3 == 1 {{ break }}',f'if {g.i(1)} % 3 == 1 {{ continue }}',f'if {g.i(1)} % 7 == 1 {{ return {g.s(1)} }}',f'if {g.i(1)} % 9 == 1 {{ fail(Bad({g.s(1)})) }}',f'let w{g.k} = try chk({g.i(1)})',f'let w{g.k} = try chs({g.s(1)}, {g.i(1)})',
           f'{g.r.choice(["s","t"])} = {g.r.choice(["s","t"])} + try chs({g.s(1)}, {g.i(1)})',f's += try chs("v", {g.i(1)})',f'l.push(try chk({g.i(1)}))'])
    def st(g,d,loop=False):
        g.k+=1;k=g.k
        app=lambda:(lambda v:[f'{v} = {v} + {g.s(1)}'+(f' + {g.s(1)}' if g.r.random()<.4 else '')])(g.sv())
        def st1(b): return [f'if {b}.len() > 2 {{',f'{b}.set({g.i(0)} % {b}.len(), {g.i(0)} % 200)','}']
        def cp(b): return [f'if {b}.len() > 3 {{',f'{b}.copy_from(1, {g.r.choice([f"{b}.slice(0, 2)",f"{b}.slice(1, 3)","buf(1).slice(0, 2)"])})','}']
        c=[app,app,app,lambda:[f'{g.sv()} += {g.s(1)}'],lambda:[f'{g.sv()} += {g.s(0)}'],lambda:[f'{g.sv()} = {g.s(1)}'],lambda:st1(g.bv()),lambda:cp(g.bv()),lambda:[f'{g.bv()}.fill({g.i(0)})'],
           lambda:[f'{g.bv()} = {g.b(1)}'],lambda:[f'{g.lv()}.push({g.i(1)})'],lambda:[f'{g.lv()} = {g.l(1)}'],lambda:(lambda v:[f'{v} = {v} + [{g.i(1)}]'])(g.lv()),lambda:[f'ss.push({g.s(1)})'],lambda:[f'h = H{{ s: {g.s(1)}, b: {g.b(1)}, l: {g.l(1)}, k: 1, o: {g.ov()}, w: {g.wv()} }}'],
           lambda:[f'x = {g.i(2)} % 1000'],lambda:[f'let f{k} = |q| q + s.len() + sum(l)',f'x = f{k}({g.i(0)}) % 1000'],lambda:[f'print("{{{g.sv()}}} {{hash({g.bv()})}} {{{g.lv()}}}")']]
        c+=[lambda:[f'{g.ov()}.push_str({g.s(1)})'],lambda:[f'{g.ov()}.push_str({g.s(1)})'],lambda:[f'{g.wv()}.push_str({g.s(1)})'],lambda:[f'{g.wv()}.push_bytes({g.b(1)})'],lambda:[f'{g.wv()}.push_byte({g.i(1)} % 200)'],
           lambda:[f'{g.ov()} = {g.ov()}'],lambda:[f'{g.wv()} = {g.wv()}'],lambda:[f'{g.ov()} = built({g.i(0)})'],lambda:(lambda w:[f'if {w}.len() > 2 {{',f'{w}.set({g.i(0)} % {w}.len(), {g.i(0)} % 200)','}'])(g.wv()),
           lambda:[f'let j{k} = {g.ov()}',f'{g.ov()}.push_str(j{k}.to_str())',f'print("{{j{k}}}")'],lambda:[f'print("{{{g.ov()}}} {{{g.wv()}}}")']]
        if loop: c+=[lambda:[g.exit()]]*4
        if d>0:
            def body(v=None):
                if v: g.iv.append(v)
                r=['if s.len() + t.len() + h.s.len() + ss[0].len() + ss[1].len() > 900 or b.len() + c.len() + h.b.len() + l.len() + m.len() + h.l.len() > 900 or o.len() + q.len() + h.o.len() + w.len() + r.len() + h.w.len() > 900 { return "big" }']+sum([g.st(d-1,True) for _ in range(g.r.randint(1,4))],[])
                if v: g.iv.pop()
                return r
            c+=[lambda:[f'for i{k} in 0..{g.r.randint(1,6)} {{']+body(f'i{k}')+['}'],lambda:[f'for i{k} in {g.l(0)} {{']+body(f'i{k}')+['}'],
                lambda:[f'var i{k} = 0',f'let n{k} = {g.bv()}.len() % 9',f'while i{k} < n{k} {{',f'i{k} = i{k} + 1']+body(f'i{k}')+['}'],
                lambda:(lambda b:[f'var i{k} = 0',f'while i{k} < {b}.len() and i{k} < 40 {{',f'x = (x * 3 + {b}.at(i{k})) % 1000']+[y for y in body() if y!='continue' and 'continue' not in y]+[f'i{k} = i{k} + 1','}'])(g.r.choice(['b','c'])),
                lambda:[f'if {g.i(1)} > {g.i(1)} {{']+(body() if loop else sum([g.st(d-1,False) for _ in range(2)],[]))+['}']]*2
        return g.ch(c)
def fn(seed,j):
    g=G(seed*1000+j); g.r.random()
    b=['var x = k','var s = ""','var t = p','var b = buf(3)','var c = b','var l = [1, 2]','var m = l','var ss = [p, "two"]','var o = str_builder()','var q = o','var w = byte_builder()','var r = w','var h = H{ s: p, b: b, l: l, k: 3, o: o, w: w }']
    for _ in range(g.r.randint(3,8)): b+=g.st(3)
    b+=['print("{x} {s} {t} {hash(b)} {hash(c)} {l} {m} {ss} {h.s} {hash(h.b)} {h.l} {o} {q} {h.o} {w} {r} {h.w}")',g.s(1)]
    return f'fn t{j}(p: str, k: i64) -> str ! E {{\n'+'\n'.join(b)+'\n}\n',''.join(f'print("{{fst(t{j}(p, {k}))}} {{p}}")\n' for k in (0,1,4))
def program(seed,js):
    fs=[fn(seed,j) for j in js]
    return PRE+''.join(f for f,_ in fs)+'fn main() {\nlet p = txt(9)\n'+''.join(c for _,c in fs)+'}\n'
