#include "ax04b_bsp.h"
#include "link_ro.h"
#include "ax04b_registers.h"

extern void mbdl4_disconnected(void);
extern uint32_t ro_irq_frame(void);

#ifdef E2_DUAL
#include "e2_service.inc"
#endif

typedef struct {
    Snapshot snapshot;
    uint32_t previous, trace_frame;
} Publisher;

static void initialize(Publisher *p)
{
    *p = (Publisher){0};
    p->snapshot = (Snapshot){
        .abi = RO_ABI, .boot = advance(BOX->snapshot.boot),
#ifdef E4_CONTROL
        .r5_commit = E4_COMMIT,
#endif
        .app = AX04B_APPLICATION_ID, .pl = AX04B_INTERFACE_ID,
        .profile = AX04B_BUILD_MODE, .hash = MC_PL_HASH, .params = MC_FINGERPRINT
    };
    put_snapshot(BOX, &p->snapshot);
}

static void publish_step(Publisher *p, uint32_t frame)
{
    Snapshot *s = &p->snapshot;
    bool urgent = false;
    Request r;
#ifdef E2_DUAL
    if (get_request(BOX, &r)) {
        if (r.boot != s->peer && s->peer && r.peer != s->boot) {
            /* A53 may spend seconds negotiating PHY before seeing R5. */
            mbdl4_disconnected();
            s->peer = 0;
            urgent = true;
        } else {
            urgent = service_request(s, &r, frame);
        }
    }
#ifdef E4_CONTROL
    if (!urgent) e4_fault_poll();
    if (e4_trace_active()) {
        if (!urgent) (void)ax05a_trace_poll();
    } else
#endif
    if (!urgent && frame - p->trace_frame >= 20U) {
        p->trace_frame = frame;
        (void)ax05a_trace_poll();
    }
#else
    if (get_request(BOX, &r) && r.peer == s->boot) {
        if (s->peer != r.boot) {
            mbdl4_disconnected();
            s->peer = r.boot;
            s->ack = 0;
        }
        if (r.stop && r.stop != s->ack) {
            mbdl4_disconnected();
            s->ack = r.stop;
            urgent = true;
        }
    }
#endif
    if (!urgent && frame - p->previous < 10U) return;
    p->previous = frame;
    s->ready = ax05a_read_sample(&s->sample) && ax05a_read_diagnostics(&s->diag);
    s->status = ax05a_control_status();
    s->position = mbdl4_position_flags();
    s->drive = mbdl4_status();
#ifdef E4_CONTROL
    e4_status(&s->e4);
    e4_loops(&s->loops);
#endif
#ifdef E2_DUAL
    s->result.capture = ax05a_trace_info();
#endif
    put_snapshot(BOX, s);
}

void ro_publish(void)
{
    Publisher publisher;
    initialize(&publisher);
    for (;;) publish_step(&publisher, ro_irq_frame());
}
