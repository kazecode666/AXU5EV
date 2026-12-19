enum { GEM_PRIORITY = 0xa0u };
#define GEM_IRQ ((XPAR_XEMACPS_0_INTERRUPTS & 0xfffu) + 32u)
static volatile bool gem_pending;
static Xil_InterruptHandler gem_handler;
static void *gem_device;
static bool startup_uart = true;

void __real_outbyte(char byte);
void __wrap_outbyte(char byte)
{
    /* Vendor DMA recovery can log from the foreground. Keep UART at startup. */
    if (startup_uart) {
        __real_outbyte(byte);
    }
}

static void gem_interrupt(void *unused)
{
    (void)unused;
    XScuGic_Disable(&interrupt_controller, GEM_IRQ);
    gem_pending = true;
}

int MotorControlGemConnect(void *device, Xil_InterruptHandler handler, uint32_t sdt_irq, UINTPTR parent)
{
    if (sdt_irq != XPAR_XEMACPS_0_INTERRUPTS || (sdt_irq >> 12) != 4u ||
        parent != XPAR_XSCUGIC_0_BASEADDR || GEM_IRQ != 95u) {
        return XST_FAILURE;
    }
    /* The vendor recovery path can reinitialize the same DMA rings. */
    if (gem_device == device) {
        return XST_SUCCESS;
    }
    if (XScuGic_Connect(&interrupt_controller, GEM_IRQ, gem_interrupt, NULL) != XST_SUCCESS) {
        return XST_FAILURE;
    }
    XScuGic_SetPriorityTriggerType(&interrupt_controller, GEM_IRQ, GEM_PRIORITY, 0x1u);
    gem_device = device;
    gem_handler = handler;
    return XST_SUCCESS;
}

void motor_control_gem_poll(void)
{
    if (gem_pending) {
        gem_pending = false;
        gem_handler(gem_device);
        XScuGic_Enable(&interrupt_controller, GEM_IRQ);
    }
}
