import socket,sys
# GCI peer for eurit_nttest: activation, monitor messages, loops
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('127.0.0.1',7012)); s.listen(1); c,_=s.accept()
ci=0xf; b=(0x55,0xaa); buf=b''; n=0; q=[]; rx=[]; msgs=[]; upci=None; up=(0,0); up_d=3
tx=dict(st='idle',i=0,m=None); mr_off=0; rst='idle'; ack=False; seen=[]; down_d=3
def mon(data,mx,mr):
    """one frame: returns (data, handshake)"""
    global mr_off,rst,rx
    if rst in('idle','gap'):
        if mx: rx.append(data); rst='byte'
        elif rst=='gap': msgs.append(bytes(rx)); rx=[]; rst='idle'
    elif not mx: rst='gap'
    mr_off=0 if mr else mr_off+1
    t=tx
    if t['st']=='idle' and q and mr_off>=2: t.update(st='byte',i=0,m=q.pop(0),ack=False)
    elif t['st']=='gap': t['st']='byte'
    elif t['st']=='byte':
        if not mr and t['i']: t['ack']=True
        elif mr and (t['i']==0 or t['ack']):
            t['ack']=False; t['i']+=1; t['st']='end' if t['i']==len(t['m']) else 'gap'; t['n']=0
    elif t['st']=='end':
        t['n']+=1
        if t['n']==2: t['st']='idle'
    d=t['m'][t['i']] if t['st'] in('byte','gap') else 0xff
    return d,(2 if rst!='byte' else 0)|(0 if t['st']=='byte' else 1)
def ck(ok,t): print('PASS' if ok else 'FAIL',t,flush=True)
T=lambda x:int(x*8000)
c.sendall(bytes([0xff,0xff,0xff,0xff])*320)
ev={}
def at(t): 
    def d(f): ev[T(t)]=f
    return d
def setci(x):
    global ci; ci=x
@at(1.0)
def _(): ck(upci==0xc or upci==8,'AR/AI up (%s)'%upci)
@at(1.5)
def _(): ck(upci==0xc,'activated'); ck(up==(0x3c,0xff),'B1 from TE %02x %02x'%up); ck(msgs and msgs[-1]==b'\x1a','Q = 1010 (Q1 first) %s'%msgs); msgs.clear(); q.extend([b'\x1a',b'\x80\x00',b'\x82\x62',b'\x80\x02'])
@at(2.2)
def _(): ck(msgs==[b'\x80\x42',b'\x82\x62'],'id, loop register %s'%msgs); ck(up==(0x55,0xaa),'SB1 and SB2 loops'); q.append(b'\x82\x02')
@at(4.0)
def _(): q.append(b'\x81\x88')
@at(4.3)
def _(): msgs.clear()
@at(4.5)
def _(): ck(not msgs,'multiframe disabled'); q.append(b'\x81\x08'); 
@at(4.8)
def _(): ck(len(msgs)>=2,'Q every multiframe %d'%len(msgs)); q.append(b'\x81\x80')
@at(5.0)
def _(): setci(4)
@at(5.3)
def _(): ck(upci==4,'RSY answered %s'%upci); setci(8)
@at(5.6)
def _(): ck(upci==0xc,'resynchronized'); setci(0)
@at(5.9)
def _(): ck(upci==0xf,'DI after DR'); setci(0xf)
@at(6.1)
def _(): setci(10)
@at(6.4)
def _(): ck(upci==0xc,'AI in loop 2 %s'%upci); setci(14)
@at(6.7)
def _(): ck(up==(0x55,0xaa),'loop 2 %02x %02x'%up); setci(1)
@at(6.9)
def _(): ck(upci==0,'TIM in reset'); setci(0xf)
@at(7.1)
def _(): ck(upci==8,'AR from the TE after reset')
while True:
    try: d=c.recv(65536)
    except OSError: break
    if not d: break
    buf+=d; out=bytearray()
    while len(buf)>=4:
        f,buf=buf[:4],buf[4:]
        up=(f[0],f[1]); u=f[3]>>2&15
        if u!=upci: print('%.3f C/I %x'%(n/8000,u)); upci=u
        if n==T(0.3): setci(0x8)
        if u==0xc and ci==8 and n<T(5.5): setci(0xc)
        if n in ev: ev[n]()
        m,h=mon(f[2],not f[3]&1,not f[3]&2)
        if ci==8 and u==0xc: pass
        out+=bytes([b[0],b[1],m,0xc0|ci<<2|h]); n+=1
    try: c.sendall(out)
    except OSError: break
