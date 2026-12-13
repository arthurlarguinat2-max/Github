import struct, collections, sys
d = open(sys.argv[1], 'rb').read()
def parse(a, b, depth=0):
    out = []; o = a
    while o < b:
        if o + 6 > b: return None
        t, l = struct.unpack_from('<HI', d, o)
        if o + 6 + l > b: return None
        out.append((t, o + 6, o + 6 + l)); o += 6 + l
    return out
def tree(a, b, depth=0):
    ch = parse(a, b) if depth < 30 else None
    if ch is None or (b - a) < 6: return None
    res = []
    for t, s, e in ch:
        sub = tree(s, e, depth + 1) if e - s >= 6 else None
        res.append((t, s, e, sub))
    return res
root = tree(0, len(d))
