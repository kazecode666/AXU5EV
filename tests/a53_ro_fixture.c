/* Host-only producer and clock. Exercise the target read/ack path and JSON. */
#include "link_ro.h"
#include "motor_control_ethernet.h"
#include "motor_params.h"
#include <assert.h>
#include <stdio.h>
#include <setjmp.h>

static Mailbox box;
#undef BOX
#define BOX (&box)
static uint32_t now;
static uint32_t sys_now(void);
#include "reader.inc"

/* Run the production R5 foreground on the same host thread as A53.
 * Yield at the next IRQ-frame read, after publication. No target hooks. */
#define mbdl4_disconnected r5_disarm
#define mbdl4_position_flags r5_flags
#define mbdl4_status r5_status
uint32_t r5_flags(void);
uint32_t r5_status(void);
#include "publish.c"
#undef mbdl4_position_flags
#undef mbdl4_status
#undef mbdl4_disconnected

static jmp_buf resume_a53;
static unsigned turns, disarms;
static bool armed;
static uint32_t drive;

void r5_disarm(void) { ++disarms; }
uint32_t ro_irq_frame(void)
{
    if (turns++) longjmp(resume_a53, 1);
    return 10;
}
bool ax05a_read_sample(Ax05aSample *sample) { return true; }
bool ax05a_read_diagnostics(Ax05aDiagnostics *diag)
{
    diag->rt_tick = 123456;
    return true;
}
Ax05aControlStatus ax05a_control_status(void)
{
    return (Ax05aControlStatus){.armed = armed};
}
uint32_t r5_flags(void) { return 0; }
uint32_t r5_status(void) { return drive; }

enum Scenario { SILENT, MATCH, OLD_NUMBER, OLD_A53, OLD_R5, ARMED, DRIVING };
static enum Scenario scenario;

static uint32_t sys_now(void)
{
    /* ro_stop reads the clock first, then publishes request 42. */
    if (scenario != SILENT && !turns && box.request.stop == 42) {
        Request sent;
        assert(get_request(BOX, &sent));
        assert(sent.boot == 31 && sent.peer == 12 && sent.stop == request.stop);
        if (scenario == OLD_NUMBER) --sent.stop;
        if (scenario == OLD_A53) --sent.boot;
        if (scenario == OLD_R5) {
            --box.snapshot.boot;
            --sent.peer;
            put_request(BOX, &sent);
        }
        if (scenario == OLD_NUMBER || scenario == OLD_A53) put_request(BOX, &sent);
        if (!setjmp(resume_a53)) ro_publish();
        Snapshot reply;
        assert(get_snapshot(BOX, &reply));
        /* Peer handshake and the STOP each call R5 disarm. */
        assert(disarms == 2 && reply.ack == sent.stop && reply.peer == sent.boot);
        assert(reply.boot == sent.peer && reply.status.armed == armed && reply.drive == drive);
    }
    return now++;
}

static void check(const char *line, const char *value)
{
    char out[4129];
    size_t n = motor_control_reply(out, sizeof out, (const uint8_t *)line, strlen(line));
    assert(n && strstr(out, value));
    puts(out);
}

int main(void)
{
    request = (Request){RO_ABI, 11, 0, 0};
    put_request(BOX, &request);
    check("1 version", "\"data_valid\":false");
    Snapshot s = {.abi=RO_ABI, .boot=12, .ready=1, .app=0x4158520d, .pl=0x41584205,
                  .profile=3, .params=MC_FINGERPRINT, .hash=MC_PL_HASH};
    s.sample.schema = 1;
    s.sample.dq_extension_id = AX05A_DQ_IDENT;
    s.diag.diagnostic_schema = 2;
    put_snapshot(BOX, &s);
    check("2 version", "\"data_valid\":false");
    assert(box.request.peer == 12);
    s.peer = 11;
    put_snapshot(BOX, &s);
    check("3 version", "\"data_valid\":false");
    s.sample.sample_id = 99;
    s.diag.irq_frames = 101;
    put_snapshot(BOX, &s);
    check("4 version", "\"data_valid\":true");
    check("5 sample", "\"sample_id\":99");
    check("6 diagnostics", "\"irq_frames\":101");
    check("7 command 15 0 0 0 0 0 0 0", "READ_ONLY");
    check("8 drive-heartbeat", "READ_ONLY");
    check("9 an706-config 1", "READ_ONLY");
    check("10 command 4 0 0 0 0 0 0 0", "STOP_UNCONFIRMED");
    assert(box.request.stop == 1);

    now += 351;
    check("11 status", "R5_INVALID");
    ++box.rx;
    check("12 version", "\"data_valid\":false");
    assert(!negotiated);
    ++s.boot;
    put_snapshot(BOX, &s);
    check("13 version", "\"data_valid\":false");
    assert(!request.stop && !confirmed(&request, &s));
    ++request.boot;
    check("14 version", "\"data_valid\":false");
    ++s.abi;
    put_snapshot(BOX, &s);
    Snapshot view_copy;
    assert(!get_snapshot(BOX, &view_copy));
    /* R5 first, then new A53. A matching reply still needs two advancing frames. */
    s.abi = RO_ABI;
    s.peer = 0;
    put_snapshot(BOX, &s);
    request = (Request){RO_ABI, 31, 0, 0};
    check("15 version", "\"data_valid\":false");
    s.peer = 31;
    put_snapshot(BOX, &s);
    check("16 version", "\"data_valid\":false");
    ++s.diag.irq_frames;
    ++s.sample.sample_id;
    put_snapshot(BOX, &s);
    check("17 version", "\"data_valid\":true");
    mbdl4_disconnected();
    check("18 status", "R5_INVALID");
    for (scenario = MATCH; scenario <= DRIVING; ++scenario) {
        box = (Mailbox){0};
        box.snapshot.boot = 11; /* ro_publish advances retained boot to 12 */
        request = (Request){RO_ABI, 31, 12, 41};
        put_request(BOX, &request);
        turns = disarms = 0;
        armed = scenario == ARMED;
        drive = scenario == DRIVING ? 8 : 0;
        char line[64];
        snprintf(line, sizeof line, "%d command 4 0 0 0 0 0 0 0", 18 + scenario);
        uint32_t start = now;
        check(line, scenario == MATCH ? "\"decision\":0" : "STOP_UNCONFIRMED");
        assert(turns == 2 && (scenario == MATCH ? now - start < 50 : now - start >= 50));
        if (scenario == MATCH) {
            /* Leave the real receipt in place while the next request goes unanswered. */
            check("25 command 4 0 0 0 0 0 0 0", "STOP_UNCONFIRMED");
            assert(box.request.stop == 43 && box.snapshot.ack == 42);
        }
    }
    return 0;
}
