import sys,struct
d=open(sys.argv[1],'rb').read(); B=0x08000000
targets={int(x,16) for x in sys.argv[2:]}
for o in range(0,len(d)-4,2):
    h1,h2=struct.unpack_from('<HH',d,o)
    if (h1&0xF800)==0xF000 and (h2&0xD000)==0xD000:
        S_=(h1>>10)&1; imm10=h1&0x3FF; J1=(h2>>13)&1; J2=(h2>>11)&1; imm11=h2&0x7FF
        I1=1^(J1^S_); I2=1^(J2^S_)
        off=(S_<<24)|(I1<<23)|(I2<<22)|(imm10<<12)|(imm11<<1)
        if S_: off-=1<<25
        t=B+o+4+off
        if t in targets: print(hex(B+o),hex(t))
