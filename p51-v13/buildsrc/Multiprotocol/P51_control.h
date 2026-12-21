// Bench-only optional P51 USB control. Normal EdgeTX behavior is unchanged until ENTER.
// Reuses HOPDIAG's <host-seq> COMMAND*XOR framing and Z/J response forms.
#if defined(P51_DIAG_USB) && defined(P51_CONTROL_USB)
extern "C" uint32 usb_cdcacm_rx(uint8* buf, uint32 len);
extern "C" uint32 usb_cdcacm_data_available(void);
extern bool p51_ctrl_owned, p51_ctrl_running, p51_ctrl_authorized, p51_ctrl_start_requested;
extern uint8_t p51_ctrl_rx, p51_ctrl_option, p51_ctrl_edge_rx, p51_ctrl_edge_option;
static uint32_t p51_ctrl_last_ms, p51_ctrl_end_ms, p51_ctrl_auth_ms;
static char p51_ctrl_input[64], p51_ctrl_output[176], p51_ctrl_last[176];
static uint8_t p51_ctrl_input_len, p51_ctrl_output_len, p51_ctrl_output_pos;
static bool p51_ctrl_input_over;
static uint16_t p51_ctrl_last_seq;
static bool p51_ctrl_have_last;

static void p51_ctrl_rf_off()
{
	remote_callback = 0;
	XN297_SetTxRxMode(TXRX_OFF);
	BIND_DONE;
	CHANGE_PROTOCOL_FLAG_off;
	p51_ctrl_running = false;
	p51_ctrl_start_requested = false;
}

static void p51_ctrl_reply(uint16_t seq, bool ok, const char *detail)
{
	char body[170];
	snprintf(body, sizeof body, "Z,0,%u,%s,%s", (unsigned)seq, ok ? "OK" : "ERR", detail);
	uint8_t xorbyte = 0;
	for(const char *p = body; *p; ++p) xorbyte ^= (uint8_t)*p;
	snprintf(p51_ctrl_output, sizeof p51_ctrl_output, "%s*%02X\n", body, xorbyte);
	p51_ctrl_output_len = strlen(p51_ctrl_output);
	p51_ctrl_output_pos = 0;
	if(seq) { p51_ctrl_last_seq = seq; p51_ctrl_have_last = true; strcpy(p51_ctrl_last, p51_ctrl_output); }
}

static bool p51_ctrl_num(const char *s, uint16_t maxval, uint16_t &out)
{
	if(!s || !*s) return false;
	uint32_t n = 0;
	for(; *s; ++s)
	{
		if(*s < '0' || *s > '9') return false;
		const uint8_t digit = *s - '0';
		if(n > ((uint32_t)maxval - digit) / 10) return false;
		n = n * 10 + digit;
	}
	out = n; return true;
}

