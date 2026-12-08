import re, sys, statistics
from datetime import datetime
def crc(b):
    c = 0xFFFF
    for x in b:
        c ^= x
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c
def ts(s): return datetime.strptime(s, '%H:%M:%S.%f')
reqs = resps = bad_crc = foreign = timeouts = 0
lat = []; pending = None; last = {}; changes = []
for line in open(sys.argv[1], errors='ignore'):
    m = re.match(r'\[(\d\d:\d\d:\d\d\.\d+)\].*uart_debug.*(>>>|<<<) ([0-9A-F:]+)', line)
    if 'Stop waiting' in line: timeouts += 1
    if not m: continue
    t, d, hx = ts(m.group(1)), m.group(2), bytes.fromhex(m.group(3).replace(':', ''))
    if d == '>>>':
        reqs += 1
        pending = (t, hx[1], int.from_bytes(hx[2:4], 'big'))
        continue
    resps += 1
    ok = len(hx) >= 4 and crc(hx[:-2]) == int.from_bytes(hx[-2:], 'little')
    if not ok: bad_crc += 1; print('bad crc', m.group(1), hx.hex(' ')); continue
    if not pending or hx[0] != 1 or hx[1] != pending[1]:
        foreign += 1; print('foreign', m.group(1), hx.hex(' ')); continue
    lat.append((t - pending[0]).total_seconds() * 1000)
    if hx[1] & 0x80: print('exception', m.group(1), hx.hex(' ')); continue
    key = ('H' if pending[1] == 3 else 'I') + str(pending[2])
    v = int.from_bytes(hx[3:5], 'big', signed=True)
    if last.get(key) != v:
        if key in last: changes.append((m.group(1), key, last[key], v))
        last[key] = v
    pending = None
print(f'requests {reqs}, responses {resps}, bad CRC {bad_crc}, foreign {foreign}, timeouts {timeouts}')
if lat: print(f'latency ms: min {min(lat):.0f} median {statistics.median(lat):.0f} max {max(lat):.0f} (log timestamps, coarse)')
print('changes:'); [print(' ', *c) for c in changes]
print('final:', last)
