#include "eth_service.h"
#include "eth_model_if.h"
#ifdef MOTOR_CONTROL_ETHERNET
#include "motor_control_ethernet.h"
#endif
#ifdef ETH02_RUNTIME
#include "eth02_runtime.h"
#endif
#include <string.h>
#ifdef E4_CONTROL
static uint8_t rx[8192],tx[12288]; /* AN706 sample and controller state in one publication */
#else
static uint8_t rx[8192],tx[ETH_HEADER+ETH_PAYLOAD];
#endif
static size_t used,txsize,txsent,credit;
#ifndef MOTOR_CONTROL_ETHERNET
static uint8_t reply[ETH_PAYLOAD];
static uint8_t *bulk;
static uint32_t build_id,link_speed,transfer,lastseq,total,written,bulk_tid;
static int session,sealed;
#endif
#ifdef E2_DUAL
/* A queued STOP must reach R5 even while a previous trace reply is draining.
 * The protocol is single-flight. Discard superseded complete lines before STOP. */
extern bool e2_stop_line(const uint8_t *bytes, size_t length);
#ifdef E4_CONTROL
static uint8_t stop_reply[6144];
#else
static uint8_t stop_reply[1024];
#endif
static size_t stop_size;

static int prioritize_stop(void)
{
    size_t start = 0;
    while (start < used) {
        const uint8_t *end = memchr(rx + start, '\n', used - start);
        if (!end) break;
        size_t length = (size_t)(end - rx) - start;
        if (e2_stop_line(rx + start, length)) {
            stop_size = motor_control_reply((char *)stop_reply, sizeof(stop_reply), rx + start, length);
            if (!stop_size) return -1;
            size_t consumed = start + length + 1;
            credit += consumed;
            used -= consumed;
            memmove(rx, rx + consumed, used);
            break;
        }
        start += length + 1;
    }
    return 0;
}
#endif
#if defined(RO_NETWORK) && defined(E4_CONTROL)
volatile EthLink eth_link, eth_previous;

