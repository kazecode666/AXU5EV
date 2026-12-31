#include "eth_service.h"
#include "eth_model_if.h"
#ifdef MOTOR_CONTROL_ETHERNET
#include "motor_control_ethernet.h"
#endif
#include "lwip/init.h"
#include "lwip/tcp.h"
#include "lwip/timeouts.h"
#include "netif/xadapter.h"
#include "xil_cache.h"
#include "xil_exception.h"
#include "xil_printf.h"
#include "xiltimer.h"
#include "xparameters.h"
#include <string.h>
#include <stdbool.h>
#if defined(ETH02_RUNTIME) || defined(MOTOR_CONTROL_ETHERNET)
#include "lwip/priv/tcp_priv.h"
#endif
#ifdef ETH02_RUNTIME
#include "eth02_runtime.h"
#include "netif/xemacpsif.h"
#include "xinterrupt_wrap.h"
#ifdef AX02C2_RUNTIME
#include "replay.h"
extern const volatile uint32_t ax02c2_application_id,ax02c2_mmio_base;
#define ETH_LABEL "AX02C2"
#else
#define ETH_LABEL "ETH02"
#endif
#else
#define ETH_LABEL "ETH01"
#endif
#ifndef ETH_BUILD_ID
#define ETH_BUILD_ID 0x45303101U
#endif
#ifndef ETH_IP_LAST
#define ETH_IP_LAST 10
#endif
#ifndef ETH_TCP_PORT
#ifdef MOTOR_CONTROL_ETHERNET
#define ETH_TCP_PORT 5002
#else
#define ETH_TCP_PORT 5001
#endif
#endif
extern volatile unsigned eth_phy_error,eth_phy_speed,eth_phy_id;
static struct netif net;
static struct tcp_pcb *peer;
static int read_closed;
#ifdef ETH02_RUNTIME
static int start_connection_closed;
#endif
#if !defined(ETH02_RUNTIME) && !defined(MOTOR_CONTROL_ETHERNET)
static uint8_t test_ddr[ETH_BULK] __attribute__((section(".eth_bulk"),aligned(64)));
#endif
static uint8_t packet[8192];
/* PMU free-running counter, no IRQ, no TTC ownership. Extend wrap in frequent
 * foreground calls; CP15 PMCR.D is set by BSP startup (CPU/64).
 */
u32_t sys_now(void){
#ifdef RO_NETWORK
 uint64_t ticks, hz;
 __asm__ volatile("mrs %0, cntpct_el0" : "=r"(ticks));
 __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(hz));
 return (u32_t)((ticks / hz)*1000 + ticks % hz * 1000 / hz);
#else
 static XTime previous;static uint64_t ticks;XTime now;
 XTime_GetTime(&now);ticks+=(uint32_t)(now-previous);previous=now;
 return (u32_t)(ticks*1000U/(COUNTS_PER_SECOND));
#endif
}
void eth01_fail_stop(void){for(;;){__asm__ volatile("wfi");}}
#ifdef MBDL4_CONTROL
extern void mbdl4_disconnected(void);
#endif
static void disconnected(void *arg,err_t error){(void)arg;(void)error;peer=0;read_closed=0;
#ifdef MBDL4_CONTROL
 mbdl4_disconnected();
#endif
#ifdef ETH02_RUNTIME
 start_connection_closed=0;
#endif
 EthSessionReset();}
static err_t received(void *arg,struct tcp_pcb *pcb,struct pbuf *p,err_t error){
 (void)arg;(void)error;
#ifdef MBDL4_CONTROL
 // Discard queued commands on FIN. Never hand a running drive to a new socket.
 if(!p){tcp_abort(pcb);return ERR_ABRT;}
#endif
 if(!p){read_closed=1;return ERR_OK;} /* FIN is a half-close; drain accepted replies. */
 /* Atomic pbuf-chain copy. On ERR_MEM lwIP retains the complete pbuf for retry;
  * no parser/model side effects have happened. rx window is configured <=8192.
  */
 if(p->tot_len>sizeof(packet)){tcp_abort(pcb);peer=0;EthSessionReset();pbuf_free(p);return ERR_ABRT;}
 pbuf_copy_partial(p,packet,p->tot_len,0);
 if(EthRxTryPush(packet,p->tot_len)!=ETH_OK)return ERR_MEM;
 pbuf_free(p);return ERR_OK;
}
#if defined(RO_NETWORK) && defined(E4_CONTROL)
static u32_t connection, outstanding;

