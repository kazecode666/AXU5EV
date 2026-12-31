#!/usr/bin/env python3
"""PR122 · ACK 打开窗口后，lwIP 自动续发遇到一次临时背压的离线回归。

在 AXU5EV 的 PR122 检出目录运行，传入本机 Xilinx lwIP 2.2.0 路径。
    python PR122_ack_repro.py --lwip <lwip-2.2.0目录> --trial
可选 --base <PR121的检出目录> 对比旧版，--cc 可指定 MinGW GCC。
修复后用 --check 验证当前检出的正式代码能否在原 350 ms 内恢复。
输出 by350 是第 350 ms 时由模拟网卡接受的负载字节数，非应用接收字节数。
done_ms 是全行交给模拟网卡的时间，-1 表示到 600 ms 仍未交完。
模拟超过 350 ms 只为观察随后发生的协议栈动作，客户端时限不变。
start 只改变模拟定时器相位。injected=1000 用来模拟全程持续受阻。
一行请求只允许执行一次，最终数据按字节比对，并单独检查累计 ACK。

读取应用发送代码、FIFO 与已有的 stack.c。所有生成和编译都在临时目录。
不连接开发板或任何网络，不改工作树。--trial 只改临时副本。
使用简化的 NO_SYS 主机配置和合成 netif，模拟时间，非硬件实测。
本次复核使用 PR122 3f50ab9、Xilinx/embeddedsw 5aebf0d 下的 lwip220。
故障输入限定为窗口先容纳 1460 B，收到 ACK 后续发失败。不能据此归因实机 #9802。
"""
import argparse
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

OPTS = """#define NO_SYS 1
#define SYS_LIGHTWEIGHT_PROT 0
#define LWIP_NETCONN 0
#define LWIP_SOCKET 0
#define LWIP_RAW 0
#define LWIP_TCP 1
#define LWIP_UDP 0
#define LWIP_ICMP 0
#define LWIP_IGMP 0
#define LWIP_DHCP 0
#define LWIP_DNS 0
#define LWIP_TIMERS 1
#define LWIP_ARP 0
#define LWIP_IPV6 0
#define IP_REASSEMBLY 0
#define IP_FRAG 0
#define LWIP_TCP_KEEPALIVE 0
#define TCP_MSS 1460
#define TCP_SND_BUF 8192
#define TCP_WND 8192
#define MEM_SIZE 131072
#define MEM_ALIGNMENT 8
#define MEMP_NUM_TCP_SEG 256
#define CHECKSUM_CHECK_TCP 0
#define CHECKSUM_GEN_TCP 0
#define CHECKSUM_CHECK_IP 0
#define CHECKSUM_GEN_IP 0
#define LWIP_STATS 0
#define LWIP_NETIF_API 0
"""

# 只在选用 --trial 时插入。标志代表有待推进的输出，不等于捕获到具体错误码。
TRIAL = """
 if(peer && !eth_link.retry_output && peer->unsent && (peer->flags & TF_NAGLEMEMERR)){
   output_ms=sys_now();
   eth_link.retry_output=1;
 }
"""

SETUP = r"""
#include <stdbool.h>
#include <stdlib.h>
#include "eth_service.h"
#include "eth_model_if.h"
u32_t sys_now(void);
static unsigned total, sent_bytes, calls, failures, tries, tick, first_done, tries_at_deadline;
static u32_t ms;
static int net, read_closed;
static struct tcp_pcb *peer;
static uint8_t packet[8192], expected[8192], observed[8192];
static void xemacif_input(int *v) {(void)v;}
static void mbdl4_disconnected(void) {}
bool e2_stop_line(const uint8_t *p,size_t n) {return false;}
size_t motor_control_reply(char *out,size_t cap,const uint8_t *p,size_t n) {
    assert(n && cap>total && total<=sizeof(expected));
    calls++;
    eth_link.received_id=eth_link.completed_id=9802;
    for(unsigned i=0;i<total-1;i++) expected[i]=(uint8_t)('A'+i%26);
    expected[total-1]='\n';
    memcpy(out,expected,total);
    return total;
}
#include "app_callbacks.inc"
static struct netif fake;
static struct tcp_pcb *pcb;
u32_t sys_now(void) {return ms;}

static err_t output(struct netif *n,struct pbuf *p,const ip4_addr_t *ip) {
    /* Plain IPv4/TCP. No negotiated options and no physical interface. */
    assert(p->tot_len>=40);
    unsigned size=p->tot_len-40;
    if(!size) return ERR_OK;
    tries++;
    if(sent_bytes==1460 && failures) {failures--; return ERR_MEM;}
    assert(sent_bytes+size<=total);
    assert(pbuf_copy_partial(p,observed+sent_bytes,size,40)==size);
    sent_bytes+=size;
    if(sent_bytes==total) first_done=ms-tick;
    return ERR_OK;
}
"""

