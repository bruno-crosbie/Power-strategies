import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from tr import *
P=panel(); ys=[2018,2019,2020,2021]; H=S.HRS
A=load('mask','A',ys); ev(P,A.mean(0,dtype='float32'),ys,'A: nine sparse books, masked','first-phase book A with dead nodes removed')
i=idxs(ys)
for k,m in enumerate(S.MEMBERS): ev(P,A[k],ys,f'member {m}','each part of A alone',thr=S.THR)
