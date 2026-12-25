import re,csv,sys
R=[]; f=r'(-?[\d.]+|nan)'
def add(s,n,p,m,t): R.append([s,n,p,m,t])
L=lambda s:open(f'logs/{s}.txt').read().splitlines()
for l in L('ex4'):
    m=re.match(rf'(\d) \d+ worst fill {f} {f} avg fill {f} {f}',l)
    if m: add('ex4',f'NY-implied Mass Hub signal, edge>{m[1]}, fill at day worst','2003-2024',m[2],m[3]); add('ex4',f'same, edge>{m[1]}, fill at average (NOT achievable: average includes trades before NY posts)','2003-2024',m[4],m[5])
for l in L('ex5'):
    m=re.match(rf'(\w+) (\d) (avg|hilo) INC \d+ {f} {f} DEC \d+ {f} {f} both t {f}',l)
    if m:
        p='2003-2024' if m[1]=='mass' else '2020-2024'; b=f'{m[1]} virtual curve at ICE {m[3]} +/-{m[2]}'
        add('ex5',b+' INC (gross)',p,m[4],m[5]); add('ex5',b+' DEC (gross)',p,m[6],m[7]); add('ex5',b+' both (gross)',p,'',m[8])
for l in L('ex6'):
    m=re.match(rf'(\w+) (-?[\d.]+) sell n \d+ worst {f} {f} vwap {f} {f} \| buy n \d+ {f} {f}',l)
    if m:
        p='2003-2024' if m[1]=='mass' else '2020-2024'; b=f'{m[1]} limit order {m[2]} from last auction'
        add('ex6',b+' sell, conservative fill',p,m[3],m[4]); add('ex6',b+' sell, participation fill',p,m[5],m[6]); add('ex6',b+' buy',p,m[7],m[8])
for l in L('ex7'):
    m=re.match(rf'(sp15|np15) (\S+) t {f} ',l)
    if m: add('ex7',f'{m[1]} sell DA buy 15-min, block {m[2]} (gross)','Sep2020-2024','',m[3])
for l in L('ex8'):
    m=re.match(rf'(\w+) ([\d.]+) t {f} ',l)
    if m: add('ex8',f'{m[1]} off-peak 7x8 sale less ${m[2]}','Sep2020-2024','',m[3])
for l in L('ex9'):
    m=re.match(rf'(\S+) t {f} ',l)
    if m: add('ex9',f'SP15-NP15 matched virtual spread, block {m[1]}, $0.30 cost','Sep2020-2024','',m[2])
for l in L('ex10'):
    m=re.match(rf'(\w+) \d+ net/MWh {f} t {f} \| scaled t {f}',l)
    if m:
        p='2003-2024' if m[1].startswith('mass') else '2020-2024'; add('ex10',f'{m[1]} unconditional sale',p,m[2],m[3]); add('ex10',f'{m[1]} unconditional sale, risk scaled',p,'',m[4])
    m=re.match(rf"([A-H]) (\[.*?\]) t {f}",l)
    if m: add('ex10',f'basket {m[1]} {m[2]}','Oct2020-2024','',m[3])
for l in L('ex11'):
    m=re.match(rf'(\w+) edge> (\S+) n \d+ short/long \d+ \d+ net/MWh {f} t {f}',l)
    if m: add('ex11',f'{m[1]} own-hub walk-forward ridge, edge>{m[2]}','2004-2024' if m[1]=='mass' else 'walk-forward to 2024',m[3],m[4])
for l in L('ex12'):
    m=re.match(rf'\s*(.*uplift x|.*only x)(\S+) t {f}',l)
    if m: add('ex12',m[1].strip()+m[2],'Sep2020-2024','',m[3])
for l in L('ex13'):
    m=re.match(rf'(\S+) (\w+) (avg|worst) n \d+ net/MWh {f} t {f}',l)
    if m: add('ex13',f'{m[2]} pooled walk-forward ridge, edge>{m[1]}, fill {m[3]}','Oct2020-2024',m[4],m[5])
    m=re.match(rf'pjm lag range > ([\d.]+) \d+ {f} {f}',l)
    if m: add('ex13',f'pjmw sale after lagged high-low range >{m[1]}','Oct2020-2024',m[2],m[3])
for l in L('ex14'):
    m=re.match(rf'(\w+) (\d) n \d+ gross/MWh {f} t {f}',l)
    if m: add('ex14',f'{m[1]} virtual sale above ICE high +{m[2]}, settled at 15-minute price (gross)','Sep2020-2024',m[3],m[4])
for r in R:
    if r[0]=='ex5' and r[1][:4] in('sp15','np15'): r[1]+=' - 5-minute price, NOT what virtual bids settle at'
w=csv.writer(open(sys.argv[1],'w')); w.writerow(['script','name','period','net_per_mwh','t']); w.writerows(R); print(len(R))
import collections; print(collections.Counter(r[0] for r in R))
