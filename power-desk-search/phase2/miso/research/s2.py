import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from tr import *
P=panel(); ys=[int(y) for y in sys.argv[1].split(',')]; st=sys.argv[2]
WHY=dict(hub='hubs, load zones and interfaces only: deepest and hardest to disconnect',follow5='only nodes where other traders cleared 5 MW or more, bids 95 days old',follow20='same at 20 MW',strict='only public bids 95 days old for the mask, no report',fast='windows of 20 and 30 days',slow='windows of 270 and 365 days',more='twice as many positions',few='half as many positions',lam3='three times the shrinkage',lag8='prices one day later',lag10='prices three days later',lag14='prices seven days later')
for n in sys.argv[3:]: ev(P,load(n,'A',ys).mean(0,dtype='float32'),ys,'A variant '+n,WHY.get(n,''),st)
