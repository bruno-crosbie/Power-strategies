// Price change caused by extra zonal MW, with every bid block as a finite step.
// min over y=(dlambda, dmu_k) of sum_blocks Phi(h_place . y) + (H'w) . y,  subject to  mu_k and mu_k+dmu_k having the same sign (a constraint can be relieved to zero, not beyond).
#include <math.h>
#include <string.h>
#define KM 9
static inline double cc(double x){x=(x+1)*.5; return x<0?0:(x>1?1:x);}
static inline double ci(double x){ if(x<=-1) return 0; if(x>=1) return x; return (x+1)*(x+1)*.25;}   // integral of cc
static double fg(int n,const int*pl,const float*d,const float*mw,int K,const double*Hp,int stride,const int*fac,const double*b,const double*y,double s,double rf,double rm,double*g,double*Hs){
  double f=0; int i,j,k,last=-1; double h[KM],dl=0,G=0,Q=0; 
  for(k=0;k<K;k++){f+=b[k]*y[k]; if(g)g[k]=b[k];} if(Hs)memset(Hs,0,sizeof(double)*KM*KM);
  h[0]=1; for(k=1;k<K;k++){f+=.5*rm*y[k]*y[k]; if(g)g[k]+=rm*y[k]; if(Hs)Hs[k*KM+k]+=rm;}
  for(i=0;i<=n;i++){
    if(i==n||pl[i]!=last){
      if(last>=0&&g){for(k=0;k<K;k++)g[k]+=G*h[k]; if(Hs)for(k=0;k<K;k++)for(j=0;j<K;j++)Hs[k*KM+j]+=Q*h[k]*h[j];}
      if(i==n)break; last=pl[i]; for(k=1;k<K;k++)h[k]=Hp[(long)last*stride+fac[k-1]]; dl=0; for(k=0;k<K;k++)dl+=h[k]*y[k]; G=0;Q=0;
      f+=.5*rf*dl*dl; G+=rf*dl; Q+=rf;
    }
    double x1=(dl-d[i])/s,x0=-d[i]/s,c0=cc(x0); f+=mw[i]*(s*(ci(x1)-ci(x0))-c0*dl); if(g){G+=mw[i]*(cc(x1)-c0); if(Hs&&x1>-1&&x1<1)Q+=mw[i]*.5/s;}
  }
  return f;}
static int chol(int n,double*A,double*x){int i,j,k;for(j=0;j<n;j++){double v=A[j*KM+j];for(k=0;k<j;k++)v-=A[j*KM+k]*A[j*KM+k];if(v<=0)return 1;v=sqrt(v);A[j*KM+j]=v;for(i=j+1;i<n;i++){double u=A[i*KM+j];for(k=0;k<j;k++)u-=A[i*KM+k]*A[j*KM+k];A[i*KM+j]=u/v;}}
  for(i=0;i<n;i++){for(k=0;k<i;k++)x[i]-=A[i*KM+k]*x[k];x[i]/=A[i*KM+i];} for(i=n-1;i>=0;i--){for(k=i+1;k<n;k++)x[i]-=A[k*KM+i]*x[k];x[i]/=A[i*KM+i];} return 0;}
void solve(int nh,const long*bp,const int*pl,const float*d,const float*mw,const int*yr,const double*S,int npl,int nf,const int*cp,const int*cf,const double*mu,const double*w,double s,double rf,double rm,double*dp,double*y0,int*st){
  for(int h=0;h<nh;h++){
    int K=1+cp[h+1]-cp[h]; if(K>KM)K=KM; const int*fac=cf+cp[h]; const double*m=mu+cp[h],*Hp=S+(long)yr[h]*npl*nf; double b[KM]={0},y[KM]={0},g[KM],H[KM*KM],yn[KM],gn[KM]; int n=bp[h+1]-bp[h],k,j,z,it;
    for(z=0;z<11;z++){double v=w[h*11+z];b[0]+=v;for(k=1;k<K;k++)b[k]+=v*Hp[z*nf+fac[k-1]];}
    const int*P=pl+bp[h];const float*D=d+bp[h],*M=mw+bp[h]; double f=fg(n,P,D,M,K,Hp,nf,fac,b,y,s,rf,rm,g,H); st[h]=0;
    for(it=0;it<80;it++){
      int fr[KM],nf2=0; double pg=0,A[KM*KM],x[KM]={0};
      for(k=0;k<K;k++){int bd=0; if(k){double t=m[k-1]+y[k]; int sg=m[k-1]>0?1:-1; if(fabs(t)<1e-9&&g[k]*sg>0)bd=1;} if(!bd){fr[nf2++]=k; if(fabs(g[k])>pg)pg=fabs(g[k]);}}
      if(pg<.02||!nf2)break;
      for(k=0;k<nf2;k++){for(j=0;j<nf2;j++)A[k*KM+j]=H[fr[k]*KM+fr[j]];A[k*KM+k]=A[k*KM+k]*1.0001+1e-4;x[k]=-g[fr[k]];}
      if(chol(nf2,A,x)){st[h]=2;break;} double t=1; int ok=0;
      for(j=0;j<40;j++,t*=.5){memcpy(yn,y,sizeof(y));for(k=0;k<nf2;k++){int q=fr[k];yn[q]+=t*x[k]; if(q){double v=m[q-1]+yn[q];if((m[q-1]>0&&v<0)||(m[q-1]<0&&v>0))yn[q]=-m[q-1];}}
        double fn=fg(n,P,D,M,K,Hp,nf,fac,b,yn,s,rf,rm,0,0),dec=0;for(k=0;k<K;k++)dec+=g[k]*(yn[k]-y[k]); if(fn<=f+1e-4*dec+1e-10){ok=1;break;}}
      if(!ok)break; memcpy(y,yn,sizeof(y)); double fo=f; f=fg(n,P,D,M,K,Hp,nf,fac,b,y,s,rf,rm,g,H); if(fo-f<1e-9)break; st[h]=it==79?1:0;}
    for(z=0;z<11;z++){double v=y[0];for(k=1;k<K;k++)v+=y[k]*Hp[z*nf+fac[k-1]];dp[h*11+z]=v;} for(k=0;k<KM;k++)y0[h*KM+k]=k<K?y[k]:0;
  }}
