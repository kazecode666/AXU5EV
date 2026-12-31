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
#define TF_NAGLEMEMERR 0x80U
struct tcp_pcb { size_t unsent, unacked; unsigned flags; };
struct pbuf { const char *data; u16_t tot_len; };
static struct tcp_pcb *peer;
static int net, read_closed, block_write, out_error, outputs, writes, runs, stops;
static u32_t now;
static uint8_t packet[8192];
static size_t sent;
static char stream[24000];
static u16_t room=1460;
static int hold;
#ifdef PROGRESS
static err_t (*ack_fn)(void *, struct tcp_pcb *, u16_t);
#define tcp_sent(p,fn) (ack_fn=(fn))
#define tcp_mss(p) 1460
static void acked(struct tcp_pcb *p, u16_t n){assert(ack_fn(NULL,p,n)==ERR_OK);}
#endif
static u32_t sys_now(void){return now;}
static void disconnected(void *,err_t);
static void tcp_abort(struct tcp_pcb *p){p->unsent=0;disconnected(NULL,ERR_ABRT);}
static void pbuf_free(struct pbuf *p){(void)p;}
static void pbuf_copy_partial(struct pbuf *p, void *to, unsigned n, unsigned o){memcpy(to,p->data+o,n);}
static u16_t tcp_sndbuf(struct tcp_pcb *p){(void)p;return room;}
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
    assert(sent+p->unsent+n<=sizeof(stream));
    memcpy(stream+sent+p->unsent,data,n);
    p->unsent+=n; ++writes; return ERR_OK;
}
static err_t tcp_output(struct tcp_pcb *p){
    ++outputs;
    if(out_error)return out_error;
    p->flags &= ~TF_NAGLEMEMERR;
    if(hold)return ERR_OK;
    sent+=p->unsent; p->unsent=0; return ERR_OK;
}
bool e2_stop_line(const uint8_t *p,size_t n){return n==6 && !memcmp(p+2,"STOP",4);}
size_t motor_control_reply(char *out,size_t cap,const uint8_t *line,size_t n){
    ++runs;
    if(e2_stop_line(line,n))++stops;
#ifdef CHECK_LINK
    eth_link.received_id=eth_link.completed_id=line[0]-'0';
#endif
    size_t len=line[2]=='F'?2726:line[2]=='S' && n>6?6031:line[2]=='L'?2800:64;
    assert(len<=cap); memset(out,line[0],len); return len;
}
/* CALLBACKS */
static void feed(const char *s){
    struct pbuf p={s,(u16_t)strlen(s)};
    assert(received(NULL,peer,&p,0)==ERR_OK);
    NetService();
}
#ifdef CHECK_LINK
static void pressure(void)
{
    struct tcp_pcb a = {0}, b = {0};
    accepted(NULL,&a,0);
    room=8192;
    feed("1 Field\n");
    printf("2726 B after first poll %zu, writes %d, output calls %d\n",sent,writes,outputs);
    size_t left;
    EthTxPeek(&left);
    assert(sent+left==2726);
    NetService();
    assert(sent==2726 && runs==1 && a.unsent==0);
#ifdef PROGRESS
    assert(writes==1 && outputs==1 && eth_link.tx_written==2726);
    assert(!eth_link.tx_acked && eth_link.tx_bytes==2726);
    acked(&a,1000);
    assert(eth_link.tx_acked==1000);
#endif
    room=1460; feed("2 Field\n");
    room=0;
    int calls=outputs;
    for(int i=0;i<100;i++)NetService();
    EthTxPeek(&left);
    assert(left==1266 && outputs==calls && runs==2);
    printf("no credit: remaining %zu, blocked id %u\n",left,eth_link.write_blocked_id);
#ifdef PROGRESS
    assert(eth_link.sndbuf_zero && eth_link.tx_written==1460);
    acked(&a,1726+300); /* cumulative ACK finishes #1 and starts #2 */
    assert(eth_link.tx_acked==300);
#endif
    room=333; NetService();
    block_write=1; room=8192; NetService();
    EthTxPeek(&left);
    assert(left==933 && eth_link.write_blocked_id==2);
    block_write=0; NetService();
    assert(sent==5452 && !a.unsent && runs==2);
#ifdef PROGRESS
    acked(&a,2426);
    assert(eth_link.tx_acked==2726);
#endif
    /* ERR_OK is also legal when the window prevents output. */
    hold=1; feed("3 Sample\n");
    calls=outputs;
    for(int i=0;i<100;i++)NetService();
    assert(a.unsent==6031 && !eth_link.retry_output);
    printf("6031 B, held window: first poll output count %d, total %d\n",calls,outputs);
#ifdef PROGRESS
    assert(eth_link.stack_unsent && outputs==calls);
    assert(eth_link.tx_written==6031 && !eth_link.tx_acked && !eth_link.sndbuf_zero);
#endif
    hold=0; tcp_output(&a); NetService();
    assert(sent==11483 && runs==3);
    room=1460; feed("4 Sample\n");
    room=0; feed("5 update\n6 STOP\n");
    assert(runs==5 && stops==1 && eth_link.tx_id==4);
    room=8192;
    for(int i=0;i<6;i++)NetService();
    assert(sent==17578 && runs==5);
    for(size_t i=0;i<sent;i++)
        assert(stream[i]==(i<2726?'1':i<5452?'2':i<11483?'3':i<17514?'4':'6'));
#ifdef PROGRESS
    acked(&a,6031+6031+17);
    assert(eth_link.tx_id==6 && eth_link.tx_acked==17);
#endif
    room=1460; feed("7 Field\n"); room=0; NetService();
    accepted(NULL,&b,0);
    EthTxPeek(&left); assert(!left && eth_previous.tx_id==7 && !eth_link.tx_id);
#ifdef PROGRESS
    assert(eth_previous.sndbuf_zero && eth_previous.tx_written==1460);
    assert(eth_previous.tx_bytes==2726 && !eth_previous.tx_acked);
    assert(eth_previous.session && eth_previous.session!=eth_link.session);
#endif
    room=8192; feed("1 heartbeat\n");
    assert(sent==19102 && stream[sent-1]=='1' && runs==7);
#ifdef PROGRESS
    acked(&b,64); assert(eth_link.tx_acked==64 && eth_previous.tx_id==7);
#endif
    /* A missing ACK alone must not trigger foreground retries. */
    calls=outputs;
    b.unacked=64; b.flags=TF_NAGLEMEMERR;
    now=UINT32_MAX; NetService();
    assert(!eth_link.retry_output && outputs==calls);
    b.unacked=0;
    hold=1; feed("2 Field\n");
    assert(b.unsent==2726 && !eth_link.retry_output);
    b.flags=TF_NAGLEMEMERR; /* stack-internal failure, no observed err_t */
    for(int i=0;i<100;i++)NetService();
    assert(eth_link.retry_output && outputs==calls+1 && !eth_link.output_error_id);
    hold=0; ++now; NetService();
    assert(!b.unsent && outputs==calls+2 && eth_link.tx_output_retries==1);
    assert(!eth_link.retry_output && !eth_link.tx_output_mem_errors && runs==8);
    puts("PASS unacked only, implicit output retry at wrap, no invented error");
    puts("PASS exact stream, sndbuf 0, partial, ERR_MEM, window, STOP, new session");
}
#endif
int main(int argc,char **argv){
    (void)argv;
#ifdef CHECK_LINK
    if(argc>1){pressure();return 0;}
#else
    (void)argc;
#endif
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
