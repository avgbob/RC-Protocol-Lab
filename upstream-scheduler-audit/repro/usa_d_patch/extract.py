import re,sys
def fn(src,name):
    m=re.search(r'^static [^\n;]*\b'+name+r'\([^;\n]*\)\s*\n\{.*?^\}',src,re.S|re.M)
    assert m,name; return m.group(0)
s=open(sys.argv[1],newline='').read().replace('\r\n','\n')
m=open(sys.argv[2],newline='').read().replace('\r\n','\n')
names=['XN297_scramble_init','XN297_scramble_byte','XN297_crc_scramble','XN297_unscramble_crc','XN297_WriteEnhancedPayload','XN297_ReceivePayload','XN297_ReadEnhancedPayload']
defs=[fn(s,n) for n in names]
order=sorted(defs,key=lambda d:s.index(d))
print("/*extracted verbatim*/"); print('\n'.join(re.findall(r'^#define\s+XN297_SCRAMBLE\w*.*$',s,re.M))); print('\n'.join(order))
