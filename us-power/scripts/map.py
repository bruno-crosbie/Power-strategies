# lower-48 state outlines from us-atlas (Census), Albers projection shared with the weather grid
import json,math
T=json.load(open('/tmp/us/map/package/states-10m.json'));s=T['transform']['scale'];t=T['transform']['translate'];arcs=[]
for a in T['arcs']:
    x=y=0;o=[]
    for dx,dy in a:x+=dx;y+=dy;o.append((x*s[0]+t[0],y*s[1]+t[1]))
    arcs.append(o)
r=math.radians;p1,p2,p0,l0=r(29.5),r(45.5),r(37.5),r(-96);n=(math.sin(p1)+math.sin(p2))/2;C=math.cos(p1)**2+2*n*math.sin(p1);q0=math.sqrt(C-2*n*math.sin(p0))/n
def pr(lo,la):
    q=math.sqrt(C-2*n*math.sin(r(la)))/n;th=n*(r(lo)-l0);return q*math.sin(th)*1200+480,(-(q0-q*math.cos(th)))*1200+300
def simp(p,e):
    if len(p)<3:return p
    (x1,y1),(x2,y2)=p[0],p[-1];L=math.hypot(x2-x1,y2-y1) or 1e-9;m=0;k=0
    for i in range(1,len(p)-1):
        d=abs((x2-x1)*(y1-p[i][1])-(x1-p[i][0])*(y2-y1))/L if L>1e-6 else math.hypot(p[i][0]-x1,p[i][1]-y1)
        if d>m:m,k=d,i
    return simp(p[:k+1],e)[:-1]+simp(p[k:],e) if m>e else [p[0],p[-1]]
A=[None]*len(arcs)
def arc(i):
    j=i if i>=0 else ~i
    if A[j] is None:
        q=[pr(*c) for c in arcs[j]]
        A[j]=simp(q,.7) if q[0]!=q[-1] else simp(q[:len(q)//2+1],.7)[:-1]+simp(q[len(q)//2:],.7)
    return A[j] if i>=0 else A[j][::-1]
out={}
for g in T['objects']['states']['geometries']:
    if g['id'] in('02','15','72','78','66','60','69'):continue
    P=g['arcs'] if g['type']=='MultiPolygon' else [g['arcs']];d=''
    for poly in P:
        for ring in poly:
            q=[]
            for i in ring:q+=arc(i)[(1 if q else 0):]
            ar=abs(sum(q[i][0]*q[i-1][1]-q[i-1][0]*q[i][1] for i in range(len(q))))/2
            if ar<12:continue
            d+='M'+'L'.join(f'{x:.0f} {y:.0f}' for x,y in q)+'Z'
    out[g['properties']['name']]=d
json.dump(out,open('/tmp/us/map/states.json','w'));print(len(out),sum(map(len,out.values())),pr(-125,49),pr(-67,45),pr(-81,25))
