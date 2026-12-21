#include "motor_control_ethernet.h"
#include "link_ro.h"
#include "xparameters.h"
#include "xscugic.h"
#include "xil_exception.h"
#include "xil_mmu.h"
#include "lwip/sys.h"

static XScuGic interrupt_controller;
#include "gem_irq.inc"

#include "reader.inc"

int main(void)
{
    Xil_SetTlbAttributes(RO_BASE, NORM_NONCACHE | INNER_SHAREABLE);
    request = (Request){.abi = RO_ABI, .boot = advance(BOX->request.boot)};
    put_request(BOX, &request);
    XScuGic_Config *cfg = XScuGic_LookupConfig(XPAR_XSCUGIC_0_BASEADDR);
    if (!cfg || XScuGic_CfgInitialize(&interrupt_controller, cfg, cfg->CpuBaseAddress) != XST_SUCCESS)
        return 1;
    Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_INT,
        (Xil_ExceptionHandler)XScuGic_InterruptHandler, &interrupt_controller);
    if (!motor_control_net_start() || !gem_device) return 2;
    startup_uart = false;
    XScuGic_Enable(&interrupt_controller, GEM_IRQ);
    Xil_ExceptionEnable();
    for (;;) motor_control_net_poll();
}
