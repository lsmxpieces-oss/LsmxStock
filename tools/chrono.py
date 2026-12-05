import sys, re, json, pdfplumber
def parse(path):
    lines=[]
    with pdfplumber.open(path) as p:
        for pg in p.pages: lines += (pg.extract_text() or '').split('\n')
    inv=re.search(r'N° Facture : (\S+)', '\n'.join(lines)).group(1)
    sub=float(re.search(r'Sous-Total HT ([\d.]+)', '\n'.join(lines)).group(1))
    rem=re.search(r'Remise sur l.ensemble de vos envois \((\d+) %\) -([\d.]+)', '\n'.join(lines))
    tot=float(re.search(r'Total HT ([\d.]+)', '\n'.join(lines).split('Sous-Total')[1]).group(1))
    pr=re.compile(r'^\d+ (?:(\d\d/\d\d/\d{4}) )?(?:O\d+ )?([A-Z]{2}\d{9}[A-Z]{2}) (\d{5}) (\d{5}) ([\d.]+)(?: P)? (.+?) ([\d.]+) N$')
    ex=re.compile(r'^\d+ (Livraison à domicile|Assurance \([\d.]+\)|[A-Za-zéèàç\' ]+?) ([\d.]+) N$')
    rf=re.compile(r'^\d+ (\d{3,8}) N$')
    parcels=[];cur=None;date=None
    for l in lines:
        l=l.strip();m=pr.match(l)
        if m:
            date=m.group(1) or date
            cur={'track':m.group(2),'date':date,'cp':m.group(4),'kg':float(m.group(5)),'prod':m.group(6),'ht':float(m.group(7)),'extras':[],'ref':None};parcels.append(cur);continue
        m=rf.match(l)
        if m and cur: cur['ref']=m.group(1);continue
        m=ex.match(l)
        if m and cur and not l.startswith('Sous'):
            cur['extras'].append([m.group(1),float(m.group(2))]);cur['ht']=round(cur['ht']+float(m.group(2)),2)
    s=round(sum(p['ht'] for p in parcels),2)
    pct=int(rem.group(1)) if rem else 0
    for p in parcels:
        ass=sum(v for k,v in p['extras'] if k.startswith('Assurance'))  # la remise ne s'applique pas à l'assurance
        p['htNet']=round((p['ht']-ass)*(1-pct/100)+ass,2);p['ttc']=round(p['htNet']*1.2,2)
    return {'invoice':inv,'sousTotalHT':sub,'sumLines':s,'remisePct':pct,'totalHT':tot,'totalTTC':round(tot*1.2,2),'sumHTNet':round(sum(p['htNet'] for p in parcels),2),'sumTTC':round(sum(p['ttc'] for p in parcels),2),'ok':abs(s-sub)<0.011,'parcels':parcels}
if __name__=='__main__':
    print(json.dumps(parse(sys.argv[1]),ensure_ascii=False))
