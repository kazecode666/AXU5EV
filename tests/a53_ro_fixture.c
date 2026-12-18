/* Host-only producer and clock. Exercise the target read/ack path and JSON. */
#include "link_ro.h"
#include "motor_control_ethernet.h"
#include "motor_params.h"
#include <assert.h>
#include <stdio.h>

static Mailbox box;
#undef BOX
#define BOX (&box)
static uint32_t now;
static uint32_t sys_now(void) { return now++; }
#include "reader.inc"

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
    s.ack = 1;
    assert(confirmed(&request, &s));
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
    return 0;
}
