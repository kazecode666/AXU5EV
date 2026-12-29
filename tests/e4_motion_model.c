/* Exercise the exported model at its public PL IRQ entry on a host. */
#include "AXU5EV_Motor_Control_System.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

#define U AXU5EV_Motor_Control_System_U
#define Y AXU5EV_Motor_Control_System_Y
#define VPOS AXU5EV_Motor_Control_System_DW.obs_v_ref_pos
#define R Y.runtime_frame
#define CMD U.CommandFrame
static int frame;
static double x;

static void irq(void)
{
    /* Ideal speed tracking for fixture feedback only, quantized to 1 um. */
    U.raw_count = (uint32_t)(int32_t)round(x * 1000);
    U.sample_id = frame * 500u;
    U.sample_tick = frame * 5000ull;
    PL_Frame_IRQ();
    x += R[2] * .0001;
    ++frame;
}

static void limits(double run, double pos, double v, double a, double j)
{
    U.motion_limits[0] = run;
    U.motion_limits[1] = pos;
    U.motion_limits[2] = v;
    U.motion_limits[3] = a;
    U.motion_limits[4] = j;
}

static void init(int position)
{
    AXU5EV_Motor_Control_System_initialize();
    U.encoder_ready = U.current_valid = U.ERRI_n = U.ERRU_n = true;
    U.request_relcon = U.request_encon = true;
    CMD[5] = position;
    CMD[6] = CMD[7] = 1;
    x = frame = 0;
    for (int i = 0; i < 1000; ++i) irq();
    assert(Y.speed_valid && R[12] == 0 && R[2] == 0);
}

static void speed(double sign)
{
    init(0);
    CMD[1] = sign * 30;
    for (int i = 0; i < 3000; ++i) irq();
    assert(R[2] == sign * 20); /* zero tuple is legacy 20 */
    limits(30, 30, 30, 200, 1000);
    for (int i = 0; i < 1010; ++i) irq();
    assert(R[2] == sign * 30);
    limits(10, 10, 10, 200, 1000);
    for (int i = 0; i < 2010; ++i) {
        double before = sign * R[2];
        irq();
        assert(fabs(sign * R[2] - fmax(10, before - .01)) < 1e-9);
    }
    assert(sign * R[2] == 10);

    /* Integrate only the exported speed reference, never infer brake performance. */
    limits(30, 30, 30, 200, 1000);
    for (int i = 0; i < 2010; ++i) irq();
    assert(R[2] == sign * 30);
    CMD[1] = 0;
    double start = x;
    int steps = 0;
    while (R[2] != 0 && steps < 3010) {
        irq();
        ++steps;
    }
    assert(R[2] == 0 && steps >= 3000 && steps <= 3001);
    assert(fabs(sign * (x - start) - 4.5) <= .003);
    fprintf(stderr, "%+.0f -> 0 reference: %d steps, integral %+.6f mm\n", sign * 30, steps, x - start);
}

static void blocked_axis(double sign)
{
    init(1);
    limits(30, 22.5, 21, 200, 1000);
    CMD[0] = sign * 40;
    CMD[10] = 1;
    for (int i = 0; i < 13000; ++i) {
        x = 0;
        irq();
        assert(fabs(VPOS) <= 22.5);
    }
    assert(Y.v_plan_mm_s == sign * 21 && VPOS == sign * 22.5 && R[2] == VPOS);
}

static void move(int index, double target, double pos, double v, double a, double j)
{
    assert(R[30] == 1);
    limits(30, pos, v, a, j);
    CMD[0] = target;
    CMD[10] = 1 - CMD[10];
    for (int i = 0; i < 75000; ++i) {
        if (i == 300) limits(30, pos, 1, 1, 1); /* next settings must not retime a move */
        irq();
        assert(R[23] == target && R[31] == index && R[32] == 0);
        assert(R[36] == v && R[37] == a && R[38] == j);
        assert(fabs(VPOS) <= pos && fabs(Y.v_plan_mm_s) <= v + 1e-9);
        printf("%d,%.4f,%.4f,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%d,%d\n",
               index, (frame - 1001)*.0001, i*.0001, R[12], R[2], Y.v_plan_mm_s,
               VPOS, Y.position_mm, Y.speed_mm_s, R[23], (int)R[29], (int)R[30]);
        if (R[30]) {
            assert(R[29] && R[12] == target && Y.v_plan_mm_s == 0);
            limits(1, 1, 1, 1, 1);
            for (int k = 0; k < 100; ++k) {
                irq();
                assert(R[30] && R[12] == target && Y.v_plan_mm_s == 0);
            }
            return;
        }
    }
    assert(0 && "Host never reached in-position");
}

int main(void)
{
    speed(1);
    speed(-1);
    blocked_axis(1);
    blocked_axis(-1);
    init(1);
    puts("segment,time_s,elapsed_s,position_ref_mm,speed_ref_mm_s,v_plan_mm_s,"
         "position_loop_speed_ref_mm_s,position_mm,speed_mm_s,adopted_position_mm,done,ready");
    move(1, 40, 28, 26, 200, 1000);
    move(2, -10, 25, 25, 125, 800);
    move(3, -9.6, 10, 9, 20, 200);
    return 0;
}