static err_t acknowledged(void *arg,struct tcp_pcb *pcb,u16_t bytes)
{
 (void)arg;(void)pcb;
 /* Cumulative ACKs retire the oldest bytes first. The current reply is
  * the last tx_written bytes of the stream, even across a queued STOP. */
 outstanding-=bytes;
 eth_link.tx_acked=eth_link.tx_written>outstanding ? eth_link.tx_written-outstanding : 0;
 return ERR_OK;
}
#endif
static err_t accepted(void *arg,struct tcp_pcb *pcb,err_t error){
 (void)arg;(void)error;
#ifdef MOTOR_CONTROL_ETHERNET
 /* A new client can recover from a dead, half-open socket. Only the TCP
  * session is replaced. Commands and captures stay owned by the application. */
 if(peer)tcp_abort(peer);
#else
 if(peer
#ifdef ETH02_RUNTIME
    || Eth02Pending()
#endif
 ){tcp_abort(pcb);return ERR_ABRT;}
#endif
 EthSessionReset();peer=pcb;read_closed=0;
#if defined(RO_NETWORK) && defined(E4_CONTROL)
 outstanding=0;
 eth_link.session=++connection;
 eth_link.mss=tcp_mss(pcb);
 tcp_sent(pcb,acknowledged);
#endif
#ifdef ETH02_RUNTIME
 start_connection_closed=0;
#endif
 tcp_recv(pcb,received);tcp_err(pcb,disconnected);tcp_nagle_disable(pcb);return ERR_OK;
}
#if defined(RO_NETWORK) && defined(E4_CONTROL)
static u32_t output_ms;

static void push_output(void)
{
 err_t error=tcp_output(peer);
 eth_link.retry_output=error==ERR_MEM;
 if(error!=ERR_OK){
  eth_link.output_error_id=eth_link.tx_id;
  eth_link.output_error=error;
  if(error==ERR_MEM){
   ++eth_link.tx_output_mem_errors;
   output_ms=sys_now();
  }
 }
}
#endif
static void NetService(void){
 xemacif_input(&net);sys_check_timeouts();
 if(!peer)return;
 int progress=EthNetService();
 if(progress<0){struct tcp_pcb *p=peer;peer=0;tcp_abort(p);EthSessionReset();return;}
 /* Advertise credit only after parser consumption. The outstanding TCP window
  * then cannot exceed FIFO capacity, even for reassembled out-of-order chains.
  */
 size_t credit=EthRxTakeCredit();if(credit)tcp_recved(peer,(u16_t)credit);
 size_t length;const uint8_t *p=EthTxPeek(&length);
 if(length){
  u16_t n=tcp_sndbuf(peer);
#if defined(RO_NETWORK) && defined(E4_CONTROL)
  /* One COPY per poll. Let lwIP segment the available stream credit. */
  if(!n)eth_link.sndbuf_zero=1;
#else
  if(n>1460)n=1460;
#endif
  if(n>length)n=(u16_t)length;
  if(n){err_t e=tcp_write(peer,p,n,TCP_WRITE_FLAG_COPY);
#if defined(RO_NETWORK) && defined(E4_CONTROL)
   if(e==ERR_OK){
    EthTxConsume(n);
    eth_link.tx_written+=n;
    outstanding+=n;
    push_output();
   }
   else if(e==ERR_MEM)eth_link.write_blocked_id=eth_link.tx_id;
#else
   if(e==ERR_OK){EthTxConsume(n);tcp_output(peer);}
#endif
   else if(e!=ERR_MEM){struct tcp_pcb *q=peer;peer=0;tcp_abort(q);EthSessionReset();}
  }
 }
#if defined(RO_NETWORK) && defined(E4_CONTROL)
 /* COPY already transferred ownership to lwIP, even for the final segment.
  * ACKs or timers may drain it before the next foreground millisecond. */
 /* ACK processing can call tcp_output without going through push_output.
  * The flag requests another attempt, but does not identify the error. */
 if(peer && !eth_link.retry_output && peer->unsent && (peer->flags & TF_NAGLEMEMERR)){
  output_ms=sys_now();
  eth_link.retry_output=1;
 }
 if(peer && eth_link.retry_output){
  if(!peer->unsent)eth_link.retry_output=0;
  else if(sys_now()!=output_ms){
   ++eth_link.tx_output_retries;
   push_output();
  }
 }
 if(peer)eth_link.stack_unsent=peer->unsent!=0;
#endif
 if(peer && read_closed){
  (void)EthTxPeek(&length);
  if(!length && !progress
#if defined(ETH02_RUNTIME) || defined(MOTOR_CONTROL_ETHERNET)
     && !peer->unsent && !peer->unacked
#endif
  ){
   if(EthRxBuffered()){struct tcp_pcb *p=peer;peer=0;tcp_abort(p);EthSessionReset();return;}
   tcp_err(peer,0);
   if(tcp_close(peer)==ERR_OK){
#ifdef ETH02_RUNTIME
    if(Eth02Pending())start_connection_closed=1;
#endif
    peer=0;EthSessionReset();}
   else tcp_err(peer,disconnected);
  }
 }
}
#ifdef ETH02_RUNTIME
/* All TCP data and the passive FIN handshake have completed before this call.
 * AMD's multicast-update path uses the same Stop -> reset_dma -> Start flow.
 * Only the GEM interrupt is masked; TTC uses the same BSP GIC wrapper instance.
 */
