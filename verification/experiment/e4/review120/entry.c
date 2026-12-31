/* Host test adapter only. Both versions run their own unmodified PL IRQ. */
#include "AXU5EV_Motor_Control_System.h"
#include <string.h>
#define U AXU5EV_Motor_Control_System_U
#define Y AXU5EV_Motor_Control_System_Y
#define D AXU5EV_Motor_Control_System_DW

void begin(void)
{
    AXU5EV_Motor_Control_System_initialize();
    U.encoder_ready = U.current_valid = U.ERRI_n = U.ERRU_n = true;
    U.request_relcon = U.request_encon = true;
}

void invalid(unsigned mask)
{
    U.encoder_ready = !(mask & 1);
    U.ERRI_n = !(mask & 2);
}

void frame(unsigned k, unsigned raw, double *cmd, double *cfg, double *out)
{
    memcpy(U.CommandFrame, cmd, sizeof(U.CommandFrame));
#ifdef ONLINE
    memcpy(U.loop_tuning, cfg, sizeof(U.loop_tuning));
#else
    (void)cfg;
#endif
    U.raw_count = raw;
    U.sample_id = k * 500u;
    U.sample_tick = k * 5000ull;
    PL_Frame_IRQ();
    memcpy(out, Y.runtime_frame, sizeof(Y.runtime_frame));
    memcpy(out+41, Y.reference_commit, sizeof(Y.reference_commit));
    out[49] = D.x_s_z_DSTATE;
    out[50] = D.UnitDelay_DSTATE;
    out[51] = D.PI_Reset_Output;
    out[52] = D.obs_v_ref_pos;
    out[53] = D.spd_cnt_z_DSTATE;
    out[54] = D.pos_cnt_z_DSTATE;
#ifdef ONLINE
    memcpy(out+55, Y.loop_observation, sizeof(Y.loop_observation));
#endif
}

#ifdef ONLINE
#include <math.h>
/* Same simple object as study.py, controller replaced by the actual generated C. */
void simulate(double g, double drag, double speed, double *cfg, double *log)
{
    double v=0, iq=0, x=0, q=0, cmd[20]={0}, out[69]={0};
    cmd[6]=cmd[7]=1;
    begin();
    for (unsigned k=0; k<1000; ++k) frame(k, 10000, cmd, cfg, out);
    for (unsigned n=0; n<60000; ++n) {
        cmd[1]=n<30000 ? speed : n<40000 ? 0 : -speed;
        const double old=q;
        frame(n+1000, (unsigned)(int)(10000+round(x*1000)), cmd, cfg, out);
        q=out[51];
        if (out[53]==0) {
            const double row[]={n*.0001,cmd[1],out[60],out[61],out[63],out[64],out[65],
                                out[63]+out[64]+out[65],q,iq,x,v};
            memcpy(log,row,sizeof(row));
            log+=12;
        }
        const double next=old+(iq-old)*exp(-.5);
        const double free_v=v+g*.0001*(old+2*(iq-next));
        const double new_v=copysign(fmax(0,fabs(free_v)-drag*g*.0001),free_v);
        x+=.00005*(new_v+v);
        v=new_v;
        iq=next;
    }
}
#endif