TEST = r"""
    assert(argc==4);
    total=atoi(argv[1]);
    failures=atoi(argv[2]);
    tick=atoi(argv[3]);
    unsigned initial_failures=failures;
    assert(accepted(NULL,pcb,0)==ERR_OK);
    TCP_REG_ACTIVE(pcb);
    for(ms=0;ms<tick;ms++) NetService();
    const char query[]="9802 sample\n";
    pcb->rcv_nxt=1012;
    pcb->rcv_wnd=TCP_WND-12;
    pcb->rcv_ann_right_edge=1000+TCP_WND;
    assert(EthRxTryPush((const uint8_t*)query,sizeof(query)-1)==0);
    for(int i=0;i<15;i++) NetService();
    assert(sent_bytes==1460 && pcb->unsent && pcb->unacked && calls==1);
    /* One simulated ms later the receiver ACKs the first part and opens
       its window. The real tcp_input() tries to send the remainder. */
    ms++;
    acknowledge(1460);
    if(initial_failures) {
        assert(failures==initial_failures-1 && pcb->unsent);
        assert(pcb->flags & TF_NAGLEMEMERR);
    }
    unsigned at_deadline=0, pending=0, err=0, retries=0;
    for(;ms<=tick+600;ms++) {
        for(int j=0;j<15;j++) NetService();
        if(ms==tick+350) {
            at_deadline=sent_bytes;
            pending=!!pcb->unsent;
            tries_at_deadline=tries;
            err=eth_link.tx_output_mem_errors;
            retries=eth_link.tx_output_retries;
        }
        /* Observe late output even though the real client would close. */
        if(ms>=tick+350 && sent_bytes==total)break;
    }
    assert(calls==1 && !memcmp(expected,observed,sent_bytes));
    if(sent_bytes==total) {
        acknowledge(total-1460);
        assert(!pcb->unsent && !pcb->unacked);
#ifdef SESSION_PROGRESS
        assert(eth_link.tx_acked==total && eth_link.tx_written==total);
#endif
    }
    if(!initial_failures)assert(retries==0 && first_done==1);
    /* Retries in one simulated millisecond must not track poll count. */
    assert(retries<=350);
    printf("bytes=%u  injected=%u  start=%u  by350=%u  unsent=%u  "
           "app_mem_errors=%u  app_retries=%u  tx_calls=%u  done_ms=%d  commands=%u\n",
           total,initial_failures,tick,at_deadline,pending,err,retries,
           tries_at_deadline,first_done?(int)first_done:-1,calls);
    return at_deadline==total?0:3;
}
"""

def put(file, data):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(data, encoding="utf-8")


def read(file):
    return file.read_text(encoding="utf-8")


def harness(root):
    stack = read(root / "verification/experiment/e4/review122/stack.c")
    part = stack[:stack.index("static u32_t ms, acked;")] + SETUP
    part += stack[stack.index("static err_t start("):stack.index("static err_t confirm(")]
    part += stack[stack.index("static void acknowledge("):stack.index("    tcp_sent(pcb,confirm);")]
    return part.replace("int main(void)", "int main(int argc,char **argv)") + TEST


