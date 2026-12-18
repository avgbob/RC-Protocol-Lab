// Deterministic stick, switch and three-position script shared by both harnesses (callback index k).
// Uses the harness's Channel_data[16] (MULTI-Module 0..2047 scale, AETR order) and Channel_AUX (CH5..CH12 switches).
#pragma once
static void sticks(uint32_t k)
{	for(int c = 0; c < 16; c++) Channel_data[c] = 1024;
	Channel_data[0] = 204 + (k * 7) % 1640;  Channel_data[1] = 1844 - (k * 11) % 1640;     // AIL, ELE
	Channel_data[2] = 204 + (k * 3) % 1640;  Channel_data[3] = 204 + (k * 13) % 1640;      // THR (full range), RUD
	const uint32_t p = (k / 97) % 3; Channel_data[4] = p == 0 ? 204 : p == 1 ? 1024 : 1844; // CH5 three positions
	Channel_data[5] = (k / 61) % 3 == 0 ? 300 : 1024;                                     // CH6 low / mid
	Channel_data[12] = (k / 53) & 1 ? 1500 : 600;                                          // CH13 switch
	Channel_AUX = (uint8_t)(((k / 37) * 0x5D) ^ ((k / 211) * 0x22));                       // all 8 switch bits move
	if(k < 2000) Channel_AUX &= ~0x02;                                                    // keep CH6 (F35 seq flag) off early
}
