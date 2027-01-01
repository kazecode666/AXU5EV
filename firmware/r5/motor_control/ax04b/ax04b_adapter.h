#ifndef AX04B_ADAPTER_H
#define AX04B_ADAPTER_H

#include <stdbool.h>
#include <stdint.h>

enum {
    AX04B_CMD_WORDS = 20,
    AX04B_MODEL_REF_WORDS = 8,
    AX04B_REF_WORDS = 8,
    AX04B_TELEMETRY_WORDS = 12,
    AX04B_CMD_POSITION = 0,
    AX04B_CMD_SPEED = 1,
    AX04B_CMD_ID_REF = 2,
    AX04B_CMD_IQ_TEST = 3,
    AX04B_CMD_IQ_TEST_REF = 4,
    AX04B_CMD_POSITION_LOOP = 5,
    AX04B_CMD_SPEED_LOOP = 6,
    AX04B_CMD_PWM = 7,
    AX04B_CMD_PI_RESET = 8,
    AX04B_CMD_MOVE = 10,
    AX04B_CMD_ALIGN_ENABLE = 15,
    AX04B_CMD_ALIGN_START = 16,
    AX04B_CMD_ALIGN_RESET = 17
};

typedef struct {
    uint32_t sequence;
    uint32_t id;
    uint64_t tick;
    uint32_t raw_count;
    uint32_t illegal_count;
    uint32_t quality;
    uint32_t calibration_version;
    uint32_t config_version;
    uint32_t fault;
    bool an706;
    bool qep_feedback_qualified;
} Ax04bFeedback;

typedef struct {
    double frame[AX04B_CMD_WORDS];
    uint32_t clear_ticket;
    uint32_t start_ticket;
    uint32_t init_reset_ticket;
    uint32_t freset_ticket;
    bool relcon;
    bool encon;
    bool oe_disable;
#ifdef AX05A_ONLINE
    uint32_t online_revision, online_mode, pi_reset_ticket;
    double fine_phase_rad;
#ifdef E4_CONTROL
    /* Voltage never enters the ERT current reference ports. */
    double ud_v, uq_v;
    double loop_tuning[6];
    double motion_limits[5];  /* V_lim, V_pos, V_traj, A_traj, J_traj */
    bool fixed_test_angle;
#endif
#endif
} Ax04bCommand;

typedef struct {
    double value[AX04B_MODEL_REF_WORDS];
    uint32_t model_version;
    uint32_t model_sample;
    uint32_t feedback_status;
    uint32_t alignment_state;
    double alignment_id;
    bool alignment_done;
    bool position_valid;
    bool speed_valid;
    bool drives[5];
#ifdef AX04B_TIMING
    bool timing_advanced;
    unsigned timing_rate;
#endif
#ifdef AX05A_ONLINE
    double position_mm, speed_mm_s, position_ref_mm, speed_ref_mm_s, position_loop_speed_ref_mm_s;
    uint32_t host_status, host_accept_count, host_reject_count;
    bool host_ready;
#ifdef E4_CONTROL
    bool speed_pi_reset, speed_ran, position_ran, position_enabled;
    const double *probe; /* generated chart, borrowed for this IRQ */
    uint32_t probe_frame;
    const double *loop_observation; /* borrowed until the next IRQ */
    double loop_q, loop_delta;
    double target_accepted_mm, v_plan_mm_s, v_pos_mm_s;
#endif
#endif
} Ax04bModelResult;

typedef struct {
    uint32_t word[AX04B_REF_WORDS];
    uint32_t target;
} Ax04bReference;

typedef enum {
    AX04B_NEW_FRAME,
    AX04B_DUPLICATE,
    AX04B_SAFETY_DUPLICATE
} Ax04bDispatch;

uint64_t ax04b_join_words(uint32_t low, uint32_t high);
bool ax04b_feedback_contract(const Ax04bFeedback *feedback, unsigned mode);
bool ax04b_current_qualified(const Ax04bFeedback *feedback);
Ax04bDispatch ax04b_dispatch(const Ax04bFeedback *previous,
    const Ax04bFeedback *feedback, bool safety_request);
void ax04b_safe_reference(uint32_t feedback_id, uint32_t version,
    Ax04bReference *reference);
bool ax04b_encode_reference(const Ax04bModelResult *model, uint32_t feedback_id,
    uint32_t version, bool allow_drive, Ax04bReference *reference);
#ifdef E4_CONTROL
enum { E4_OPEN_VOLTAGE = 1u << 9, E4_TEST_ANGLE = 1u << 10 };
bool ax04b_bind_test_reference(const Ax04bCommand *command, Ax04bReference *reference);
#endif

void ax04b_model_initialize(void);
void ax04b_model_run(const Ax04bFeedback *feedback, const Ax04bCommand *command,
    bool transport_invalid, bool clear, bool start, bool init_reset, bool driver_reset,
    Ax04bModelResult *result);
uint32_t ax04b_model_service(double telemetry[AX04B_TELEMETRY_WORDS]);

#endif
