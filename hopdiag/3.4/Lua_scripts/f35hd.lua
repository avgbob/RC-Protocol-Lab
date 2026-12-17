-- f35hd.lua : SAYZON F35 hop-order diagnostic, radio side (bench only, motors disconnected)
-- Telemetry script for black-and-white radios (Taranis Q X7, 128x64). Copy to /SCRIPTS/TELEMETRY/f35hd.lua and
-- select it on a telemetry screen of the model that uses the F35 diagnostic firmware.
-- Module -> radio: FrSky hub sensors AccX, AccY, AccZ (data) and Curr (record tag).
-- Radio -> module: GV7, GV8, GV9 (command, argument, sequence), mixed 100% onto CH14, CH15, CH16.
-- Results describe the RECEIVER's response to hop order, not the factory transmitter's traversal.

local GV_CMD, GV_ARG, GV_SEQ = 6, 7, 8
local SENS = { "AccX", "AccY", "AccZ", "Curr" }
local MODES = { "LIVE", "A REF", "B HYP", "C ALL6", "D TIMING", "E PHASE", "T TAG", "F FULL", "X TX/RX", "S SUPPR", "M TIMEMAP", "P PAYLOAD" }
local IDS = { "OWN", "92 r4 REF", "B1 r0 REF", "8E r0", "94 r1", "95 r2", "91 r3", "97 r4", "93 r0 c", "8F r1 c", "90 r2 c", "96 r3 c", "REFS 92+B1" }
local IDB = { 0, 0x92, 0xB1, 0x8E, 0x94, 0x95, 0x91, 0x97, 0x93, 0x8F, 0x90, 0x96, 0 }
local ORDS = { "ASC 0123", "0132", "TBL 0213", "0231", "0312", "DSC 0321" }
local STATES = { "IDLE", "BIND", "ACQUIRE", "SETTLE", "MEASURE", "GAP", "SCORE", "PAUSED", "DONE", "LIVE", "TAG", "RQ SETTLE", "RQ MEAS",
	"M BASELINE", "M ARMED", "M POST" }
local ERRS = { "", "THROTTLE NOT LOW", "BIND: CYCLE AIRCRAFT", "NO REPLIES", "TOO MANY TRIALS", "BAD CFG: ROUNDS/REFS", "INIT REFUSED" }
local ACTN = { [0] = "act ?", "NOT ACTIVE", "ACTIVE", "INIT: CONFIRM" }
local REASONS = { "ok", "OVR", "TXTO", "OBS", "SHARE", "ABORT", "MIGR" }
local CV = { "invalid", "SIG+", "SIG-", "EQUIV", "inconcl" }
local VT = { [0] = "-", "VALIDATED: REF ORDERS FAVOURED", "ORDER-GENERIC (NOT VALIDATED)", "NOT VALIDATED: NO DIFFERENCE",
	"NOT VALIDATED: INCONCLUSIVE", "INVALID: TOO FEW TRIALS", "FAVOURS PARITY RULE", "FAVOURS ROW RULE", "FAVOURS NEITHER",
	"INCONCLUSIVE", "INVALID: TOO FEW IDENTITIES", "DIFFERENCES FOUND", "ALL EQUIVALENT", "INCONCLUSIVE", "INVALID",
	"X: OFF-ANCHOR REPLIES", "X: NO OFF-ANCH REPLIES", "X: INCONCLUSIVE", "X: INVALID", "M: MATCHES FACTORY DIR", "M: CONTRADICTS FACTORY",
	"M: SAME DIR BOTH IDS", "M: NO NEIGHBOUR REPLIES", "M: INCONCLUSIVE", "M: INVALID", "M: ASC NEIGHBOUR", "M: DESC NEIGHBOUR",
	"S: FLIPS WITH FACTORY DIR", "S: SAME EFFECT", "S: NO EFFECT (+-3pp)", "S: INCONCLUSIVE", "S: INVALID" }