static void p51_ctrl_line(char *line)
{
	char *star = strrchr(line, '*');
	if(!star || strlen(star) != 3) { p51_ctrl_reply(0, false, "FRAMING"); return; }
	uint8_t got = 0;
	for(char *p = line; p < star; ++p) got ^= (uint8_t)*p;
	char *end = 0; const unsigned long want = strtoul(star + 1, &end, 16);
	if(*end || want != got) { p51_ctrl_reply(0, false, "CHECKSUM"); return; }
	*star = 0;
	char *seqtext = strtok(line, " ");
	char *verb = strtok(0, " ");
	char *arg = strtok(0, " ");
	char *extra = strtok(0, " ");
	uint16_t seq = 0, value = 0;
	if(!p51_ctrl_num(seqtext, 65535, seq) || !seq || !verb)
	{ p51_ctrl_reply(0, false, "SYNTAX"); return; }
	if(extra && strcmp(verb, "SET")) { p51_ctrl_reply(seq, false, "SYNTAX"); return; }
	if(arg && strcmp(verb, "SET") && strcmp(verb, "RUN")) { p51_ctrl_reply(seq, false, "SYNTAX"); return; }
	if(p51_ctrl_have_last && seq == p51_ctrl_last_seq)
	{ strcpy(p51_ctrl_output, p51_ctrl_last); p51_ctrl_output_len = strlen(p51_ctrl_output); p51_ctrl_output_pos = 0; return; }
	if(!strcmp(verb, "PING"))
	{ if(p51_ctrl_owned) p51_ctrl_last_ms = millis(); p51_ctrl_reply(seq, true, "P51_CTRL_1"); return; }
	if(!strcmp(verb, "STATUS"))
	{
		char detail[110];
		snprintf(detail, sizeof detail, "mode=%u,edge_rx=%u,edge_opt=%u,rx=%u,opt=%u,run=%u,auth=%u",
			p51_ctrl_owned ? 1 : 0, p51_ctrl_owned ? p51_ctrl_edge_rx : RX_num,
			p51_ctrl_owned ? p51_ctrl_edge_option : option,
			p51_ctrl_owned ? p51_ctrl_rx : RX_num, p51_ctrl_owned ? p51_ctrl_option : option,
			p51_ctrl_running ? 1 : 0, p51_ctrl_authorized ? 1 : 0);
		p51_ctrl_reply(seq, true, detail); return;
	}
	if(!strcmp(verb, "ENTER") && !arg)
	{
		if(protocol != PROTO_SGF22 || sub_protocol != SGF22_F35) { p51_ctrl_reply(seq, false, "P51_ONLY"); return; }
		p51_ctrl_edge_rx = RX_num; p51_ctrl_edge_option = option;
		p51_ctrl_rx = RX_num < 10 ? RX_num : 0; p51_ctrl_option = option == 1 ? 1 : 0;
		p51_ctrl_owned = true; p51_ctrl_authorized = false; p51_ctrl_last_ms = millis();
		p51_ctrl_rf_off(); p51_ctrl_reply(seq, true, "ENTERED_RF_OFF"); return;
	}
	if(!p51_ctrl_owned) { p51_ctrl_reply(seq, false, "NOT_CONTROLLED"); return; }
	p51_ctrl_last_ms = millis();
	if(!strcmp(verb, "STOP") && !arg)
	{ p51_ctrl_rf_off(); p51_ctrl_authorized = false; p51_ctrl_reply(seq, true, "RF_OFF"); return; }
	if(!strcmp(verb, "RELEASE") && !arg)
	{
		p51_ctrl_rf_off(); p51_ctrl_owned = false; p51_ctrl_authorized = false;
		RX_num = p51_ctrl_edge_rx; option = p51_ctrl_edge_option;
		CHANGE_PROTOCOL_FLAG_on; p51_ctrl_reply(seq, true, "RELEASED"); return;
	}
	if(!strcmp(verb, "RESET") && !arg)
	{ p51_ctrl_rf_off(); p51_ctrl_authorized = false; p51_ctrl_reply(seq, true, "RESET_RF_OFF"); return; }
	if(!strcmp(verb, "SET") && arg)
	{
		char *number = extra;
		if(!number || strtok(0, " ") || p51_ctrl_running) { p51_ctrl_reply(seq, false, "SET_BUSY_OR_SYNTAX"); return; }
		if(!strcmp(arg, "RX") && p51_ctrl_num(number, 9, value)) p51_ctrl_rx = value;
		else if(!strcmp(arg, "OPT") && p51_ctrl_num(number, 1, value)) p51_ctrl_option = value;
		else { p51_ctrl_reply(seq, false, "SET_RANGE"); return; }
		RX_num = p51_ctrl_rx; option = p51_ctrl_option;
		p51_ctrl_reply(seq, true, "SET_APPLIED_RF_OFF"); return;
	}
	if(!strcmp(verb, "AUTHORIZE") && !arg)
	{ p51_ctrl_authorized = true; p51_ctrl_auth_ms = millis(); p51_ctrl_reply(seq, true, "ONE_RUN_30S"); return; }
	if(!strcmp(verb, "RUN") && p51_ctrl_num(arg, 60, value) && value >= 1 && !p51_ctrl_running &&
		p51_ctrl_authorized && (uint32_t)(millis() - p51_ctrl_auth_ms) < 30000)
	{
		p51_ctrl_authorized = false; p51_ctrl_running = true;
		p51_ctrl_end_ms = millis() + (uint32_t)value * 1000;
		RX_num = p51_ctrl_rx; option = p51_ctrl_option;
		WAIT_BIND_off; BIND_IN_PROGRESS; CHANGE_PROTOCOL_FLAG_on;
		p51_ctrl_start_requested = true;
		p51_ctrl_reply(seq, true, "BIND_REQUESTED"); return;
	}
	p51_ctrl_reply(seq, false, "REFUSED");
}

// One bounded input chunk and one nonblocking output chunk per scheduler service call.
// A partial diagnostic P line is completed before any Z response starts; while Z is pending no P line starts.
static bool p51_ctrl_service()
{
	if(p51_ctrl_owned && (!Serial || (uint32_t)(millis() - p51_ctrl_last_ms) > 2000 ||
		(p51_ctrl_running && (int32_t)(millis() - p51_ctrl_end_ms) >= 0)))
	{ p51_ctrl_rf_off(); p51_ctrl_authorized = false; }
	if(!Serial) return false;
	if(p51_ctrl_output_len)
	{
		if(p51_line_len) return false;
		const uint8_t remaining = p51_ctrl_output_len - p51_ctrl_output_pos;
		const uint8_t n = remaining > 64 ? 64 : remaining;
		const uint32_t sent = usb_cdcacm_tx((const uint8_t*)p51_ctrl_output + p51_ctrl_output_pos, n);
		p51_ctrl_output_pos += sent > n ? n : sent;
		if(p51_ctrl_output_pos == p51_ctrl_output_len) p51_ctrl_output_len = p51_ctrl_output_pos = 0;
		return true;
	}
	uint8_t read = 0;
	while(read < 64 && usb_cdcacm_data_available())
	{
		uint8_t ch; usb_cdcacm_rx(&ch, 1); ++read;
		if(ch == '\n')
		{
			if(p51_ctrl_input_over) p51_ctrl_reply(0, false, "LINE_TOO_LONG");
			else if(p51_ctrl_input_len) { p51_ctrl_input[p51_ctrl_input_len] = 0; p51_ctrl_line(p51_ctrl_input); }
			p51_ctrl_input_len = 0; p51_ctrl_input_over = false; break;
		}
		if(!p51_ctrl_input_over && ch >= 32 && ch <= 126 && p51_ctrl_input_len < sizeof p51_ctrl_input - 1)
			p51_ctrl_input[p51_ctrl_input_len++] = (char)ch;
		else p51_ctrl_input_over = true;
	}
	return p51_ctrl_output_len != 0;
}
#endif
