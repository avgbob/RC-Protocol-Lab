// Executed-source harness for the actual optional P51 USB command parser.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
using uint8 = uint8_t;
using uint32 = uint32_t;
static unsigned clock_ms, off_calls;
static uint8_t RX_num = 8, option = 0, protocol = 97, sub_protocol = 5, p51_line_len;
static uint16_t remote_callback = 1;
static bool bind_flag, change_flag, wait_flag;
static bool Serial = true;
#define P51_DIAG_USB
#define P51_CONTROL_USB
#define PROTO_SGF22 97
#define SGF22_F35 5
#define TXRX_OFF 0
#define BIND_DONE (bind_flag = false)
#define BIND_IN_PROGRESS (bind_flag = true)
#define CHANGE_PROTOCOL_FLAG_on (change_flag = true)
#define CHANGE_PROTOCOL_FLAG_off (change_flag = false)
#define WAIT_BIND_off (wait_flag = false)
static uint32_t millis() { return clock_ms; }
static void XN297_SetTxRxMode(int mode) { assert(mode == TXRX_OFF); ++off_calls; }
extern "C" uint32 usb_cdcacm_rx(uint8*, uint32) { return 0; }
extern "C" uint32 usb_cdcacm_data_available(void) { return 0; }
extern "C" uint32 usb_cdcacm_tx(const uint8*, uint32 len) { return len; }
bool p51_ctrl_owned, p51_ctrl_running, p51_ctrl_authorized, p51_ctrl_start_requested;
uint8_t p51_ctrl_rx, p51_ctrl_option, p51_ctrl_edge_rx, p51_ctrl_edge_option;
#include "../buildsrc/Multiprotocol/P51_control.h"

static std::string command(unsigned seq, const std::string &verb)
{
    std::string body = std::to_string(seq) + " " + verb;
    uint8_t check = 0;
    for(char ch : body) check ^= ch;
    char suffix[4]; std::snprintf(suffix, sizeof suffix, "%02X", check);
    std::string line = body + "*" + suffix;
    char input[80]; std::strcpy(input, line.c_str());
    p51_ctrl_line(input);
    std::string answer(p51_ctrl_output);
    p51_ctrl_output_len = p51_ctrl_output_pos = 0;
    return answer;
}

int main()
{
    assert(command(11, "STATUS").find("mode=0,edge_rx=8,edge_opt=0,rx=8,opt=0") != std::string::npos);
    assert(command(1, "RUN 10").find("ERR,NOT_CONTROLLED") != std::string::npos);
    assert(command(2, "ENTER").find("OK,ENTERED_RF_OFF") != std::string::npos);
    assert(p51_ctrl_owned && !p51_ctrl_running && remote_callback == 0 && off_calls == 1);
    auto answer = command(3, "SET RX 0");
    assert(answer.find("OK,SET_APPLIED_RF_OFF") != std::string::npos && RX_num == 0);
    assert(command(3, "SET RX 0") == answer); // duplicate sequence is acknowledged without execution
    assert(command(4, "SET OPT 1").find("OK") != std::string::npos && option == 1);
    assert(command(5, "STATUS").find("edge_rx=8,edge_opt=0,rx=0,opt=1,run=0") != std::string::npos);
    assert(command(6, "RUN 4").find("ERR,REFUSED") != std::string::npos); // explicit authorization required
    assert(command(7, "AUTHORIZE").find("OK") != std::string::npos);
    assert(command(8, "RUN 4").find("OK,BIND_REQUESTED") != std::string::npos);
    assert(p51_ctrl_running && bind_flag && change_flag && p51_ctrl_start_requested);
    clock_ms = 2001;
    p51_ctrl_service();
    assert(!p51_ctrl_running && remote_callback == 0 && off_calls >= 2); // host watchdog
    assert(command(9, "STOP").find("OK,RF_OFF") != std::string::npos);
    assert(command(10, "RELEASE").find("OK,RELEASED") != std::string::npos);
    assert(!p51_ctrl_owned && RX_num == 8 && option == 0 && change_flag);
    std::puts("executed P51 control parser: PASS");
}
