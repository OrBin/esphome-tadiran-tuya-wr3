import sys, struct, re
from capstone import *
d=open(sys.argv[1],'rb').read()
B=0x08000000
start,end=int(sys.argv[2],16),int(sys.argv[3],16)
def s_at(a):
    o=a-B
    if 0<=o<len(d):
        m=re.match(rb'[ -~]{3,}\x00', d[o:o+80])
        if m: return '"'+m.group()[:-1].decode()+'"'
    return None
md=Cs(CS_ARCH_ARM, CS_MODE_THUMB|CS_MODE_MCLASS); md.detail=False
off=start
while off<end:
    insns=list(md.disasm(d[off:end], B+off))
    if not insns: 
        off+=2; continue
    for i in insns:
        c=''
        m=re.search(r'\[pc, #(0x[0-9a-f]+|\d+)\]', i.op_str)
        if i.mnemonic.startswith('ldr') and m:
            a=((i.address+4)&~3)+int(m.group(1),0)
            o=a-B
            if 0<=o<len(d)-3:
                v=struct.unpack_from('<I',d,o)[0]
                c='; =0x%08x %s'%(v, s_at(v) or '')
        print('%08x: %-8s %-30s %s'%(i.address,i.mnemonic,i.op_str,c))
    off=insns[-1].address-B+insns[-1].size
    if off<end: off+=2
