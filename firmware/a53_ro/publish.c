#include "link_ro.h"
#include "ax04b_bsp.h"
#include "ax04b_registers.h"

extern void mbdl4_disconnected(void);
extern uint32_t ro_irq_frame(void);

void ro_publish(void)
{
    Snapshot s = {
        .abi = RO_ABI, .boot = advance(BOX->snapshot.boot),
        .app = AX04B_APPLICATION_ID, .pl = AX04B_INTERFACE_ID,
        .profile = AX04B_BUILD_MODE, .hash = MC_PL_HASH, .params = MC_FINGERPRINT
    };
    put_snapshot(BOX, &s);
    uint32_t previous = 0;
    for (;;) {
        /* 1 kHz foreground publication. STOP still serviced if the IRQ stalls. */
        uint32_t frame = ro_irq_frame();
        bool urgent = false;
        Request r;
        if (get_request(BOX, &r) && r.peer == s.boot) {
            if (s.peer != r.boot) {
                mbdl4_disconnected();
                s.peer = r.boot;
                s.ack = 0;
            }
            if (r.stop && r.stop != s.ack) {
                mbdl4_disconnected();
                s.ack = r.stop;
                urgent = true;
            }
        }
        if (!urgent && frame - previous < 10U) continue;
        previous = frame;
        s.ready = ax05a_read_sample(&s.sample) && ax05a_read_diagnostics(&s.diag);
        s.status = ax05a_control_status();
        s.position = mbdl4_position_flags();
        s.drive = mbdl4_status();
        put_snapshot(BOX, &s);
    }
}
