# blends of the sparse books A with other books, each scaled to the same MWh first
import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from tr import *
P=panel(); ys=[int(y) for y in sys.argv[1].split(',')]; st=sys.argv[2]; A0=os.environ.get('A0','mask'); A=S._norm(load(A0,'A',ys).mean(0,dtype='float32'))
for z in sys.argv[3:]:
    n,al=z.split(':'); al=float(al); V=S._norm(load(n,'V',ys).astype('float32')); nm=dict(mask='yearly forecast',q_f5='constraint forecast, nodes where others clear 5 MW,',q_hub='constraint forecast, hubs and zones,',q='constraint forecast',wfut='wind-miss forecast')[n]
    ev(P,V if al<0 else S._norm(A)+al*V,ys,f'{nm} book alone' if al<0 else f'A({A0}) + {al} x {nm} book',{'mask':'first-phase B logic, sampling fixed','q_f5':'constraint forecast on nodes with other traders','q_hub':'constraint forecast on the deepest nodes','q':'day-ahead minus real-time shadow prices forecast by constraint, times learned shift factors','wfut':'node sensitivity to wind miss times recent miss'}[n],st)

if os.environ.get('TRI'):
    q=S._norm(load('q','V',ys).astype('float32')); V=S._norm(load('mask','V',ys).astype('float32')); ev(P,A+.5*q+.5*V,ys,'A + 0.5 constraint + 0.5 yearly forecast','all three signals',st)
