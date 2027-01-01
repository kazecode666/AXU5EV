/* Offline pulse comparison only. Omit inactive intervals at rest.
 * No feedback to the production estimator, no holdout inputs. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
static const double rad=.017453292519943295, kf=30.4/1.4142135623730951;
static double q24(double i){return round(i*16777216)/16777216;}
int main(int argc, char **argv){
  double init,mass,drag,b,load,cog,v,x0,shift;
  int id,jam,f,sign;
  int fw=atoi(argv[1]),fs=atoi(argv[2]),w=atoi(argv[3]),end=atoi(argv[4]);
  double ds[]={.5,-.5,0,0,atof(argv[5]),atof(argv[7])};
  double qs[]={0,0,.5,-.5,atof(argv[6]),atof(argv[8])};
  while(scanf("%d%lf%lf%lf%lf%lf%lf%lf%lf%d%d%d%lf",&id,&init,&mass,&drag,&b,&load,&cog,&v,&x0,&jam,&f,&sign,&shift)==13){
    if(jam||fabs(x0)>100||drag<.01||(f!=0&&f!=4&&f!=6))continue;
    double x=0,al=0,be=0,pk=0,lo=0,hi=0,amp=0,bias=0,err=0,sd=f==4?-1:1;
    int R[6]={0},p[6]={0},bad=0;
    for(int j=-1;j<6;j++){
      int width=j<4?fw:w,sample=j<4?fs:end;
      if(j==4){
        double a=.5*(R[0]-R[1]),q=.5*(R[2]-R[3]);
        amp=hypot(a,q);
        if(amp<40||2*fmax(abs(R[0]+R[1]),abs(R[2]+R[3]))>amp)bad=1;
        bias=atan2(-a,q)/rad-.006*sd*(round(1000*lo)+round(1000*hi))+shift;
        err=remainder(bias-init,360);
      }
      if(j>=0)p[j]=sd*round(1000*x);
      for(int n=0;n<1900;n++){
        double phi=(init+12*x)*rad;
        double env=(j<0||n>=width)?0:fmin(1,.05*fmin(n,width-n));
        double theta=(j<4?0:bias+.012*sd*round(1000*x))*rad;
        double d=env?q24(ds[j]*env):0,q=env?q24(qs[j]*env):0;
        al+=(d*cos(theta)-q*sin(theta)-al)*.3934693402873666;
        be+=((f==6?-1:1)*(d*sin(theta)+q*cos(theta))-be)*.3934693402873666;
        double u=v+(kf*(-al*sin(phi)+be*cos(phi))+load+cog*sin(x*2*180*rad/5)-b*v*.001)*.1/mass;
        double vn=copysign(fmax(0,fabs(u)-kf*drag*.1/mass),u);
        x+=(vn+v)*.00005;v=vn;
        if(j>=0&&n+1==sample)R[j]=sd*round(1000*x)-p[j];
        pk=fmax(pk,fabs(v));hi=fmax(hi,x);lo=fmin(lo,x);
        if((n>=sample||j<0)&&fabs(v)<1e-12)break;
      }
    }
    printf("%d %d %.5f %.6g %d %d %d %.7g %.7g %.7g %d %d %d %d\n",id,bad,err,amp,R[4],R[5],p[5]-p[4],pk,fmax(hi,-lo),x,R[0],R[1],R[2],R[3]);
  }
}
