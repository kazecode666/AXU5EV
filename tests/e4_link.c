/* Foreground lwIP ownership test. Include the actual callbacks and FIFO. */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "eth_service.h"
#include "eth_model_if.h"
typedef int err_t;
typedef uint16_t u16_t;
typedef uint32_t u32_t;
enum { ERR_OK, ERR_MEM=-1, ERR_ABRT=-2, TCP_WRITE_FLAG_COPY=1 };
struct tcp_pcb { size_t unsent, unacked; };
struct pbuf { const char *data; u16_t tot_len; };
static struct tcp_pcb *peer;
static int net, read_closed, block_write, out_error, outputs, writes, runs, stops;
static u32_t now;
static uint8_t packet[8192];
static size_t sent;
static u32_t sys_now(void){return now;}
static void disconnected(void *,err_t);
static void tcp_abort(struct tcp_pcb *p){p->unsent=0;disconnected(NULL,ERR_ABRT);}
static void pbuf_free(struct pbuf *p){(void)p;}
static void pbuf_copy_partial(struct pbuf *p, void *to, unsigned n, unsigned o){memcpy(to,p->data+o,n);}
static u16_t tcp_sndbuf(struct tcp_pcb *p){(void)p;return 8192;}
#define tcp_recv(p,f) ((void)0)
#define tcp_err(p,f) ((void)0)
#define tcp_recved(p,n) ((void)0)
#define tcp_nagle_disable(p) ((void)0)
#define xemacif_input(n) ((void)net)
#define sys_check_timeouts() ((void)0)
#define tcp_close(p) ERR_OK
static err_t tcp_write(struct tcp_pcb *p,const void *data,u16_t n,int flags){
    assert(data && flags==TCP_WRITE_FLAG_COPY);
    if(block_write)return ERR_MEM;
    p->unsent+=n; ++writes; return ERR_OK;
}
static err_t tcp_output(struct tcp_pcb *p){
    ++outputs;
    if(out_error)return out_error;
    sent+=p->unsent; p->unsent=0; return ERR_OK;
}
bool e2_stop_line(const uint8_t *p,size_t n){return n==6 && !memcmp(p+2,"STOP",4);}
size_t motor_control_reply(char *out,size_t cap,const uint8_t *line,size_t n){
    ++runs;
    if(e2_stop_line(line,n))++stops;
#ifdef CHECK_LINK
    eth_link.received_id=eth_link.completed_id=line[0]-'0';
#endif
    size_t len=line[2]=='L'?2800:64;
    assert(len<=cap); memset(out,line[0],len); return len;
}
/* CALLBACKS */
static void feed(const char *s){
    struct pbuf p={s,(u16_t)strlen(s)};
    assert(received(NULL,peer,&p,0)==ERR_OK);
    NetService();
}
int main(void){
    struct tcp_pcb a={0};
    accepted(NULL,&a,0);
    feed("1 hea"); assert(!runs);
    feed("rtbeat\n"); assert(runs==1 && outputs==1 && sent==64);
    block_write=1; feed("2 update\n"); assert(writes==1);
    feed("3 update\n4 STOP\n"); assert(stops==1 && runs==3);
    block_write=0; NetService(); NetService(); assert(sent==192 && runs==3);
    out_error=ERR_MEM; feed("5 Long\n"); assert(a.unsent==1460);
    out_error=0; NetService(); assert(sent==2992 && runs==4);
    now=UINT32_MAX; out_error=ERR_MEM; feed("6 Long\n"); NetService();
    int count=outputs;
    for(int i=0;i<100;++i)NetService();
    assert(outputs==count && runs==5 && writes==7 && a.unsent==2800);
    ++now; NetService(); NetService();
    out_error=0; ++now; NetService();
#ifdef CHECK_LINK
    assert(outputs==count+2 && sent==5792 && !a.unsent && writes==7 && runs==5);
    assert(eth_link.tx_output_retries==2 && eth_link.tx_output_mem_errors==4);
    assert(eth_link.write_blocked_id==2 && eth_link.output_error_id==6);
    out_error=ERR_MEM; feed("7 heartbeat\n"); a.unsent=0; count=outputs;
    ++now; NetService(); assert(!eth_link.retry_output && outputs==count);
    struct tcp_pcb b={0};
    feed("8 update\n"); accepted(NULL,&b,0);
    assert(eth_previous.completed_id==8 && eth_previous.retry_output && !eth_link.retry_output);
    ++now; NetService(); assert(outputs==count+1);
    out_error=0; feed("1 heartbeat\n"); assert(sent==5856 && runs==8);
    out_error=ERR_MEM; feed("2 heartbeat\n"); disconnected(NULL,ERR_ABRT);
    assert(!eth_link.retry_output && eth_previous.retry_output);
    puts("PASS output retry, STOP, rollover, drain, peer replacement and disconnect");
#else
    assert(outputs==count && a.unsent==2800 && writes==7 && runs==5);
    puts("no extra output, tail pending until stack service");
#endif
}