local PARTS = { [1] = "A", [2] = "B", [3] = "C", [4] = "D", [5] = "E", [8] = "X", [9] = "S", [10] = "M", [11] = "P" }
local TAGB = { "neutral", "P0 ALL", "neutral", "RESIDENT", "neutral", "NONRES 1", "neutral", "NONRES 2", "neutral", "NONRES 3", "neutral" }

local scale = nil                 -- multipliers sensor value -> raw word, found from the MAGIC record
local lastTag, lastRx = nil, 0
local st = { state = 0, mode = 1, ident = 1, order = 2, timing = 0, done = 0, total = 0, echo = 0, err = 0, rounds = 12,
	aux = 0, res = 0, modeA = 0, comp = 0, passes = 1, gap = 0, session = 0, live = 0, livech = 0, liveslot = 0 }
local cfg = { mode = 1, ident = 1, order = 2, timing = 0, rounds = 12, comp = 0, passes = 1, gap = 0, log = 0 }
local trials = {}                 -- ring of the last 48 trials, [idx] = { a, b, c } raw word triples
local tlist = {}                  -- idx order of the ring
local ord = {}                    -- ord[id][cond] = { n, mean, lock, out, mig }
local con = {}                    -- con[id][cid] = { v, n, mean, p, a, b, ci95, ci90 }
local verdicts = {}               -- [part] = { v, flags, mean, p, gmean, ci90, gp }
local lastPart = nil
local cells = {}                  -- [packed key] = { n, hit }   (modes X, M)
local acq = nil
local tagb = {}
local seq, pend, pendT = 0, nil, 0
local confirm = false             -- INIT confirmation screen shown
local initNext = false            -- motors-off confirmation sent; INIT request follows once echoed
local logf = nil

-- EdgeTX on 128x64 radios has no 'table' library: small helpers instead
local function shift(t) local v = t[1]; for i = 1, #t - 1 do t[i] = t[i + 1] end; t[#t] = nil; return v end
local function isort(t) for i = 2, #t do local v, j = t[i], i - 1; while j >= 1 and t[j] > v do t[j + 1] = t[j]; j = j - 1 end; t[j + 1] = v end end
local function bit(x, s, n) return math.floor(x / 2 ^ s) % (2 ^ n) end
local function s16(x) if x >= 32768 then return x - 65536 end return x end
local function s8(x) if x >= 128 then return x - 256 end return x end

local function setCmd(cmd, arg)
	seq = seq % 16 + 1
	model.setGlobalVariable(GV_CMD, 0, -1024 + 128 * cmd)
	model.setGlobalVariable(GV_ARG, 0, -1024 + 128 * arg)
	model.setGlobalVariable(GV_SEQ, 0, -1024 + 128 * seq)
	pend = { cmd, arg, seq }; pendT = getTime()
end

local function chk(t, s, w)
	local sum = t + s
	for i = 1, 3 do for k = 0, 3 do sum = sum + bit(w[i], 4 * k, 4) end end
	return sum % 16
end

local function logrec(t, w)
	if cfg.log == 1 then
		if not logf then logf = io.open("/LOGS/f35hd.csv", "a") end
		if logf then io.write(logf, getTime(), ",", t, ",", w[1], ",", w[2], ",", w[3], "\n") end
	end
end

