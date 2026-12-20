#include <cstdint>
#include <deque>
#include <vector>
#include <cassert>
using std::uint8_t; using std::uint32_t;
struct Port { std::deque<int> in; std::vector<unsigned char> out; int baud=0; void begin(int b,int){baud=b;} bool available(){return !in.empty();} int read(){int x=in.front(); in.pop_front();return x;} void write(const uint8_t *p,size_t n){out.insert(out.end(),p,p+n);} } Serial2,Serial3;
struct Reg {int CR1=0;} us2,us3; Reg* USART2_BASE=&us2; Reg* USART3_BASE=&us3;
#define SERIAL_8N1 1
#define SERIAL_8E2 2
#define USART_CR1_TE 8
#define USART_CR1_RE 4
#define USART_CR1_RXNEIE 2
#define TX_INV_pin 1
#define RX_INV_pin 2
#define HIGH 1
#define LOW 0
int tick=0,reset_count=0,idle_count=0;
unsigned long millis(){return tick;}
unsigned long micros(){return tick*1000;}
void digitalWrite(int,int){}
void hdrx_init(){idle_count++;}
void nvic_sys_reset(){reset_count++;throw 1;}
#define MM_VER_MAJOR 0          /* = HDRX_VERSION 0.3.0 */
#define MM_VER_MINOR 3
#define MM_VER_REV   0
#define MM_VER_PATCH 0
#define BOOT_WAIT_30_IDLE 0
#define BOOT_WAIT_30_DATA 1
#define BOOT_WAIT_20      2
#define BOOT_READY        3
static uint8_t BootTimer, BootState, NotBootChecking, BootCount;
static uint8_t mm_rx[36], mm_idx;
static uint32_t mm_last_byte_us, mm_last_frame_ms, mm_last_status_ms;
static uint8_t mm_protocol, mm_inv = 1;

/* Mprotocol_serial_init (STM32): boot=1 -> 57600 8N1 for the bootloader check; boot=0 -> 100000 8E2, the radio's
 * frames. USART2 transmit stays disabled (MULTI never drives PA2); USART3 is transmit-only (telemetry, PB10). */
static void mm_serial_init(uint8_t boot)
{
	if (boot) Serial2.begin(57600, SERIAL_8N1);
	else      Serial2.begin(100000, SERIAL_8E2);
	USART2_BASE->CR1 &= ~USART_CR1_TE;
	Serial3.begin(100000, SERIAL_8E2);
	USART3_BASE->CR1 &= ~(USART_CR1_RE | USART_CR1_RXNEIE);
}

/* pollBoot() of Multiprotocol.ino, unchanged in logic: the radio's 0x30 0x20 with no other traffic resets into the
 * bootloader; more than 4 bytes in a burst is normal radio traffic and ends the check for this power cycle. */
static void mm_poll_boot(void)
{
	uint8_t lState = BootState;
	uint8_t millisTime = (uint8_t)millis();
	if (Serial2.available()) {
		uint8_t rxchar = (uint8_t)Serial2.read();
		BootCount += 1;
		if (lState == BOOT_WAIT_30_IDLE || lState == BOOT_WAIT_30_DATA) {
			if (lState == BOOT_WAIT_30_IDLE) BootTimer = millisTime;
			lState = rxchar == 0x30 ? BOOT_WAIT_20 : BOOT_WAIT_30_DATA;
		} else if (lState == BOOT_WAIT_20 && rxchar == 0x20) lState = BOOT_READY;
	} else if (lState != BOOT_WAIT_30_IDLE) {
		uint8_t time = millisTime - BootTimer;
		if (time > 5) {
			if (BootCount > 4) {                    /* run normally */
				NotBootChecking = 0xFF;
				mm_serial_init(0);
			} else if (lState == BOOT_READY) {
				hdrx_init();                        /* radio chips to idle before the reset (receive-only anyway) */
				nvic_sys_reset();
				while (1) ;
			} else {
				lState = BOOT_WAIT_30_IDLE;
				BootCount = 0;
			}
		}
	}
	BootState = lState;
}

/* the radio's frames (header 0x54..0x57, 26..36 bytes, then a pause): input present, protocol number and the
 * telemetry polarity request (byte 26 bit 3, INVERT_TELEMETRY_TX in MULTI). Nothing else is used. */
static void mm_frame(uint8_t n)
{
	mm_last_frame_ms = millis();
	mm_protocol = (uint8_t)((mm_rx[1] & 0x1F) + ((mm_rx[0] & 1) ? 0 : 32));
	if (n > 26) {
		mm_protocol |= mm_rx[26] & 0xC0;
		uint8_t inv = (mm_rx[26] & 0x08) ? 1 : 0;
		if (inv != mm_inv) {
			mm_inv = inv;
			digitalWrite(TX_INV_pin, inv ? HIGH : LOW);
			digitalWrite(RX_INV_pin, inv ? HIGH : LOW);
		}
	}
}

static void mm_poll_frames(void)
{
	uint32_t now = micros();
	if (mm_idx && !Serial2.available() && now - mm_last_byte_us > 500) {   /* pause with nothing pending: frame ended */
		if (mm_idx >= 26) mm_frame(mm_idx);
		mm_idx = 0;
	}
	while (Serial2.available()) {
		uint8_t b = (uint8_t)Serial2.read();
		mm_last_byte_us = micros();
		if (!mm_idx && (b & 0xFC) != 0x54) continue;
		if (mm_idx < sizeof mm_rx) mm_rx[mm_idx++] = b;
	}
}

/* multi_send_status() of Telemetry.ino for a firmware with no protocol list: flags = input signal + serial mode,
 * never "valid protocol"; version; no channel order (0); next/prev/name/sub-protocol empty. */
static void mm_status(void)
{
	uint8_t f[28] = { 'M', 'P', 0x01, 24 };
	uint8_t flags = 0x02;                               /* serial mode */
	if (millis() - mm_last_frame_ms < 1000) flags |= 0x01;   /* input signal */
	f[4] = flags; f[5] = MM_VER_MAJOR; f[6] = MM_VER_MINOR; f[7] = MM_VER_REV; f[8] = MM_VER_PATCH;
	Serial3.write(f, sizeof f);
}

static void mm_poll(void)
{
	if (!NotBootChecking) { mm_poll_boot(); return; }
	mm_poll_frames();
	uint32_t ms = millis();
	if (mm_protocol && ms - mm_last_frame_ms < 1000 && ms - mm_last_status_ms > 500) {   /* MULTI_TIME */
		mm_last_status_ms = ms;
		mm_status();
	}
}


int main(){
 mm_serial_init(1); assert(Serial2.baud==57600);
 Serial2.in={0x30,0x20}; mm_poll_boot();mm_poll_boot();tick=7;
 try {mm_poll_boot();} catch(int) {}
 assert(reset_count==1 && idle_count==1);
 BootTimer=BootState=NotBootChecking=BootCount=0;tick=10;Serial2.in={0x54,1,2,3,4};
 for(int i=0;i<5;i++)mm_poll_boot();tick=17;mm_poll_boot();
 assert(reset_count==1 && NotBootChecking && Serial2.baud==100000);
 mm_last_frame_ms=tick;mm_protocol=7;mm_status();assert(Serial3.out.size()==28);
 assert(Serial3.out[0]=='M' && Serial3.out[1]=='P' && Serial3.out[2]==1 && Serial3.out[3]==24);
 assert(Serial3.out[4]==3 && (Serial3.out[4]&4)==0);
 assert(Serial3.out[5]==0 && Serial3.out[6]==3 && Serial3.out[7]==0 && Serial3.out[8]==0);
 return 0;
}
