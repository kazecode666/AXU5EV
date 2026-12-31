/* Offline d6 lwIP core. The synthetic netif counts payloads, never uses a NIC. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "lwip/init.h"
#include "lwip/priv/tcp_priv.h"
#include "lwip/timeouts.h"

static u32_t ms, acked;
static unsigned sent, sizes[12];
static struct netif fake;
static struct tcp_pcb *pcb;
u32_t sys_now(void) { return ms; }

static err_t output(struct netif *n, struct pbuf *p, const ip4_addr_t *ip)
{
    assert(p->tot_len >= 40 && sent < 12);
    sizes[sent++] = p->tot_len - 40;
    printf("%u ms payload=%u\n",ms,sizes[sent-1]);
    return ERR_OK;
}

static err_t start(struct netif *n)
{
    n->output=output;
    n->mtu=1500;
    return ERR_OK;
}

static err_t confirm(void *arg, struct tcp_pcb *p, u16_t len)
{
    acked+=len;
    printf("ACK +%u total=%u sndbuf=%u\n",len,acked,(unsigned)tcp_sndbuf(p));
    return ERR_OK;
}

static void acknowledge(u32_t bytes)
{
    struct pbuf *p=pbuf_alloc(PBUF_RAW, TCP_HLEN, PBUF_RAM);
    struct tcp_hdr *h=p->payload;
    memset(h,0,TCP_HLEN);
    h->src=lwip_htons(pcb->remote_port);
    h->dest=lwip_htons(pcb->local_port);
    h->seqno=lwip_htonl(pcb->rcv_nxt);
    h->ackno=lwip_htonl(pcb->lastack+bytes);
    h->wnd=lwip_htons(TCP_WND);
    TCPH_HDRLEN_FLAGS_SET(h,5,TCP_ACK);
    ip_data.current_netif=ip_data.current_input_netif=&fake;
    ip_addr_copy(ip_data.current_iphdr_src,pcb->remote_ip);
    ip_addr_copy(ip_data.current_iphdr_dest,pcb->local_ip);
    tcp_input(p,&fake);
}

int main(void)
{
    ip4_addr_t addr, mask, gw;
    IP4_ADDR(&addr,192,0,2,1);
    IP4_ADDR(&mask,255,255,255,0);
    IP4_ADDR(&gw,192,0,2,2);
    lwip_init();
    assert(netif_add(&fake,&addr,&mask,&gw,NULL,start,NULL));
    netif_set_up(&fake);
    netif_set_link_up(&fake);
    pcb=tcp_new();
    pcb->state=ESTABLISHED;
    ip_addr_copy_from_ip4(pcb->local_ip,addr);
    ip_addr_copy_from_ip4(pcb->remote_ip,gw);
    pcb->local_port=5002; pcb->remote_port=12345;
    pcb->snd_wnd_max=pcb->cwnd=TCP_WND;
    pcb->mss=TCP_MSS;
    pcb->snd_wnd=TCP_MSS;
    pcb->lastack=pcb->snd_nxt=pcb->snd_lbb=100;
    tcp_nagle_disable(pcb);
    tcp_sent(pcb,confirm);
    TCP_REG_ACTIVE(pcb);
    char data[2726]={0};
    assert(tcp_write(pcb,data,sizeof(data),TCP_WRITE_FLAG_COPY)==ERR_OK);
    assert(tcp_output(pcb)==ERR_OK);
    assert(sent==1 && sizes[0]==1460 && pcb->unsent && pcb->unacked);
    printf("ERR_OK, unsent=%u, unacked=%u\n",pcb->unsent->len,pcb->unacked->len);
    acknowledge(1460);
    assert(sent==2 && sizes[1]==1266 && !pcb->unsent && pcb->unacked);
    acknowledge(1266);
    assert(acked==2726 && !pcb->unacked && tcp_sndbuf(pcb)==TCP_SND_BUF);
    assert(tcp_write(pcb,data,sizeof(data),TCP_WRITE_FLAG_COPY)==ERR_OK);
    assert(tcp_output(pcb)==ERR_OK);
    assert(sent==4 && sizes[2]==1460 && sizes[3]==1266 && !pcb->unsent);
    acknowledge(1460);
    for(ms=1;ms<=350;ms++)sys_check_timeouts();
    assert(sent==4 && pcb->unacked && !pcb->unsent);
    printf("350 ms without final ACK, unacked=%u RTO=%d ticks\n",pcb->unacked->len,pcb->rto);
    for(;ms<10000 && sent==4;ms++)sys_check_timeouts();
    assert(sent==5 && sizes[4]==1266);
    acknowledge(1266);
    assert(acked==5452 && tcp_sndbuf(pcb)==TCP_SND_BUF);
    puts("PASS d6 lwIP core / simulated window and missing ACK");
    return 0;
}