local function handle(t, w)
	logrec(t, w)
	if t == 0 then
		st.state = bit(w[1], 0, 4); st.mode = bit(w[1], 4, 4); st.ident = bit(w[1], 8, 4); st.order = bit(w[1], 12, 3)
		st.timing = bit(w[1], 15, 1); st.done = w[2]; st.total = w[3]
	elseif t == 1 then
		st.echo = bit(w[1], 0, 5); st.err = bit(w[1], 5, 4); st.rounds = bit(w[1], 9, 5); st.aux = w[2]
		st.res = bit(w[3], 0, 4); st.modeA = bit(w[3], 4, 2); st.comp = bit(w[3], 6, 1); st.passes = bit(w[3], 7, 1) + 1
		st.gap = bit(w[3], 8, 2); st.session = bit(w[3], 10, 5)
		st.init = bit(w[1], 14, 1); st.act = bit(w[1], 15, 1) + 2 * bit(w[3], 15, 1)
		if pend and st.echo == pend[3] then pend = nil end
	elseif t >= 2 and t <= 4 then
		local idx = w[1]
		local r = trials[idx]
		if not r then
			r = { 0, 0, 0 }; trials[idx] = r; tlist[#tlist + 1] = idx
			if #tlist > 48 then trials[shift(tlist)] = nil end
		end
		r[t - 1] = (t == 2) and (w[2] * 65536 + w[3]) or (t == 3) and (w[2] * 65536 + w[3]) or (w[2] * 65536 + w[3])
	elseif t == 5 or t == 6 then
		local id, cid = bit(w[1], 0, 4), bit(w[1], 4, 4)
		con[id] = con[id] or {}
		local c = con[id][cid] or {}
		if t == 5 then c.v = bit(w[1], 8, 3); c.n = bit(w[1], 11, 5); c.mean = s16(w[2]); c.p = w[3]
		else c.a = bit(w[1], 8, 3); c.b = bit(w[1], 11, 3); c.ci95 = s16(w[2]); c.ci90 = s16(w[3]) end
		con[id][cid] = c
	elseif t == 7 then
		lastPart = bit(w[1], 0, 4)
		local o = verdicts[lastPart] or {}
		o.v = bit(w[1], 4, 5); o.flags = bit(w[1], 9, 7); o.mean = s16(w[2]); o.p = w[3]
		verdicts[lastPart] = o
	elseif t == 8 or t == 9 then
		local id, c = bit(w[1], 0, 4), bit(w[1], 4, 3)
		ord[id] = ord[id] or {}
		local o = ord[id][c] or {}
		if t == 8 then o.n = bit(w[1], 7, 6); o.mean = s16(w[2]); o.lock = s16(w[3]) else o.out = w[2]; o.mig = w[3] end
		ord[id][c] = o
	elseif t == 10 then
		tagb[#tagb + 1] = { b = bit(w[1], 0, 4), cyc = bit(w[1], 4, 5), ok = bit(w[1], 9, 1), succ = w[2], tgt = bit(w[3], 0, 8), anc = bit(w[3], 8, 7) }
		if #tagb > 24 then shift(tagb) end
	elseif t == 12 then
		local o = lastPart and verdicts[lastPart]
		if o then o.gmean = s16(w[1]); o.ci90 = s16(w[2]); o.gp = w[3] end
	elseif t == 13 then
		acq = { id = bit(w[1], 0, 4), w1 = w[1], cyc = w[2], lat = s16(w[3]) }
	elseif t == 14 then
		cells[w[1]] = { s16(w[2]), s16(w[3]) }
	elseif t == 11 then
		st.live = w[2]; st.livech = bit(w[3], 0, 7); st.liveslot = bit(w[3], 7, 6) * 16
	end
end

-- find the sensor scaling from the MAGIC record (12345, -12345, 4321, type 15)
local CAND = { 1, 10, 100, 1000 }
local function calibrate(v)
	local want = { 12345, -12345, 4321 }
	local sc = {}
	for i = 1, 3 do
		for _, s in ipairs(CAND) do if math.abs(v[i] * s - want[i]) < 0.5 then sc[i] = s end end
		if not sc[i] then return nil end
	end
	for _, s in ipairs(CAND) do
		local tag = math.floor(v[4] * s + 0.5)
		if math.abs(v[4] * s - tag) < 0.05 and tag >= 0 and bit(tag, 11, 4) == 15 then
			local w = { 12345, 65536 - 12345, 4321 }
			if chk(15, bit(tag, 0, 7), w) == bit(tag, 7, 4) then sc[4] = s; return sc end
		end
	end
	return nil
end

local function background()
	local v = {}
	for i = 1, 4 do
		local x = getValue(SENS[i])
		if type(x) ~= "number" then return end
		v[i] = x
	end
	if not scale then
		scale = calibrate(v)
		if not scale and (not pend) then setCmd(15, 0) end   -- ask for the MAGIC record
		if pend and getTime() - pendT > 200 then pend = nil end
		return
	end
	local tag = math.floor(v[4] * scale[4] + 0.5)
	if tag < 0 then tag = tag + 65536 end
	if tag ~= lastTag then
		lastTag = tag
		local w = {}
		for i = 1, 3 do
			local x = math.floor(v[i] * scale[i] + 0.5)
			if x < 0 then x = x + 65536 end
			w[i] = x
		end
		local t, c, s = bit(tag, 11, 4), bit(tag, 7, 4), bit(tag, 0, 7)
		if chk(t, s, w) == c then lastRx = getTime(); handle(t, w) end
	end
	if pend and getTime() - pendT > 300 then setCmd(pend[1], pend[2]) end   -- no echo within 3 s: resend
	if initNext and not pend then initNext = false; setCmd(16, 2) end      -- INIT request after the motors-off confirmation
end

-- ------------------------------------------------------------------------------------------- display
local page, cur, edit, scroll = 1, 1, false, 0
local SETUP = { "Mode", "Ident", "Order", "Timing", "Rounds", "Compl", "Passes", "Gap", "SD log", "START", "STOP", "RESET", "RETRY", "OWN ID", "CALIB",
	"INIT THR", "ACTIVE yes", "ACTIVE no" }
local function condName(mode, c)
	if mode == 1 or mode == 2 then return ({ "ASC", "DSC", "TBL" })[c + 1] or "?" end
	if mode == 3 or mode == 0 or mode == 7 then return ORDS[c + 1] or "?" end
	if mode == 8 then return (c >= 16 and "C" or "") .. "t" .. math.floor((c % 16) / 4) .. ">r" .. (c % 4) end
	if mode == 9 then return ({ "none", "allNA", "sup+1", "sup-1" })[c + 1] or "?" end
	if mode == 11 then return ({ "neutr", "const+", "altAll", "altAnc", "altNon" })[c + 1] or "?" end
	if mode == 4 then return c == 0 and "U3970" or "S3968/88" end
	if mode == 5 then return "rot" .. c end
	return "?"
end
local function val(i)
	if i == 1 then return MODES[cfg.mode + 1] elseif i == 2 then return IDS[cfg.ident + 1] elseif i == 3 then return ORDS[cfg.order + 1]
	elseif i == 4 then return cfg.timing == 0 and "U3970" or "S3968/88" elseif i == 5 then return tostring(cfg.rounds)
	elseif i == 6 then if cfg.mode == 10 then return cfg.comp == 1 and "isolated" or "continuous" end
		if cfg.mode == 0 then return cfg.comp == 1 and "neutral" or "sticks" end
		return cfg.comp == 1 and "yes" or "no" elseif i == 7 then return tostring(cfg.passes)
	elseif i == 8 then return ({ "off", "32ms", "64ms" })[cfg.gap + 1] elseif i == 9 then return cfg.log == 1 and "on" or "off" end
	return ""
end
local LIM = { { "mode", 0, 11, 1 }, { "ident", 0, 12, 2 }, { "order", 0, 5, 3 }, { "timing", 0, 1, 4 }, { "rounds", 2, 16, 5 },
	{ "comp", 0, 1, 6 }, { "passes", 1, 2, 7 }, { "gap", 0, 2, 8 }, { "log", 0, 1, nil } }
local ACT = { [10] = 9, [11] = 10, [12] = 11, [13] = 12, [14] = 14 }

local EV_NEXT = EVT_VIRTUAL_NEXT or EVT_ROT_RIGHT or EVT_PLUS_BREAK
local EV_PREV = EVT_VIRTUAL_PREV or EVT_ROT_LEFT or EVT_MINUS_BREAK
local EV_ENTER = EVT_VIRTUAL_ENTER or EVT_ENTER_BREAK
local EV_EXIT = EVT_VIRTUAL_EXIT or EVT_EXIT_BREAK

local function header(t)
	lcd.drawFilledRectangle(0, 0, 128, 8, 0)
	lcd.drawText(1, 0, t, SMLSIZE + INVERS)
	local age = (getTime() - lastRx) / 100
	lcd.drawText(80, 0, scale and (age < 3 and "LINK" or "NO LINK") or "CALIB..", SMLSIZE + INVERS)
	lcd.drawText(118, 0, tostring(page), SMLSIZE + INVERS)
end

local function drawSetup()
	header("HOPDIAG 3.1 SETUP")
	for k = 1, 7 do
		local i = k + scroll
		if i > #SETUP then break end
		local y = k * 8
		local f = SMLSIZE + ((i == cur) and INVERS or 0)
		lcd.drawText(1, y, (i == 6 and cfg.mode == 10) and "M var" or (i == 6 and cfg.mode == 0) and "Payload" or SETUP[i], f)
		if i <= 9 then lcd.drawText(48, y, val(i), SMLSIZE + ((i == cur and edit) and BLINK or 0)) end
	end
end

local function drawRun()
	header("RUN " .. (MODES[st.mode + 1] or "?"))
	lcd.drawText(1, 8, STATES[st.state + 1] or "?", SMLSIZE)
	lcd.drawText(50, 8, IDS[st.ident + 1] or "?", SMLSIZE)
	local b = IDB[st.ident + 1]
	if st.ident > 0 then
		local s = (8 + b) % 256
		lcd.drawText(1, 16, "row " .. (s % 5) .. "  parity:" .. (s % 2 == 1 and "DSC" or "ASC") .. "  row:" .. ((s % 5) < 2 and "DSC" or "ASC"), SMLSIZE)
	end
	lcd.drawText(1, 24, ORDS[st.order + 1] .. (st.timing == 1 and " S" or " U"), SMLSIZE)
	lcd.drawText(64, 24, st.done .. "/" .. st.total, SMLSIZE)
	if st.total > 0 then lcd.drawRectangle(1, 32, 126, 4); lcd.drawFilledRectangle(1, 32, math.floor(126 * st.done / st.total), 4) end
	if st.state == 1 then lcd.drawText(1, 40, "binding " .. string.format("%.1f", st.aux / 10) .. " s", SMLSIZE)
	else lcd.drawText(1, 40, "live " .. st.live / 10 .. "% ch" .. st.livech .. "  ref ch" .. st.aux, SMLSIZE) end
	if st.err > 0 then lcd.drawText(1, 48, ERRS[st.err + 1] or "ERR", SMLSIZE + INVERS)
	elseif acq then lcd.drawText(1, 48, "acq " .. string.sub(IDS[acq.id + 1], 1, 2) .. " cyc" .. acq.cyc .. (acq.lat >= 0 and (" lat" .. acq.lat) or ""), SMLSIZE) end
	lcd.drawText(1, 56, "cmd " .. st.echo .. (st.res == 1 and " ok" or " rej") .. (pend and " ..." or ""), SMLSIZE)
	lcd.drawText(64, 56, (st.init == 1) and "INIT OPEN" or (ACTN[st.act or 0] or "?"), SMLSIZE + ((st.init == 1) and BLINK or 0))
	if st.mode == 6 and #tagb > 0 then
		local t = tagb[#tagb]
		lcd.drawText(64, 48, TAGB[t.b + 1] .. (t.ok == 1 and "" or " INV"), SMLSIZE)
	end
end

local function drawTrials()
	header("TRIALS (newest first)")
	for k = 1, 7 do
		local idx = tlist[#tlist - k + 1 - scroll]
		if not idx then break end
		local r = trials[idx]
		local a2, a3 = math.floor(r[1] / 65536), r[1] % 65536
		local id, c, rd, valid = bit(a2, 0, 4), bit(a2, 4, 3), bit(a2, 7, 5), bit(a2, 13, 1)
		local succ, reason = bit(a3, 0, 10), bit(a3, 10, 3)
		local c3 = r[3] % 65536
		lcd.drawText(1, k * 8, idx .. " " .. string.sub(IDS[id + 1], 1, 2) .. " " .. condName(st.mode, c) .. " r" .. rd .. " " ..
			string.format("%.1f", succ / 10) .. " c" .. bit(c3, 0, 7) .. " " .. (valid == 1 and "" or (REASONS[reason + 1] or "?")), SMLSIZE)
	end
end

local function idsWithData(tbl)
	local l = {}
	for id = 0, 11 do if tbl[id] then l[#l + 1] = id end end
	return l
end

local function drawOrders()
	header("PER CANDIDATE")
	local l = idsWithData(ord)
	if #l == 0 then lcd.drawText(1, 16, "no results yet", SMLSIZE); return end
	local id = l[(scroll % #l) + 1]
	lcd.drawText(1, 8, IDS[id + 1] .. "  n succ lock out mig", SMLSIZE)
	local y = 16
	for c = 0, 5 do
		local o = ord[id][c]
		if o and o.n then
			lcd.drawText(1, y, condName(st.mode, c), SMLSIZE)
			lcd.drawText(44, y, o.n .. " " .. string.format("%.1f", (o.mean or 0) / 10) .. " " .. (o.lock or 0) .. " " .. (o.out or 0) .. " " .. (o.mig or 0), SMLSIZE)
			y = y + 8
		end
	end
end

local function drawResult()
	header("RESULT (receiver resp.)")
	local y = 8
	for _, part in ipairs({ 1, 2, 3, 4, 5, 8, 9, 10 }) do
		local o = verdicts[part]
		if o and y <= 40 then
			lcd.drawText(1, y, PARTS[part] .. " " .. (VT[o.v] or "?"), SMLSIZE); y = y + 8
			local f = o.flags
			local extra = ""
			if part == 2 then extra = " A:" .. ({ "-", "Y", "N" })[bit(f, 1, 2) + 1] .. (bit(f, 3, 1) == 1 and " CTLFAIL" or "") end
			if (part == 1 or part == 2) and bit(f, 0, 1) == 1 then extra = extra .. " GEN" end
			if part == 8 then extra = (bit(f, 0, 1) == 1 and " retune ok(>=-10pp)" or " retune ?") .. (bit(f, 1, 1) == 1 and " DEFICIT" or "")
			elseif part == 10 then extra = " z=" .. string.format("%.2f", s16(o.p) / 100)
			else extra = string.format(" p=%.3f", o.p / 10000) .. extra end
			lcd.drawText(1, y, string.format("%+.1f", o.mean / 10) .. (o.ci90 and string.format("+-%.1f", o.ci90 / 10) or "") .. extra, SMLSIZE); y = y + 8
		end
	end
	if y == 8 then lcd.drawText(1, 8, "no verdict yet", SMLSIZE); y = 16 end
	local l = idsWithData(con)
	for k = 1 + scroll, #l do
		local id = l[k]
		for cid = 0, 3 do
			local c = con[id][cid]
			if c and c.v and y <= 56 then
				local nm = (c.a and c.b) and (condName(st.mode, c.a) .. "-" .. condName(st.mode, c.b)) or ("c" .. cid)
				lcd.drawText(1, y, string.sub(IDS[id + 1], 1, 2) .. " " .. nm .. " " .. string.format("%+.1f", c.mean / 10) .. " " .. CV[c.v + 1], SMLSIZE)
				y = y + 8
			end
		end
	end
	lcd.drawText(1, 56, "not factory proof", SMLSIZE)
end

local function drawCells()
	header("CELLS X/M (rel. anchor)")
	local keys = {}
	for k, _ in pairs(cells) do keys[#keys + 1] = k end
	isort(keys)
	if #keys == 0 then lcd.drawText(1, 16, "no cells yet", SMLSIZE); return end
	for k = 1, 7 do
		local key = keys[k + scroll * 7]
		if not key then break end
		local c = cells[key]
		local id, kind, a, b = bit(key, 0, 4), bit(key, 4, 2), bit(key, 6, 3), bit(key, 9, 3)
		local nm = (kind == 0 or kind == 3) and ((kind == 3 and "C" or "") .. "t" .. a .. ">r" .. b) or ((kind == 1 and "k" or "Gk") .. (a + 1) .. " c" .. b)
		lcd.drawText(1, k * 8, string.sub(IDS[id + 1], 1, 2) .. " " .. nm .. " " .. c[2] .. "/" .. c[1] ..
			(c[1] > 0 and string.format(" %.0f%%", 100 * c[2] / c[1]) or ""), SMLSIZE)
	end
end

local function drawConfirm()
	header("INIT THROTTLE WINDOW")
	lcd.drawText(1, 10, "MOTORS PHYSICALLY", BOLD)
	lcd.drawText(1, 20, "DISCONNECTED? PROPS OFF?", BOLD)
	lcd.drawText(1, 32, "ENTER = yes, open 15 s window", SMLSIZE)
	lcd.drawText(1, 40, "throttle capped at 20 %", SMLSIZE)
	lcd.drawText(1, 48, "small step, back to minimum", SMLSIZE)
	lcd.drawText(1, 56, "EXIT = cancel", SMLSIZE)
end

local function run(event)
	lcd.clear()
	if confirm then
		if event == EV_ENTER then confirm = false; setCmd(16, 1); initNext = true
		elseif event == EV_EXIT then confirm = false end
		if confirm then drawConfirm(); return 0 end
	end
	if event == EV_EXIT and edit then edit = false
	elseif page == 1 then
		if edit then
			local L = LIM[cur]
			if event == EV_NEXT then cfg[L[1]] = math.min(L[3], cfg[L[1]] + 1)
			elseif event == EV_PREV then cfg[L[1]] = math.max(L[2], cfg[L[1]] - 1)
			elseif event == EV_ENTER then edit = false; if L[4] then setCmd(L[4], cfg[L[1]]) end end
		else
			if event == EV_NEXT then
				if cur < #SETUP then cur = cur + 1 else page = 2; cur = 1; scroll = 0 end
			elseif event == EV_PREV then
				if cur > 1 then cur = cur - 1 else page = 6; scroll = 0 end
			elseif event == EV_ENTER then
				if cur <= 9 then edit = true
				elseif cur == 15 then scale = nil; setCmd(15, 0)
				elseif cur == 16 then confirm = true
				elseif cur == 17 then setCmd(16, 3)
				elseif cur == 18 then setCmd(16, 4)
				elseif ACT[cur] then setCmd(ACT[cur], 0) end
			end
			if cur - scroll > 7 then scroll = cur - 7 elseif cur <= scroll then scroll = cur - 1 end
		end
	else
		if event == EV_NEXT then page = page % 6 + 1; scroll = 0; if page == 1 then cur = 1 end
		elseif event == EV_PREV then page = page - 1; scroll = 0; if page == 1 then cur = #SETUP; scroll = #SETUP - 7 end
		elseif event == EV_ENTER then scroll = scroll + 1 end
	end
	if page == 1 then drawSetup() elseif page == 2 then drawRun() elseif page == 3 then drawTrials()
	elseif page == 4 then drawOrders() elseif page == 5 then drawResult() else drawCells() end
	return 0
end

return { run = run, background = background }
