"""Compares two lightuv.py files: <old.json> <new.json>"""
import json,sys,math
a,b=(json.load(open(p)) for p in sys.argv[1:3])
def rows(k):
    A,B=a[k],b[k]
    for n in A.keys()&B.keys():
        for x,y in (zip(A[n],B[n]) if k=='faces' and len(A[n])==len(B[n]) else [(A[n],B[n])]): yield n,x,y
for k in('faces','props'):
    r=list(rows(k)); same=sum(x is not None and y is not None and math.dist(x,y)<2e-4 for _,x,y in r); both=sum(x is not None and y is not None for _,x,y in r)
    print(k,'compared',len(r),'| same',same,'| other place',both-same,'| only old lit',sum(x is not None and y is None for _,x,y in r),'| only new lit',sum(x is None and y is not None for _,x,y in r),'| neither',sum(x is None and y is None for _,x,y in r),'| objects only old',len(a[k].keys()-b[k].keys()),'only new',len(b[k].keys()-a[k].keys()))
