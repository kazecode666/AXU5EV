/* Host only. The controller sees only the quantized incremental encoder. */
#include <assert.h>
#include <stdint.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef SIL
#include "AXU5EV_Motor_Control_System.h"
#define Y AXU5EV_Motor_Control_System_Y
#define DW AXU5EV_Motor_Control_System_DW
void begin(void);
void frame(unsigned,unsigned,double*,double*,double*);
#else
#include "microstep.h"
#include "microstep_initialize.h"
#endif
enum { EST=1, SWITCH, VERSION, REVERSE, SPIKE, PHASES, PUSH, STICK, ASYM, CHAIN,
       COG, GAIN, DELAY, JAM, LAST_SWITCH, CURRENT, POSITION, QUADRATURE };
static const double deg=0.017453292519943295, kf=30.4/1.4142135623730951;
static double fixed(double x,int bits) { return ldexp(round(ldexp(x,bits)),-bits); }

int main(int argc,char **argv)
{
    double shift,init,mass,drag,visc,load,cog,v0,x0;
    int jam,fault,sign,id;
    const int monitor=argc>1 ? atoi(argv[1]) : -1;
#ifndef SIL
    microstep_initialize();
#endif
    while (scanf("%d%lf%lf%lf%lf%lf%lf%lf%lf%d%d%d%lf",&id,&init,&mass,&drag,&visc,&load,
                 &cog,&v0,&x0,&jam,&fault,&sign,&shift)==13) {
        const int base=(int)round(x0*1000);
        double x=0,v=v0,a=0,b=0,alpha=0,beta=0,lo=0,hi=0,path=0,imax=0,brake=0;
        double d=0,q=0,bias=0,e=0,th=0,end_v=0,end_x=0,last_x=0,forward=0,back=0;
        double actual=NAN, unit=NAN, cosine=NAN, true_phase=NAN;
        const double ripple=fault==COG ? 1.5 : cog;
        const double net=(fault==ASYM ? fmin(drag,.2) : drag)*kf-fabs(load)-fabs(ripple);
        const int bounded=net>0 && fault!=PUSH && fault!=CHAIN;
        if (!bounded) brake=NAN;
        double peak=fabs(v0), fit_span=0, stop=NAN, after700=NAN, stop_bound=NAN;
        int peak_n=0, settled=-1;
        double frozen=NAN, first=NAN, latch_error=NAN;
        int n,ok=0,why=0,trip=0,wrap=0,sat=0,truth=0,valid=0;
        uint32_t prev=(uint32_t)base;
        double delayed[6]={0};
#ifdef SIL
        double cmd[20]={0},cfg[]={.03,.10,.40,0,0,5},out[69]={0};
        begin();
        cmd[7]=cmd[15]=1;
        for (int j=0;j<1000;j++) frame(j,(uint32_t)base,cmd,cfg,out);
        double *s=DW.probe;
#else
        double s[26]={0};
#endif
        if (id==monitor) fprintf(stderr,"n,raw,x_mm,v_mm_s,d,q,bias,angle,alpha,beta,force,reason\n");
        for (n=0;n<=74000;n++) {
            int count=(int)round(x*1000);
            if (fault==REVERSE) count=-count;
            if (fault==SPIKE && n==620) count+=501;
            const uint32_t raw=(uint32_t)(base+count);
            wrap|=(raw>prev ? raw-prev : prev-raw)>0x80000000u;
            prev=raw;
            const double xp=.001*(count+base);
            /* Host injection only, before atan2 and the *single* latch.
             * Rotate the half-difference vector, preserving its norm and
             * both common modes. Restore the original diagnostics below. */
            double saved[4]={0};
            if (n==30000 && shift!=0) {
                double ra=(s[0]-s[1])*.5,rb=(s[2]-s[3])*.5;
                double ca=cos(shift*deg),sa=sin(shift*deg);
                double da=ra*(ca-1)-rb*sa, db=rb*(ca-1)+ra*sa;
                for (int j=0;j<4;j++) saved[j]=s[j];
                s[0]+=da; s[1]-=da; s[2]+=db; s[3]-=db;
            }
#ifdef SIL
            int fixed_angle=n<30000;
            cmd[16]=n==0;
            cmd[6]=n>=42000 && fault!=CURRENT;
            if (fault==CURRENT) {
                cmd[3]=n>=42000;
                cmd[4]=(n>=43000 && n<43100) ? sign*.15 : 0;
            } else if (fault==POSITION) cmd[5]=n>=42000;
            else if (n>=43000) cmd[1]=n<53000 ? 5*sign : n<57000 ? 0 : n<69000 ? -5*sign : 0;
            frame(1000+n,raw,cmd,cfg,out);
            assert(fabs(Y.position_mm-xp)<1e-7);
            d=out[41]; q=out[42]; bias=out[44];
            if (n<42000 && !s[18]) {
                assert(out[4]==(n<10000 ? 1 : n<30000 ? 2 : 3));
                assert(!out[3] && out[45]==fixed_angle && out[46] && out[48]);
            }
            if (n>=42000) {
                assert(out[3] && out[4]==4 && !out[45] && out[46] && out[48]);
                if (n==42000) assert(d==0 && q==0);
                if (fabs(Y.speed_mm_s)>=100 || fabs(xp)>=120) { trip=1;break; }
                sat|=fabs(q)>=1.2;
            }
#else
            microstep(s,n,xp,&d,&q);
            bias=s[17];
#endif
            if (n==30000 && shift!=0) {
                for (int j=0;j<4;j++) s[j]=saved[j];
                double ref=atan2(s[1]-s[0],s[2]-s[3])/deg-.006*(s[11]+s[12]);
                /* A rotated vector cannot force the latch on a failed fit. */
                if (s[18]) assert((s[18]==5 || s[18]==6) && s[17]==0 && !valid);
                else assert(fabs(remainder(bias/deg-ref-shift,360))<1e-8);
            }
            if (n==30051) first=count+base;
            if (n<42000 && s[18]) why=(int)s[18];
            if (fault==VERSION && n==10621) why=11;
            if (fault==EST && n>=30000) bias+=150*deg;
            if (fault==SWITCH && n>=30000) bias+=180*deg;
            if (fault==LAST_SWITCH && n==42000) {
                bias+=180*deg;
                if (fixed(bias,32)!=fixed(th,32)) why=10;
            }
            if (why) {
                if (id==monitor) fprintf(stderr,"%d,%u,%.8f,%.8f,%.6f,%.6f,%.17g,nan,%.8f,%.8f,nan,%d\n",
                                         n,raw,x,v,d,q,bias,alpha,beta,why);
                break;
            }
            if (n<42000) assert(hypot(d,q)<=.50000001);
            if (n==30000) {
                valid=1;
                frozen=bias;
                latch_error=remainder(frozen/deg+12*x0-init,360);
            }
            if (n>=30000 && fault!=EST && fault!=SWITCH) assert(bias==frozen);
            const double phi=(init+12*x)*deg;
            if (n==42000) {
                ok=1; end_v=v; end_x=x;
                truth=!(jam || fault==JAM) && peak<=35 && fabs(v)<=1 &&
                      fmax(fabs(lo),fabs(hi))<=3 && x0+lo> -110 && x0+hi<110;
            }
            /* At P0 the preceding current request uses this slot's QEP. */
            int phase=(int)((int32_t)raw%30000);
            if (phase<0) phase+=30000;
            int64_t encoder=((int64_t)phase*943231700270LL+524288)>>20;
            int64_t selected=encoder+(int64_t)llround(ldexp(fmod(th,360*deg),32));
            if (selected >= 0x6487ed511LL) selected-=0x6487ed511LL;
            double theta=n<=30000 ? 0 : selected*0x1p-32;
            if (n==42000) {
                /* Independent virtual +q, even when P0 requests zero.
                 * Encoder reversal is already in raw. */
                actual=theta/deg;
                true_phase=phi/deg;
                e=remainder((fault==PHASES ? 180-actual-true_phase : actual-true_phase),360);
                double ua=-sin(theta), ub=cos(theta);
                if (fault==GAIN) ub*=.85;
                if (fault==PHASES) ub=-ub;
                double norm=hypot(ua,ub);
                if (norm>0) {
                    unit=-ua*sin(phi)+ub*cos(phi);
                    cosine=unit/norm;
                }
            }
            double al=a*cos(theta)-b*sin(theta),be=a*sin(theta)+b*cos(theta);
            if (fault==PHASES) be=-be;
            if (fault==DELAY) {
                int j=2*(n%3);
                double aa=delayed[j],bb=delayed[j+1];
                delayed[j]=al; delayed[j+1]=be; al=aa; be=bb;
            }
            alpha+=(al-alpha)*(1-exp(-.5));
            beta+=((fault==GAIN ? .85 : 1)*be-beta)*(1-exp(-.5));
            double force=kf*(-alpha*sin(phi)+beta*cos(phi));
            if (id==monitor)
                fprintf(stderr,"%d,%u,%.8f,%.8f,%.6f,%.6f,%.17g,%.17g,%.8f,%.8f,%.8f,%d\n",
                        n,raw,x,v,d,q,bias,theta,alpha,beta,force,why);
            a=fixed(d,24); b=fixed(q,24); th=bias;
            double ext=load+ripple*sin(x*2*180*deg/5);
            if (fault==PUSH && n>30000) ext-=30;
            if (fault==CHAIN) ext+=1.5-.35*x;
            if (fault==POSITION && n>=43000 && n<43200) ext+=sign*6;
            double dragA=drag;
            if (fault==STICK && v==0) dragA=.25;
            if (fault==ASYM && v>0) dragA=.2;
            const double fv=v+(force+ext-visc*v*.001)*.1/mass;
            const double next=jam || fault==JAM ? 0 :
                copysign(fmax(0,fabs(fv)-kf*dragA*.1/mass),fv);
            const double dx=(next+v)*.00005;
            x+=dx;v=next;
            if (n<42000) {
                lo=fmin(lo,x); hi=fmax(hi,x); path+=fabs(dx);
                if (fabs(v)>peak) { peak=fabs(v); peak_n=n+1; } imax=fmax(imax,hypot(alpha,beta));
                if (n<30000) fit_span=hi-lo;
                if (bounded) {
                    /* Bound all remaining current impulse as instantaneous
                     * acceleration, omit damping, allow a final partial tick. */
                    const double u=fabs(v)+.1*kf/mass*hypot(alpha,beta)/expm1(.5);
                    stop_bound=fabs(x)+mass*u*u*.0005/net+.0001*u;
                    brake=fmax(brake,stop_bound);
                }
            }
            /* An unsafe R2 takeover already disproves the old gate.
             * Do not follow it into an invalid closed-loop trajectory. */
            if (ok && (fabs(e)>30 || !truth || !(cosine>=cos(30*deg)) || fault==REVERSE || fault==PHASES)) break;
            if (n==52999) forward=x-end_x;
            if (n==57000) last_x=x;
            if (n==68999) back=x-last_x;
#ifndef SIL
            if (n==42005) break;
#endif
        }
        /* Unknown is not a successful rejection. No extrapolation from
         * abort velocity. A fixed offset has at most 0.006 degree QEP
         * rounding, plus Q32. Mirrors have independent assembly labels. */
        const int mirror=fault==REVERSE || fault==PHASES;
        if (!ok) {
            e=end_v=end_x=NAN;
            int negative=mirror || fault==LAST_SWITCH || fabs(latch_error)>30.00601 ||
                peak>35 || fmax(hi,-lo)>3 || x0+lo<=-110 || x0+hi>=110;
            truth=valid && negative ? 0 : -1;
        } else {
            truth=truth && !mirror && fabs(e)<=30 && cos(e*deg)>=cos(30*deg);
        }
        if (!ok) {
            /* Zero command at revocation. Continue the actual current and
             * mechanical state independently of the work-energy estimate. */
            double z=x,u=v,ia=alpha,ib=beta;
            if (n==0 && bounded) stop_bound=0;
            for (int j=1;j<=20000;j++) {
                ia*=exp(-.5); ib*=exp(-.5);
                const double phi=(init+12*z)*deg;
                double ext=load+ripple*sin(z*2*180*deg/5);
                if (fault==PUSH && n+j-1>30000) ext-=30;
                if (fault==CHAIN) ext+=1.5-.35*z;
                double friction=drag;
                if (fault==STICK && u==0) friction=.25;
                if (fault==ASYM && u>0) friction=.2;
                double free_v=u+(kf*(ib*cos(phi)-ia*sin(phi))+ext-visc*u*.001)*.1/mass;
                double next=jam || fault==JAM ? 0 :
                    copysign(fmax(0,fabs(free_v)-kf*friction*.1/mass),free_v);
                z+=(u+next)*.00005; u=next;
                if (j==700) after700=z;
                if (u!=0) settled=-1;
                if (u==0 && settled<0) settled=j;
                if (j>=700 && settled>0 && j-settled>=120) {stop=z;break;}
            }
        } else stop_bound=NAN;
        const double projection=cos(e*deg);
        const int original=truth;
        if (ok) truth=!isfinite(cosine) ? -1 : truth && cosine>=cos(30*deg);
        printf("%d,%d,%d,%d,%d,%.12g,%.12g,%.8f,%.8f,%.8f,%.7f,%.7f,%.7f,%.7f,%.7f,%d,%d,%d,%d,%.7f,%.7f,%.7f,%.7f",
               id,ok,why,valid,truth,e,projection,fmax(hi,-lo),hi-lo,path,peak,imax,end_v,end_x,brake,
               n<42000?n:42000,wrap,trip,sat,forward,back,x,v);
        for (int i=0;i<23;i++) printf(",%.10g",s[i]);
        printf(",%.0f,%.12g,%.12g,%.12g,%.12g,%.12g,%d,%d,%d",first,latch_error,
               actual,true_phase,cosine,unit,original,ok ? unit>=cos(30*deg) : -1,peak_n);
        printf(",%.12g,%.12g,%.12g,%.12g,%.12g,%.12g,%d,%.12g,%.12g,%.12g,%.12g\n",
               fit_span,ok ? NAN:x,ok ? NAN:v,stop_bound,after700,stop,settled,
               bounded ? net : NAN,ripple,peak,brake);
    }
}
