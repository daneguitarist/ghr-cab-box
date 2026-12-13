# Pull the bit-field diagrams out of ADI's SHARC Programming Reference (chapter 10/12)
# using the table's own cell dividers, so field positions come from the drawing.
import pdfplumber, sys, re
pdf=pdfplumber.open(sys.argv[1])
first,last=int(sys.argv[2]),int(sys.argv[3])
for pno in range(first,last+1):
    p=pdf.pages[pno-1]
    words=p.extract_words(keep_blank_chars=False)
    vr=[r for r in p.rects if r['x1']-r['x0']<1.5 and r['bottom']-r['top']>5]
    # header rows: lines of words that are all integers 0..47, at least 5 of them
    rows={}
    for w in words:
        rows.setdefault(round(w['top']),[]).append(w)
    heads=[]
    for y,ws in sorted(rows.items()):
        nums=[w for w in ws if re.fullmatch(r'\d{1,2}',w['text']) and int(w['text'])<=47]
        if len(nums)>=5 and len(nums)==len(ws):
            # bits must be consecutive descending
            vals=[int(w['text']) for w in sorted(nums,key=lambda w:w['x0'])]
            if all(vals[i]-1==vals[i+1] for i in range(len(vals)-1)):
                heads.append((y,sorted(nums,key=lambda w:w['x0'])))
    # title lines: anything above, use the nearest "Type" text
    titles=[(round(w['top']),w) for w in words]
    for hi,(y,nums) in enumerate(heads):
        nexty=heads[hi+1][0] if hi+1<len(heads) else 10**9
        # tall dividers starting near the header
        cand=[r for r in vr if abs(r['top']-(y-3.5))<4]
        tall=[r for r in cand if r['bottom']-r['top']>20]
        if not tall: 
            print(f'p{pno} y{y}: no dividers'); continue
        bottom=max(r['bottom'] for r in tall)
        xs=sorted(set(round((r['x0']+r['x1'])/2,1) for r in tall))
        bits=[(int(w['text']),(w['x0']+w['x1'])/2) for w in nums]
        # cell edges between bits
        def bit_at(x):
            return min(bits,key=lambda b:abs(b[1]-x))[0]
        # caption: nearest text line above header within 40pt that isn't numbers
        cap=[' '.join(w['text'] for w in sorted(ws,key=lambda w:w['x0'])) for yy,ws in sorted(rows.items()) if y-45<yy<y-2]
        print(f'== p{pno} y{y} caption: {" | ".join(cap)}')
        # fields between consecutive dividers
        for a,b in zip(xs,xs[1:]):
            fb=[n for n,x in bits if a<x<b]
            if not fb: continue
            lab=[w for w in words if a-1<(w['x0']+w['x1'])/2<b+1 and y+5<w['top']<bottom-1]
            lab.sort(key=lambda w:(round(w['top']),w['x0']))
            txt=' '.join(w['text'] for w in lab)
            print(f'  [{max(fb)}:{min(fb)}] {txt}')
