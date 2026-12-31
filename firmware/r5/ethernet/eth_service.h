#ifndef ETH_SERVICE_H
#define ETH_SERVICE_H
#include "eth_protocol.h"
#if defined(RO_NETWORK) && defined(E4_CONTROL)
/* Per TCP session. A completed reply is assembled, not necessarily delivered. */
typedef struct {
    uint32_t received_id, completed_id, ipc_error_id, tx_id;
    uint32_t session, mss, tx_bytes, tx_written, tx_acked, sndbuf_zero, stack_unsent;
    uint32_t write_blocked_id, output_error_id, tx_output_mem_errors, tx_output_retries;
    int output_error, retry_output;
} EthLink;
extern volatile EthLink eth_link, eth_previous;
#endif
void EthSessionInit(uint8_t *bulk,uint32_t build,uint32_t speed);
void EthSessionReset(void);
int EthRxTryPush(const uint8_t *bytes,size_t len);
int EthNetService(void);
size_t EthRxTakeCredit(void);
size_t EthRxBuffered(void);
const uint8_t *EthTxPeek(size_t *len);
void EthTxConsume(size_t len);
#endif