static void begin_reply(size_t bytes)
{
 eth_link.tx_id=eth_link.completed_id;
 eth_link.tx_bytes=bytes;
 eth_link.tx_written=eth_link.tx_acked=eth_link.sndbuf_zero=0;
}
#endif
void EthSessionReset(void){
#if defined(RO_NETWORK) && defined(E4_CONTROL)
 if(eth_link.received_id)eth_previous=eth_link;
 eth_link=(EthLink){0};
#endif
#ifdef E2_DUAL
 stop_size=0;
#endif
 used=txsize=txsent=credit=0;
#ifndef MOTOR_CONTROL_ETHERNET
 transfer=lastseq=total=written=bulk_tid=0;session=sealed=0;
#ifdef ETH02_RUNTIME
 Eth02TransferReset();
#else
 EthModelDisconnect();
#endif
#endif
}
#ifndef MOTOR_CONTROL_ETHERNET
void EthSessionInit(uint8_t *data,uint32_t build,uint32_t speed){
 bulk=data;build_id=build;link_speed=speed;
#ifdef ETH02_RUNTIME
 Eth02Init(build,speed);
#else
 EthModelInit();
#endif
 EthSessionReset();
}
#endif
int EthRxTryPush(const uint8_t *p,size_t len){
 if(len>sizeof(rx)-used)return ETH_FULL;
 memcpy(rx+used,p,len);used+=len;return ETH_OK;
}
const uint8_t *EthTxPeek(size_t *n){*n=txsize-txsent;return tx+txsent;}
void EthTxConsume(size_t n){if(n<=txsize-txsent){txsent+=n;if(txsent==txsize)txsent=txsize=0;}}
size_t EthRxTakeCredit(void){size_t n=credit;credit=0;return n;}
size_t EthRxBuffered(void){return used;}
int EthNetService(void){
#ifdef MOTOR_CONTROL_ETHERNET
#ifdef E2_DUAL
 if(!stop_size && prioritize_stop()<0)return -1;
 if(txsize)return 0;
 if(stop_size){
#if defined(RO_NETWORK) && defined(E4_CONTROL)
  begin_reply(stop_size);
#endif
  memcpy(tx,stop_reply,stop_size);
  txsize=stop_size;txsent=stop_size=0;
  return 1;
 }
#else
 if(txsize)return 0;
#endif
 const uint8_t *end=memchr(rx,'\n',used);
 if(!end)return used==sizeof(rx)?-1:0;
 const size_t length=(size_t)(end-rx);
 txsize=motor_control_reply((char *)tx,sizeof(tx),rx,length);
 if(!txsize)return -1;
#if defined(RO_NETWORK) && defined(E4_CONTROL)
 begin_reply(txsize);
#endif
 txsent=0;
 const size_t consumed=length+1;
 credit+=consumed;
 used-=consumed;
 memmove(rx,rx+consumed,used);
 return 1;
#else
 EthFrame f;int rc;
#ifndef ETH02_RUNTIME
 uint32_t count,seq;uint16_t n;uint8_t b[256];
#endif
 if(txsize)return 0;
 rc=EthDecode(rx,used,&f);if(rc<=0)return rc;
 if(!f.transfer || !f.seq || (session && (f.transfer!=transfer || f.seq<=lastseq)))return -1;
#ifndef ETH02_RUNTIME
 if(!session)EthModelConnect();
#endif
 session=1;transfer=f.transfer;lastseq=f.seq;
 const uint8_t *payload=rx+ETH_HEADER;
 uint8_t kind=f.kind;
 uint32_t length=0,error=0;
#ifdef ETH02_RUNTIME
 error=Eth02Request(&f,payload,reply,&length);
#else
 if((kind==1 || kind==2 || kind==7) && (f.total || f.offset))return -1;
 switch(kind){
 case 1:
  if(f.len>256){error=1;break;}
  memcpy(reply,payload,f.len);length=f.len;break;
 case 2:
  if(f.len>256){error=1;break;}
  if(EthModelRxTryPush(payload,(uint16_t)f.len,f.seq)!=ETH_OK){error=2;break;}
  EthModelService(1);
  if(EthModelTxTryPop(b,&n,&seq,&count)!=ETH_OK || seq!=f.seq){error=3;break;}
  EthPut32(reply,count);memcpy(reply+4,b,n);length=n+4;break;
 case 3:
  if(f.len || f.offset || !f.total || f.total>ETH_BULK){error=4;break;}
  total=f.total;written=0;sealed=0;bulk_tid=f.transfer;break;
 case 4:
  if(sealed || !total || f.transfer!=bulk_tid || f.total!=total || f.offset!=written || !f.len || f.len>total-written){error=5;break;}
  memcpy(bulk+written,payload,f.len);written+=f.len;break;
 case 6:
  if(f.len!=4 || !total || written!=total || f.total!=total || f.offset){error=6;break;}
  count=EthCrc(bulk,total);
  if(count!=EthGet32(payload)){error=7;break;}
  sealed=1;EthPut32(reply,count);length=4;break;
 case 5:
  if(!sealed || f.len || f.total!=total || f.offset>=total){error=8;break;}
  length=total-f.offset;if(length>ETH_PAYLOAD)length=ETH_PAYLOAD;
  memcpy(reply,bulk+f.offset,length);break;
 case 7:
  if(f.len){error=9;break;}
  EthPut32(reply,build_id);EthPut32(reply+4,link_speed);EthPut32(reply+8,1); /* I ON / D OFF */
  EthPut32(reply+12,EthModelGetCount());length=16;break;
 default:error=10;
 }
#endif
 if(error){f.kind=255;EthPut32(reply,error);length=4;}
 else f.kind=kind|128;
 credit+=ETH_HEADER+f.len;
 used-=ETH_HEADER+f.len;memmove(rx,rx+ETH_HEADER+f.len,used);
 f.len=length;txsize=EthEncode(tx,&f,reply);txsent=0;
 return 1;
#endif
}
