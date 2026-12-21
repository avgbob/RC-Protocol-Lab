// TIMER2 CC1IF semantics probe for STM32F103 (Arduino STM32 / libmaple core 1.3.1, the MULTI core).
// NOT BUILT, NOT RUN. No radio code: it only touches TIMER2, DWT and USB serial. Operator use only; any STM32F103
// board (a Blue Pill is enough) answers the silicon question without the RF module.
// Prints one CSV line per trial: test,param,flag_seen,cnt_at_event,ccr1
// T1  write CCR1 equal to the current CNT: is CC1IF set without a counter transition?        (EDGE: 0, LEVEL: 1)
// T2  clear CC1IF while CNT still equals CCR1: is it set again within the same tick?          (EDGE: 0, LEVEL: 1)
// T3  R2's order (write CCR1, then clear SR) with the match placed d CPU cycles after the write: is the compare lost?
//     (EDGE predicts a loss for d in the window between the CCR1 store and the SR store; LEVEL predicts none)
#include <Arduino.h>
#define DWT_CTRL   (*(volatile uint32_t*)0xE0001000)
#define DWT_CYCCNT (*(volatile uint32_t*)0xE0001004)
#define DEMCR      (*(volatile uint32_t*)0xE000EDFC)
static timer_dev *T = TIMER2;
static inline uint16_t cnt() { return T->regs.gen->CNT; }
static void wait_tick_start() { uint16_t c = cnt(); while(cnt() == c); }       // at a fresh tick boundary
static void spin(uint32_t cycles) { uint32_t s = DWT_CYCCNT; while(DWT_CYCCNT - s < cycles); }
void setup()
{	Serial.begin(115200); while(!Serial) ;
	DEMCR |= 1 << 24; DWT_CYCCNT = 0; DWT_CTRL |= 1;
	T->regs.gen->PSC = 35; T->regs.gen->ARR = 0xFFFF; T->regs.gen->CCMR1 = 0; T->regs.gen->EGR = 1; T->regs.gen->CR1 = 1;
	Serial.println("test,param,flag_seen,cnt_at_event,ccr1");
	for(int k = 0; k < 200; k++)                      // T1
	{	noInterrupts(); wait_tick_start(); spin(k % 36); uint16_t c = cnt(); T->regs.gen->CCR1 = c; T->regs.gen->SR = ~2u;
		T->regs.gen->CCR1 = c; spin(10); uint32_t f = T->regs.gen->SR & 2; uint16_t c2 = cnt(); interrupts();
		Serial.print("T1,"); Serial.print(k % 36); Serial.print(','); Serial.print(f ? 1 : 0); Serial.print(','); Serial.print(c2 == c ? 0 : 1); Serial.print(','); Serial.println(c); }
	for(int k = 0; k < 200; k++)                      // T2
	{	noInterrupts(); uint16_t c = cnt() + 3; T->regs.gen->CCR1 = c; T->regs.gen->SR = ~2u;
		while(!(T->regs.gen->SR & 2)); spin(k % 30); T->regs.gen->SR = ~2u; spin(2); uint32_t f = T->regs.gen->SR & 2; uint16_t c2 = cnt(); interrupts();
		Serial.print("T2,"); Serial.print(k % 30); Serial.print(','); Serial.print(f ? 1 : 0); Serial.print(','); Serial.print((uint16_t)(c2 - c)); Serial.print(','); Serial.println(c); }
	for(int d = 0; d < 80; d++)                       // T3: as loop(): CCR1 store, SR clear, then wait for the flag
	{	noInterrupts(); wait_tick_start(); uint16_t c = cnt() + 1; spin(36 - (d % 36));   // the match occurs ~d cycles later
		T->regs.gen->CCR1 = c; spin(d / 36); T->regs.gen->SR = 0x1E5D; uint16_t diff = T->regs.gen->CCR1 - cnt();
		uint32_t s = DWT_CYCCNT; uint32_t lost = 0;
		while(!(T->regs.gen->SR & 2)) { if(DWT_CYCCNT - s > 72u * 2000u) { lost = 1; break; } }   // 2 ms >> one tick
		interrupts();
		Serial.print("T3,"); Serial.print(d); Serial.print(','); Serial.print(lost ? 0 : 1); Serial.print(','); Serial.print(diff); Serial.print(','); Serial.println(c); }
	Serial.println("END");
}
void loop() {}
