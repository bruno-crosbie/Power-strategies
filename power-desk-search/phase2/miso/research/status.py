import sys; sys.path.insert(0,'/home/user/desk/phase2/miso/src'); from pan import *
P=panel(); np.savez_compressed(O+'dd/status.npz',dates=dates.values,nodes=nodes,flag=P.flag,fill=P.fill,energy=ESP.astype('float32'))