static void RunExperiment(void){
 struct xemac_s *adapter=(struct xemac_s *)net.state;
 xemacpsif_s *mac=(xemacpsif_s *)adapter->state;
 if(!start_connection_closed || peer || tcp_active_pcbs || XEmacPs_GetTxRing(&mac->emacps).HwCnt)return;
 XDisableIntrId(mac->emacps.Config.IntrId,mac->emacps.Config.IntrParent);
 XEmacPs_Stop(&mac->emacps);
 __asm__ volatile("dsb sy" ::: "memory");
 Eth02NetworkStopped(XEmacPs_ReadReg(mac->emacps.Config.BaseAddress,XEMACPS_NWCTRL_OFFSET),
                     XEmacPs_ReadReg(mac->emacps.Config.BaseAddress,XEMACPS_IMR_OFFSET));
 Eth02Execute();
 reset_dma(adapter);
 XEmacPs_Start(&mac->emacps);
 XEnableIntrId(mac->emacps.Config.IntrId,mac->emacps.Config.IntrParent);
 /* Resume the foreground time service after the deliberate measurement gap,
  * without replaying a burst of expired lwIP maintenance callbacks. */
 sys_restart_timeouts();
 Eth02ResultReady();
}
#endif
static bool NetInterfaceStart(void)
{
 ip_addr_t ip,mask,gw;
 unsigned char mac[]={0x02,0x45,0x30,0x31,0x00,0x10};
 lwip_init();IP4_ADDR(&ip,192,168,50,ETH_IP_LAST);IP4_ADDR(&mask,255,255,255,0);IP4_ADDR(&gw,0,0,0,0);
 if(!xemac_add(&net,&ip,&mask,&gw,mac,0xff0e0000U) || eth_phy_error || !eth_phy_speed){
  xil_printf("GEM3 INIT_FAIL phy=%u id=%08x\r\n",eth_phy_error,eth_phy_id);
  return false;
 }
 netif_set_default(&net);netif_set_up(&net);netif_set_link_up(&net);
 return true;
}

static bool NetListen(void)
{
 struct tcp_pcb *listener=tcp_new_ip_type(IPADDR_TYPE_V4);
 if(!listener)return false;
 if(tcp_bind(listener,IP_ADDR_ANY,ETH_TCP_PORT)!=ERR_OK){tcp_close(listener);return false;}
 struct tcp_pcb *listening=tcp_listen(listener);
 if(!listening){tcp_close(listener);return false;}
 tcp_accept(listening,accepted);
 return true;
}

#ifdef MOTOR_CONTROL_ETHERNET
#ifndef RO_NETWORK
extern volatile const uint32_t ax04b_application_id, ax04b_build_mode;
#endif
static bool listening;

bool motor_control_net_start(void)
{
 listening = NetInterfaceStart() && NetListen();
 if (listening) {
#ifdef RO_NETWORK
  motor_control_net_identity(0, 0, eth_phy_speed);
#else
  motor_control_net_identity(ax04b_application_id, ax04b_build_mode, eth_phy_speed);
#endif
  xil_printf("GEM3 TCP_READY 192.168.50.%u:%u\r\n", ETH_IP_LAST, ETH_TCP_PORT);
 }
 return listening;
}

void motor_control_net_poll(void)
{
 if (listening) {
  motor_control_gem_poll();
  NetService();
 }
 motor_control_record_poll(sys_now());
}
#else
int main(void){
 Xil_DCacheDisable();Xil_ICacheEnable();
 xil_printf(ETH_LABEL " R5_0 standalone build=%08x I-cache=ON D-cache=OFF GEM3=ff0e0000 PMU/64"
#if defined(AX02C2_RUNTIME)
            " Runtime=PL_polling base=%08lx\r\n",
#elif defined(ETH02_RUNTIME)
            " Runtime=TTC0\r\n",
#else
            " no TTC\r\n",
#endif
#ifdef AX02C2_RUNTIME
            ax02c2_application_id,(unsigned long)ax02c2_mmio_base);
#else
            ETH_BUILD_ID);
#endif
 if(!NetInterfaceStart())eth01_fail_stop();
 /* SDT AMD init_dma -> XSetupInterruptSystem owns GIC + GEM IRQ setup once.
  * No second XScuGic_DeviceInitialize or TTC/example platform_setup_timer.
  */
 Xil_ExceptionEnable();
#ifdef ETH02_RUNTIME
 EthSessionInit(NULL,ETH_BUILD_ID,eth_phy_speed);
#else
 EthSessionInit(test_ddr,ETH_BUILD_ID,eth_phy_speed);
#endif
 if(!NetListen()){xil_printf("ETH01 BIND_FAIL STOP\r\n");eth01_fail_stop();}
 xil_printf(ETH_LABEL " TCP_READY 192.168.50.%u:%u MAC=02:45:30:31:00:10"
#ifndef ETH02_RUNTIME
            " DDR=10000000..11ffffff"
#endif
            "\r\n",ETH_IP_LAST,ETH_TCP_PORT);
 for(;;){
  NetService();
#ifdef ETH02_RUNTIME
  if(Eth02Pending())RunExperiment();
#endif
 }
}
#endif