def compare(folder, code, source, label, cc, trial):
    eth = source / "firmware/r5/ethernet"
    platform = read(eth / "eth_platform.c")
    cb = platform[platform.index("static void disconnected("):platform.index("#ifdef ETH02_RUNTIME\n/* All TCP")]
    if trial:
        mark = " if(peer && eth_link.retry_output){"
        if cb.count(mark) != 1:
            raise ValueError("请按新版 NetService 手动核对插入点")
        cb = cb.replace(mark, TRIAL + mark)
    for name in ("eth_service.h", "eth_protocol.h", "eth_service.c"):
        put(folder/name, read(eth/name))
    put(folder/"eth_model_if.h", "enum {ETH_OK, ETH_FULL};\n")
    put(folder/"motor_control_ethernet.h",
        "#include <stdbool.h>\nsize_t motor_control_reply(char *,size_t,const uint8_t *,size_t);\n")
    put(folder/"app_callbacks.inc", cb)
    put(folder/"combo.c", code)
    exe = folder/(label+".exe")
    flags = ["-DE2_DUAL","-DMOTOR_CONTROL_ETHERNET","-DE4_CONTROL","-DRO_NETWORK","-DMBDL4_CONTROL"]
    if "tx_acked" in read(eth/"eth_service.h"):
        flags.append("-DSESSION_PROGRESS")
    objects = sorted(folder.glob("*.o"))
    run([*cc,*flags,"combo.c","eth_service.c",*objects,"-o",exe],cwd=folder,check=True)
    print("\n"+label, flush=True)
    missed = False
    # Controls, old heartbeat-sized reply and long sample. Vary the timer phase.
    for size,faults,tick in [(2726,0,260),(2726,1,260),(6022,0,260),(6022,1,260),
                             (6022,1,120),(6022,15,260),(6022,1000,260)]:
        p = run([exe,str(size),str(faults),str(tick)],cwd=folder,timeout=10)
        if p.returncode not in (0,3):
            raise RuntimeError(f"{label} failed with exit status {p.returncode}")
        if faults==1000:
            if p.returncode!=3:
                raise RuntimeError("持续受阻场景不应提前成功")
        elif p.returncode==3:
            missed = True
    return missed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=Path.cwd())
    parser.add_argument("--base",type=Path,help="optional PR121 checkout")
    parser.add_argument("--lwip",type=Path,required=True,help="lwip-2.2.0 root or its src folder")
    parser.add_argument("--cc",default="gcc",help="host GCC path")
    parser.add_argument("--trial",action="store_true",help="also run temporary retry candidate")
    parser.add_argument("--check",action="store_true",help="fail on recoverable timeout in current source")
    args=parser.parse_args()
    lib=args.lwip.resolve()
    if (lib/"src/core/tcp.c").is_file():
        lib=lib/"src"
    modules="def init inet_chksum ip mem memp netif pbuf stats tcp tcp_in tcp_out timeouts ipv4/ip4 ipv4/ip4_addr"
    files=[lib/"core"/(name+".c") for name in modules.split()]
    missing=[str(f) for f in files if not f.is_file()]
    if missing:
        raise FileNotFoundError(missing[0])
    code=harness(args.repo)
    with TemporaryDirectory(prefix="review122_") as temp:
        folder=Path(temp)
        put(folder/"lwipopts.h",OPTS)
        put(folder/"arch/cc.h","#include <stdio.h>\n")
        put(folder/"xlwipconfig.h","#pragma once\n")
        cc=[args.cc,"-std=c11","-I.","-I"+str(lib/"include")]
        run([*cc,"-c",*files],cwd=folder,check=True)
        if args.base:
            compare(folder,code,args.base,"baseline",cc,False)
        failed=compare(folder,code,args.repo,"current",cc,False)
        if args.trial and compare(folder,code,args.repo,"trial",cc,True):
            raise SystemExit("temporary candidate did not recover")
        if args.check and failed:
            raise SystemExit("current code missed a recoverable 350 ms deadline")


if __name__=="__main__":
    main()
