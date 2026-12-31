/* Offline only. Link with the PR120 adapter and unchanged e4_04 ERT.
 * The alternative stator current vectors ONLY exist inside this plant. */
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include "AXU5EV_Motor_Control_System.h"

#define Y AXU5EV_Motor_Control_System_Y
void begin(void);
void frame(unsigned, unsigned, double *, double *, double *);
static const double deg = 0.017453292519943295, kf = 30.4 / 1.4142135623730951, dt = .0001;

typedef struct {
    double initial, mass, drag, damping, load, cog, v, origin, amps, angle;
    int pre, end, jam, fault, target, id;
} Test;
enum { SWAP_BC=1, INVERT_QEP, GLITCH, BAD_ANGLE, EXTERNAL_FORCE, CURRENT, POSITION };

typedef struct { double lo, hi; } Range;
static void extend(Range *r, double x)
{
    r->lo = fmin(r->lo,x);
    r->hi = fmax(r->hi,x);
}
static double span(Range r) { return r.hi-r.lo; }
static double q24(double a) { return round(a*0x1p24)*0x1p-24; }

static void run(Test t)
{
    double cmd[20]={0}, cfg[]={.03,.10,.40,0,0,5}, out[69]={0};
    double x=0, v=t.v, alpha=0, beta=0, a=0, b=0, pre=0, hold=0, bias=0;
    double vmax=0, imax=0, step=0, excursion=0, err=0, residual=0, exit_v=0, tail=0;
    double delivered=0, qmax=0, phase_peak=0, thrust=0, first_v=0, start_x=0;
    double reverse_v=0, reverse_x=0, peak_span=0, brake=0, sensed=0;
    Range w1={1e9,-1e9}, w2=w1, second=w1, travel={0,0};
    int crossed=0, sat=0, trip=0, ok=0, good=0, stages=0, n=0;
    const char *reason="travel";
    begin();
    cmd[7]=cmd[15]=1;
    const int base=(int)round(1000*t.origin);
    for (int i=0;i<1000;i++) frame(i,(uint32_t)base,cmd,cfg,out);
    uint32_t last=(uint32_t)base;
    for (n=0;n<=42000+(t.target ? 32000:0);n++) {
        int delta=(int)round(1000*x);
        if (t.fault==INVERT_QEP) delta=-delta;
        if (t.fault==GLITCH && n==43000) delta+=501;
        uint32_t raw=(uint32_t)(base+delta);
        crossed |= (raw>last ? raw-last : last-raw)>0x80000000u;
        last=raw;
        cmd[16]=n==0;
        cmd[6]=n>=42000 && t.fault!=CURRENT;
        if (t.fault==CURRENT) {
            cmd[3]=n>=42000;
            cmd[4]=n>=43000 && n<43100 ? t.target*.15 : 0;
        } else if (t.fault==POSITION) {
            cmd[5]=n>=42000;
        } else if (n>=43000) {
            cmd[1]=n<53000 ? t.target : n<57000 ? 0 : n<69000 ? -t.target : 0;
        }
        frame(1000+n,raw,cmd,cfg,out);
        const double xp=Y.position_mm, speed=Y.speed_mm_s;
        sensed=speed;
        assert(fabs(xp-(base+delta)*.001)<1e-7);
        if (fabs(xp)>=120) { trip=1; break; }
        const double phi=(t.initial+12*x)*deg;
        if (n<=42000) {
            int state=n<10000 ? 1 : n<40000 ? 2 : n<42000 ? 3 : 4;
            assert(out[4]==state && out[45]==(state!=4) && out[46] && out[48]);
            assert(out[42]==0 && out[3]==(state==4));
            stages |= 1<<state;
            if (n>t.pre-1000 && n<=t.pre) extend(&w1,xp);
            if (n>39000 && n<=40000) extend(&w2,xp);
            if (n==t.pre) pre=xp;
            if (n>=t.pre && n<=40000) extend(&second,xp);
            if (n==40000) {
                hold=out[8];
                bias=out[44];
                assert(hold==xp && fabs(remainder(bias+hold*12*deg,360*deg))<1e-8);
            }
            extend(&travel,xp);
            peak_span=span(travel);
            /* Illustrative coast to rest with constant friction alone, adverse load bound. */
            double opposing=kf*t.drag-fabs(t.load)-t.cog;
            if (opposing>0) brake=fmax(brake,fabs(x)+t.mass*v*v*.0005/opposing);
            else brake=-1;
            vmax=fmax(vmax,fabs(v));
            excursion=fmax(excursion,fabs(x));
            if (n==42000) {
                assert(stages==30 && !out[41] && !out[42]);
                start_x=x;
                tail=hypot(alpha,beta);
                exit_v=v;
                err=remainder((xp*12*deg+bias-phi)/deg,360);
                residual=remainder(hold-pre+t.angle/12,30);
                good=!t.jam && fabs(err)<=30 && fabs(v)<=1 && excursion<=25;
                reason="pass";
                if (t.angle) {
                    if (span(w1)>.020001 || span(w2)>.020001) reason="unstable";
                    else if (fabs(residual)>2.400001) reason="geometry";
                    else if (span(second)>=15 || span(travel)>25) reason="travel";
                    else if (fabs(speed)>1) reason="exit";
                }
                ok=reason[0]=='p';
                if (!ok || !t.target) break;
            }
        }
        if (n>=42000 && fabs(speed)>=100) { trip=14; break; }
        /* Apply the preceding sample's vector, not the just-computed request. */
        alpha+=(a-alpha)*(1-exp(-.5));
        beta+=(b-beta)*(1-exp(-.5));
        double ia=alpha, ib=(-alpha+sqrt(3)*beta)/2, ic=-ia-ib;
        if (t.fault==SWAP_BC) { double tmp=ib; ib=ic; ic=tmp; }
        double al=(2*ia-ib-ic)/3, be=(ib-ic)/sqrt(3);
        double true_q=be*cos(phi)-al*sin(phi);
        double force=kf*true_q;
        double theta=out[45] ? 0 : xp*12*deg+out[44];
        if (t.fault==BAD_ANGLE && !out[45]) theta+=180*deg;
        double d=out[41], q=out[42];
        if (n<42000) {
            const double rot=n<=t.pre ? 1 : n>=t.end ? 0 :
                .5+.5*cos(180*deg*(n-t.pre)/(t.end-t.pre));
            double mag=out[41]*t.amps/.5;
            d=mag*cos(t.angle*deg*rot);
            q=mag*sin(t.angle*deg*rot);
            imax=fmax(imax,hypot(alpha,beta));
            assert(fabs(hypot(q24(d),q24(q))-mag)<1e-7);
        } else {
            assert(!out[45] && out[46] && out[48] && !d);
            qmax=fmax(qmax,fabs(q));
            if (out[53]==0 && fabs(q)>=1.2) sat++;
            if (!thrust && (t.fault==CURRENT ? fabs(true_q)>.015 : fabs(q)>.02)) thrust=force;
            if (n==52999) { first_v=v; delivered=x-start_x; }
            if (n==57000) reverse_x=x;
            if (n==68999) { reverse_v=v; reverse_x=x-reverse_x; }
        }
        double next_a=q24(d)*cos(theta)-q24(q)*sin(theta);
        double next_b=q24(d)*sin(theta)+q24(q)*cos(theta);
        if (n<=42000) step=fmax(step,hypot(next_a-a,next_b-b)/dt);
        phase_peak=fmax(phase_peak,fmax(fabs(ia),fmax(fabs(ib),fabs(ic))));
        if (t.id && (n%100==0 || n==41999 || n==42001 || n==42002 || n==43001))
            fprintf(stderr,"%d,%d,%.0f,%u,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,"
                    "%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n",
                    t.id,n,out[4],raw,x,xp,v,speed,out[8],out[44]/deg,theta/deg,phi/deg,
                    a,b,ia,ib,ic,al*cos(phi)+be*sin(phi),true_q,force,cmd[1],out[60],out[63],out[64],out[42]);
        a=next_a; b=next_b;
        double load=t.load+t.cog*sin(x*2*180*deg/5);
        if (t.fault==EXTERNAL_FORCE && n>=43000) load-=30;
        if (t.fault==POSITION && n>=43000 && n<43200) load+=t.target*6;
        double free_v=v+(force+load-t.damping*v*.001)*dt*1000/t.mass;
        double vn=t.jam ? 0 : copysign(fmax(0,fabs(free_v)-kf*t.drag*dt*1000/t.mass),free_v);
        x+=.5*(vn+v)*dt;
        v=vn;
    }
    if (stages==30) assert(fabs(imax-t.amps)<1e-6 && step<=3.01);
    printf("%d,%d,%s,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,"
           "%.6f,%.6f,%.6f,%d,%d,%d,%d,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,%.6f,"
           "%.6f,%.6f,%.6f,%.6f,%.6f\n",
           ok,good,reason,err,cos(err*deg),pre,hold,residual,excursion,vmax,.5*t.mass*vmax*vmax*1e-6,
           imax,step,tail,exit_v,start_x,crossed,trip,n,sat,qmax,phase_peak,thrust,first_v,delivered,x,v,
           reverse_v,reverse_x,peak_span,brake,sensed);
}

int main(void)
{
    Test t;
    fprintf(stderr,"id,n,state,raw,x,x_qep,v,v5ms,latch,bias_deg,selected_deg,true_deg,"
                   "applied_alpha,applied_beta,ia,ib,ic,true_d,true_q,F_N,target,ref,P,I,q_cmd\n");
    while (scanf("%lf%lf%lf%lf%lf%lf%lf%lf%lf%lf%d%d%d%d%d%d",
                 &t.initial,&t.mass,&t.drag,&t.damping,&t.load,&t.cog,&t.v,&t.origin,
                 &t.amps,&t.angle,&t.pre,&t.end,&t.jam,&t.fault,&t.target,&t.id)==16) run(t);
    return 0;
}
