/* Cooperative scheduling only. Use the actual IRQ, generated model, mailbox,
 * TCP dispatcher and PL fixture, without any board or network drivers. */
#ifdef E3_PROFILE
#include "link_ro.h"
#endif
#undef E2_DUAL
#define request host_request
#define mbdl4_disconnected r5_disconnect
#include "motor_control_ethernet_fixture.c"
#undef request
#define E2_DUAL 1
#include "link_ro.h"
static Mailbox shared;
#undef BOX
#define BOX (&shared)
uint32_t ro_irq_frame(void) { return counters.frames; }
#include "publish.c"
#undef mbdl4_disconnected

static Publisher publisher;
static bool paused, streaming;
static uint32_t clock_ms;
static uint32_t sys_now(void)
{
    if (!paused) publish_step(&publisher, ro_irq_frame());
    return clock_ms++;
}
#include "reader.inc"

EXPORT void fixture_e2_network(void)
{
    request = (Request){.abi = RO_ABI, .boot = advance(shared.request.boot)};
    progress = (Progress){0};
    negotiated = false;
    last_pc = 0;
    put_request(BOX, &request);
    publish_step(&publisher, ro_irq_frame());
}

EXPORT void fixture_e2_boot(void)
{
    initialize(&publisher);
    fixture_e2_network();
}

EXPORT void fixture_e2_restart(void)
{
    r5_disconnect();
    initialize(&publisher);
}

#if defined(E3_PROFILE) || defined(E4_CONTROL)
#ifdef E4_CONTROL
/* Publish only the common header of an older snapshot. A mismatched
 * request ABI is never consumed by the old R5F. */
static void fixture_prior_header(uint32_t abi, uint32_t app)
{
    uint32_t seq = shared.rx | 1u;
    shared.rx = seq;
    shared.snapshot.abi = abi;
    shared.snapshot.boot = 21;
    shared.snapshot.app = app;
    shared.rx = seq + 1u;
}

EXPORT void fixture_app4_header(void) { fixture_prior_header(0x45340003u, 0x45344104u); }
EXPORT void fixture_app7_header(void) { fixture_prior_header(0x45340004u, 0x45344105u); }
EXPORT void fixture_app16_header(void) { fixture_prior_header(0x45340007u, 0x45344107u); }
EXPORT void fixture_app15_header(void) { fixture_prior_header(0x45340006u, 0x45344106u); }
EXPORT void fixture_app9_header(void) { fixture_prior_header(0x45340005u, 0x45344105u); }

EXPORT void fixture_r5_commit(int missing)
{
    memset(publisher.snapshot.r5_commit, missing ? 0 : 'b', 40);
    put_snapshot(BOX, &publisher.snapshot);
}
#endif
EXPORT void fixture_bad_pair(void) {
#ifdef E4_CONTROL
    publisher.snapshot.app = 0x45344102u;  /* app2 */
#else
    publisher.snapshot.app = 0x4158520du;
#endif
}
#endif

EXPORT void fixture_e2_pause(int value) { paused = value != 0; }
EXPORT void fixture_e2_stream(int value) { streaming = value != 0; }
EXPORT uint32_t fixture_host_frames(void) { return host_frames; }

EXPORT void fixture_e2_poll(void)
{
    if (paused) return;
    if (streaming || !negotiated) fixture_advance(10, 0);
    /* Explicit scheduling boundary even for tests stepping a single IRQ. */
    publisher.previous = ro_irq_frame() - 10;
    publish_step(&publisher, ro_irq_frame());
}

EXPORT void fixture_e2_disconnect(void)
{
    mbdl4_disconnected();
    publish_step(&publisher, ro_irq_frame());
}

EXPORT uint32_t fixture_e2_last_pc(void) { return publisher.snapshot.result.pc; }
