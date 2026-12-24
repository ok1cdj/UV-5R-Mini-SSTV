// The whole radio app on the PC, with the system it calls stubbed: the wire writes blocks of 32 samples into the app's ring, the tick
// runs every 10 ms, and a controller and a phone made here talk to its GATT server. app_host.py builds and runs it and looks at what
// comes out. Any call that keys the transmitter would not link: there is no stub for one.
//   app_host SCENARIO [SAMPLES] [FRAMES OUT] [DISPLAY OUT]
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define malloc APP_Malloc                // as src/module/modules.def
#define free APP_Free
#include "../sstv/sstv.c"
#undef malloc
#undef free
#include "../sstv/sstv_ble.c"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL line %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); fails++; } } while (0)

/* ------------------------------------------------------------------ the system */
static uint64_t now;                     // in samples
static uint32_t slow;                    // raw counts every look at the clock costs
static uint16_t reg2b = 0x0011;
static uint32_t listens_on, allocs, saves, delays;
static unsigned deaf;                   // samples without a signal after tuning: 10 ms
static bool probing, claimed, streaming, hash_claimed;
static int16_t *ring_p;
static uint32_t ring_n, ring_w;
static uint8_t stored[256];
static uint32_t stored_n;
static InputEdge_t edge[8];
static uint8_t edges_n;
static bool lit = true;
static uint16_t lcd[128][128];
static char text_at[128][22];
static unsigned wx, wy, ww, wh, wi;
static uint8_t scratch[SCRATCH_LEN];
Vfo_t gVfo;
BtRaw_t gBtRaw;

uint32_t SYSTEM_Raw(void) { static uint32_t extra; extra += slow; return (uint32_t)(now * 125u / 8u) + extra; }
uint32_t SYSTEM_TicksPerSec(void) { return 375000u; }
uint32_t SYSTEM_Ms(void) { return (uint32_t)(now / 24u); }
void SYSTEM_DelayMs(uint32_t ms) { delays += ms; }
void SYSTEM_WatchdogClear(void) {}
static bool small;                      // no room to keep a picture
void *APP_Malloc(size_t n) { if (small && n > 16000u) return 0; allocs++; return malloc(n); }
void APP_Free(void *p) { allocs--; free(p); }
uint8_t *SCRATCH_Get(uint32_t *len) { *len = sizeof scratch; return scratch; }
uint16_t THEME_DrawColor(unsigned role) { return (uint16_t)(role + 1u); }
char *APPS_PutInt(char *b, int v) { return b + sprintf(b, "%d", v); }
char *APPS_FormatMhz(char *b, uint32_t f) { return b + sprintf(b, "%u.%03u", f / 100000u, f / 100u % 1000u); }
#ifndef SIM                              // sim.c draws text
void UI_TitleBar(const char *t, const char *r) { (void)t; (void)r; }
uint8_t UI_PrintPadded(const char *s, uint8_t x, uint8_t y, uint16_t fg, uint16_t bg, uint8_t w) { (void)x; (void)fg; (void)bg; snprintf(text_at[y], 22, "%.*s", w, s); return 0; }
uint8_t UI_PrintString(const char *s, uint8_t x, uint8_t y, uint16_t fg, uint16_t bg, uint8_t k) { (void)s; (void)x; (void)y; (void)fg; (void)bg; (void)k; return 0; }
#endif
void ST7735S_FillRect(uint8_t x, uint8_t y, uint8_t w, uint8_t h, uint16_t c)
{
	CHECK(x + w <= 128 && y + h <= 128, "a rectangle outside the display");
	for (unsigned r = y; r < y + h && r < 128u; r++)
		for (unsigned i = x; i < x + w && i < 128u; i++)
			lcd[r][i] = c;
}
void ST7735S_SetWindow(uint8_t x, uint8_t y, uint8_t w, uint8_t h) { wx = x; wy = y; ww = w; wh = h; wi = 0; CHECK(y >= TOP && y + h <= TOP + 99 && x + w <= 128, "row %d", y); }
void ST7735S_PushPixel(uint16_t c) { lcd[wy + wi / ww][wx + wi % ww] = c; wi++; }
void ST7735S_End(void) { CHECK(wi == ww * wh, "%u pixels", wi); }
uint16_t BK4819_ReadRegister(uint8_t r) { return r == 0x2B ? reg2b : 0; }
void BK4819_WriteRegister(uint8_t r, uint16_t v) { CHECK(r == 0x2B, "register %02X written", r); reg2b = v; }
void RADIO_ProbeBegin(void) { probing = true; }
void RADIO_ProbeListen(uint32_t f) { CHECK(probing, "tuned without the probe"); listens_on = f; reg2b = 0x0011; deaf = 240; }
void RADIO_ProbeEnd(void) { probing = false; }
#ifndef PROBE_LEVEL_T
#define PROBE_LEVEL_T uint16_t
#endif
PROBE_LEVEL_T RADIO_ProbeLevel(void) { return 120; }

static bool io_claim(uint8_t pin, uint8_t mode) { return claimed = pin == PIN_WIRE && mode == IO_MODE_IN; }
static bool io_read(uint8_t pin) { (void)pin; return false; }
static bool io_write(uint8_t pin, bool h) { (void)pin; (void)h; CHECK(0, "a pin driven"); return false; }
static void io_release(uint8_t pin) { (void)pin; claimed = false; }
static bool io_stream(uint8_t pin, uint16_t rate, int16_t *r, uint32_t n)
{
	CHECK(pin == PIN_WIRE && rate == WIRE_RATE && claimed, "stream");
	ring_p = r; ring_n = n; ring_w = 0;
	return streaming = true;
}
static int16_t io_aread(uint8_t pin) { (void)pin; return 0; }
static void io_stop(void) { streaming = false; ring_p = 0; }
static const IoFeature_t io_t = { sizeof io_t, IO_FEATURE_REV, io_claim, io_read, io_write, io_release, io_stream, io_aread, io_stop };
static uint32_t in_down(void) { return 0; }
static uint8_t in_edges(InputEdge_t *o, uint8_t max) { uint8_t n = edges_n < max ? edges_n : max; memcpy(o, edge, n * sizeof *o); edges_n = 0; return n; }
static bool in_claim(uint32_t m) { return hash_claimed = m == INPUT_BIT(KEY_HASH); }
static void in_release(uint32_t m) { (void)m; hash_claimed = false; }
static const InputFeature_t in_t = { sizeof in_t, INPUT_FEATURE_REV, in_down, in_edges, in_claim, in_release };
static void lt_flash(bool on) { (void)on; CHECK(0, "the flashlight"); }
static void lt_back(bool on) { lit = on; }
static void lt_led(bool r, bool g) { (void)r; (void)g; CHECK(0, "the LEDs"); }
static const LightFeature_t lt_t = { .size = sizeof lt_t, .rev = 1, .flashlight = lt_flash, .backlight = lt_back, .led = lt_led };
static uint64_t saved_at;
static int st_load(uint32_t key, void *d, uint32_t n) { (void)key; if (!stored_n) return 0; CHECK(stored_n == n, "size"); memcpy(d, stored, n); return (int)n; }
static int st_save(uint32_t key, const void *d, uint32_t n)
{
	(void)key;
	if (saved_at && now - saved_at < 120000u)      // within 5 s: refused
		return 0;
	saved_at = now + 1u;
	saves++;
	memcpy(stored, d, n);
	stored_n = n;
	return (int)n;
}
static StorageFeature_t st_t;
static bool no_io;
const void *SYS_Feature(uint16_t id, uint16_t rev)
{
	(void)rev;
	return id == SYS_FEATURE_IO ? no_io ? 0 : (const void *)&io_t : id == SYS_FEATURE_INPUT ? (const void *)&in_t : id == SYS_FEATURE_STORE ? (const void *)&st_t : id == SYS_FEATURE_LIGHT ? (const void *)&lt_t : 0;
}

/* ------------------------------------------------------------------ the controller and the phone */
static uint8_t air[8][31];               // packets the controller holds
static unsigned air_n[8], held, most_held;
static bool advertising, linked, stalled, mute;
static FILE *frames;
static void (*heard)(const uint8_t *p, unsigned n);   // sim.c's: a notification
static uint8_t reply[64];
static unsigned reply_n, notified, per_event, wide = 12;   // wide: the interval the radio asked for, in 1.25 ms
#define HANDLE 0x0040u

bool BT_Raw(bool on) { advertising = on; return true; }
bool BT_LePoll(BT_LeReport_t *o) { (void)o; return false; }
static void event(const uint8_t *p, unsigned n) { if (gBtRaw.evt) gBtRaw.evt(p, (uint16_t)n); }
static void disconnected(void)
{
	const uint8_t e[6] = { 0x05, 4, 0, HANDLE, 0, 0x13 };
	linked = false;
	held = 0;
	event(e, 6);
}
int ll_hci_disconnect(uint16_t h, uint8_t why) { (void)why; CHECK(h == HANDLE, "handle"); disconnected(); return 0; }
int le_hci_send_acl_packet(const uint8_t *p, uint16_t n)
{
	CHECK(linked && held < 8 && n >= 8 && n <= 31 && p[2] == n - 4 && p[4] == n - 8 && (p[0] | p[1] << 8) == HANDLE, "ACL packet of %u, %u held", n, held);
	if (held < 8 && n <= 31) {
		memcpy(air[held], p, n);
		air_n[held++] = n;
	}
	if (held > most_held)
		most_held = held;
	return 0;
}
static void interval(void)               // a connection event
{
	unsigned most = per_event ? per_event : wide < 64u ? 5u : 2u;   // as measured: 22 a second at 80 to 100 ms, all of the 150 at 30 ms
	unsigned k = held < most ? held : most;

	if (!linked || stalled || !k)
		return;
	for (unsigned i = 0; i < k; i++) {
		const uint8_t *q = air[i] + 8;
		unsigned n = air_n[i] - 8u;
		if (air[i][6] == 4 && q[0] == 0x1B) {
			CHECK(q[1] == H_TX && n <= 23, "notification");
			notified++;
			if (frames)
				fwrite(q + 3, 1, n - 3u, frames);
			if (heard)
				heard(q + 3, n - 3u);
		} else {
			reply[0] = air[i][6];
			memcpy(reply + 1, q, n);
			reply_n = n + 1u;
			if (reply[0] == 5 && q[0] == 0x12)
				wide = q[6] | q[7] << 8;
		}
	}
	held -= k;
	memmove(air[0], air[k], held * sizeof air[0]);
	memmove(air_n, air_n + k, held * sizeof air_n[0]);
	if (!mute) {
		const uint8_t e[7] = { 0x13, 5, 1, HANDLE, 0, (uint8_t)k, 0 };
		event(e, 7);
	}
}
static void packet(uint8_t cid, const uint8_t *d, unsigned n)   // from the phone, in pieces of 27 bytes
{
	uint8_t f[260], p[32];

	f[0] = (uint8_t)n; f[1] = 0; f[2] = cid; f[3] = 0;
	memcpy(f + 4, d, n);
	for (unsigned at = 0; at < n + 4u; at += 27u) {
		unsigned k = n + 4u - at < 27u ? n + 4u - at : 27u;
		p[0] = HANDLE; p[1] = at ? 0x10 : 0x20; p[2] = (uint8_t)k; p[3] = 0;
		memcpy(p + 4, f + at, k);
		gBtRaw.acl(p, (uint16_t)(k + 4u));
	}
}
static void ask_n(uint8_t cid, const uint8_t *d, unsigned n) { reply_n = 0; packet(cid, d, n); BLE_Tick(); interval(); }
#define ASK(...) do { const uint8_t d_[] = { __VA_ARGS__ }; ask_n(4, d_, sizeof d_); } while (0)
#define SAYS(...) do { const uint8_t w_[] = { 4, __VA_ARGS__ }; bool ok_ = reply_n == sizeof w_ && !memcmp(reply, w_, sizeof w_); CHECK(ok_, "the answer:"); \
	if (!ok_) { for (unsigned i_ = 0; i_ < reply_n; i_++) printf(" %02X", reply[i_]); printf("\n"); } } while (0)
static void connected(void)
{
	uint8_t e[21] = { 0x3E, 19, 0x01, 0, HANDLE, 0 };
	CHECK(advertising && !linked, "not to be found");
	advertising = false;                 // as bt_le.c: until asked again
	linked = true;
	event(e, 21);
	BLE_Tick();
}
#define U128(n) 0x2F, 0xCA, 0xA8, 0xC1, 0x3D, 0x01, 0xBB, 0x8B, 0xB7, 0x43, 0xCF, 0x9B, n, 0, 0, 0
static void discover(void)               // what Android and Chrome ask
{
	const uint8_t sec[] = { 0x01, 4, 0, 1, 16, 0, 0 }, sig[] = { 0x12, 7, 8, 0, 6, 0, 6, 0, 0, 0, 0xF4, 1 };
	uint8_t big[200] = { 0x52, H_RX, 0 };

	ASK(0x02, 0x05, 0x02);                         SAYS(0x03, 23, 0);
	ASK(0x10, 1, 0, 0xFF, 0xFF, 0, 0x28);          SAYS(0x11, 6, 1, 0, 3, 0, 0, 0x18);
	ASK(0x10, 4, 0, 0xFF, 0xFF, 0, 0x28);          SAYS(0x11, 20, 4, 0, 9, 0, U128(1));
	ASK(0x10, 10, 0, 0xFF, 0xFF, 0, 0x28);         SAYS(0x01, 0x10, 10, 0, 0x0A);
	ASK(0x06, 1, 0, 0xFF, 0xFF, 0, 0x28, U128(1)); SAYS(0x07, 4, 0, 9, 0);
	ASK(0x06, 1, 0, 0xFF, 0xFF, 0, 0x28, 1, 0x18); SAYS(0x01, 0x06, 1, 0, 0x0A);
	ASK(0x08, 4, 0, 9, 0, 0x02, 0x28);             SAYS(0x01, 0x08, 4, 0, 0x0A);       // no included services
	ASK(0x08, 1, 0, 3, 0, 0x03, 0x28);             SAYS(0x09, 7, 2, 0, 0x02, 3, 0, 0, 0x2A);
	ASK(0x08, 4, 0, 9, 0, 0x03, 0x28);             SAYS(0x09, 21, 5, 0, 0x10, 6, 0, U128(2));
	ASK(0x08, 6, 0, 9, 0, 0x03, 0x28);             SAYS(0x09, 21, 8, 0, 0x04, 9, 0, U128(3));
	ASK(0x08, 9, 0, 9, 0, 0x03, 0x28);             SAYS(0x01, 0x08, 9, 0, 0x0A);
	ASK(0x08, 1, 0, 9, 0, U128(2));                SAYS(0x01, 0x08, 6, 0, 0x02);
	ASK(0x04, 7, 0, 7, 0);                         SAYS(0x05, 1, 7, 0, 0x02, 0x29);
	ASK(0x04, 1, 0, 9, 0);                         SAYS(0x05, 1, 1, 0, 0, 0x28, 2, 0, 3, 0x28, 3, 0, 0, 0x2A, 4, 0, 0, 0x28, 5, 0, 3, 0x28);
	ASK(0x04, 6, 0, 9, 0);                         SAYS(0x05, 2, 6, 0, U128(2));
	ASK(0x0A, 3, 0);                               SAYS(0x0B, 'U', 'V', '5', 'R', ' ', 'S', 'S', 'T', 'V');
	ASK(0x0C, 3, 0, 5, 0);                         SAYS(0x0D, 'S', 'S', 'T', 'V');
	ASK(0x0C, 3, 0, 50, 0);                        SAYS(0x01, 0x0C, 3, 0, 0x07);
	ASK(0x0A, 6, 0);                               SAYS(0x01, 0x0A, 6, 0, 0x02);
	ASK(0x0A, 40, 0);                              SAYS(0x01, 0x0A, 40, 0, 0x01);
	ASK(0x04, 5, 0, 4, 0);                         SAYS(0x01, 0x04, 5, 0, 0x01);
	ASK(0x12, 3, 0, 1);                            SAYS(0x01, 0x12, 3, 0, 0x03);
	ASK(0x16, 1, 0, 0, 0, 1);                      SAYS(0x01, 0x16, 0, 0, 0x06);
	ASK(0x0A, 7, 0);                               SAYS(0x0B, 0, 0);
	ask_n(6, sec, sizeof sec);                     CHECK(reply_n == 3 && reply[0] == 6 && reply[1] == 5 && reply[2] == 5, "pairing");
	ask_n(5, sig, sizeof sig);                     CHECK(reply_n == 7 && reply[0] == 5 && reply[1] == 1 && reply[2] == 7, "signalling");
	ask_n(4, big, sizeof big);                     CHECK(!reply_n, "too long: dropped");
	ASK(0x02, 0x05, 0x02);                         SAYS(0x03, 23, 0);
}
static bool run(unsigned ms);
static void listen(void)
{
	CHECK(!BLE_Listening(), "too early");
	const uint8_t on[] = { 0x12, 7, 0, 1, 0 };
	reply_n = 0;
	packet(4, on, sizeof on);
	(void)run(200);
	CHECK(BLE_Listening(), "CCCD");
}

/* ------------------------------------------------------------------ time */
static FILE *audio;
static uint32_t ticks, lose;
static bool waves;                       // blocks are lost as with Bluetooth: 0.5 to 2 %, up and down in 30 s
static bool samples(unsigned n)          // n of the wire's
{
	int16_t x[WIRE_BLOCK];

	while (n >= WIRE_BLOCK) {
		if (audio) {
			if (fread(x, 2, WIRE_BLOCK, audio) != WIRE_BLOCK)
				return false;
		} else
			for (unsigned i = 0; i < WIRE_BLOCK; i++)
				x[i] = (int16_t)((rand() % 40 - 60) * 16);
		for (unsigned i = 0; i < WIRE_BLOCK && deaf; i++, deaf--)
			x[i] = (int16_t)((rand() % 400 - 200) * 16);
		static uint32_t blocks;
		static double missing;
		bool gone = lose && ++blocks % lose == 0;
		if (waves && (missing += .005 + .015 * abs((int)(now / 24u % 30000u) - 15000) / 15000) >= 1) {
			missing -= 1;
			gone = true;
		}
		for (unsigned i = 0; streaming && !gone && i < WIRE_BLOCK; i++) {
			ring_p[ring_w] = x[i];
			ring_w = (ring_w + 1u) % ring_n;
		}
		now += WIRE_BLOCK;
		n -= WIRE_BLOCK;
	}
	return true;
}
static bool run(unsigned ms)
{
	static unsigned left;
	for (unsigned i = 0; i < ms / 10u; i++) {
		left += 240u;
		unsigned n = left / WIRE_BLOCK * WIRE_BLOCK;
		left -= n;
		if (!samples(n))
			return false;
		ticks++;
		if (wide <= 12u ? ticks % 3u != 0 : ticks % (wide / 8u) == 0)   // 15 ms, or what was asked for
			interval();
		CHECK(tick(false) == APPS_STAY, "closed");
	}
	return true;
}
static void hash(void) { edge[0] = (InputEdge_t){ KEY_HASH, true, 0 }; edge[1] = (InputEdge_t){ KEY_HASH, false, 0 }; edges_n = 2; }
static void open_app(void)
{
	st_t.size = sizeof st_t;
	st_t.load = (__typeof__(st_t.load))st_load;
	st_t.save = (__typeof__(st_t.save))st_save;
	enter();
	(void)tick(true);
}
static void close_app(void)
{
	const BtRaw_t none = { 0 };

	leave();
	CHECK(!allocs && !probing && !claimed && !streaming && !hash_claimed && reg2b == 0x0011 && !linked && !advertising && !memcmp(&none, &gBtRaw, sizeof none),
	      "left behind: %u %d %d %d %d %04X %d %d", allocs, probing, claimed, streaming, hash_claimed, reg2b, linked, advertising);
}
static void typed(const char *s) { for (; *s; s++) (void)key(*s == '0' ? KEY_0 : *s < '4' ? (KEY_Code_t)(KEY_1 + *s - '1') : *s < '7' ? (KEY_Code_t)(KEY_4 + *s - '4') : (KEY_Code_t)(KEY_7 + *s - '7')); }

static void keys(void)
{
	open_app();
	(void)run(100);
	CHECK(listens_on == 43755000u && !strncmp(text_at[TEXT_Y], "437.550 ISS ST 128", 18), "%s", text_at[TEXT_Y]);
	CHECK(!strncmp(text_at[TEXT_Y + 9], "WAIT BT -", 9), "%s", text_at[TEXT_Y + 9]);
	gVfo.freq = 43350000u;
	(void)key(KEY_VM);
	CHECK(listens_on == 14580000u, "ISS on 2 m");
	(void)key(KEY_VM);
	CHECK(listens_on == 43350000u, "VFO");
	(void)key(KEY_VM);
	CHECK(listens_on == 43755000u, "nothing typed: back to ISS");
	(void)key(KEY_MENU);
	CHECK(reg2b == 0x0711, "FLAT %04X", reg2b);
	for (int i = 0; i < 4; i++)
		(void)key(KEY_UP);
	(void)run(50);
	CHECK(listens_on == 43756000u && reg2b == 0x0711 && !strcmp(text_at[TEXT_Y], "437.550 ISS +10.0 FL"), "%u %s", listens_on, text_at[TEXT_Y]);
	for (int i = 0; i < 20; i++)
		(void)key(KEY_DOWN);
	(void)run(50);
	CHECK(listens_on == 43753500u && !strcmp(text_at[TEXT_Y], "437.550 ISS -15.0 FL"), "%u %s", listens_on, text_at[TEXT_Y]);
	for (int i = 0; i < 5; i++)
		(void)key(KEY_UP);
	(void)run(50);
	CHECK(!strcmp(text_at[TEXT_Y], "437.550 ISS -2.5 FL"), "%s", text_at[TEXT_Y]);
	(void)key(KEY_UP);
	(void)run(50);
	CHECK(listens_on == 43755000u && !strcmp(text_at[TEXT_Y], "437.550 ISS FL 128"), "%s", text_at[TEXT_Y]);
	(void)key(KEY_UP);
	typed("145");
	(void)run(50);
	CHECK(!strncmp(text_at[TEXT_Y], "TYPE 145___ KHZ", 15), "%s", text_at[TEXT_Y]);
	CHECK(key(KEY_ACT_EXIT) == APPS_STAY && listens_on == 43755250u, "EXIT while typing");
	typed("999999");
	(void)run(50);
	CHECK(listens_on == 43755250u && !strncmp(text_at[TEXT_Y + 9], "130-520", 7), "%s", text_at[TEXT_Y + 9]);
	typed("144500");
	CHECK(listens_on == 14450000u && reg2b == 0x0711, "typed; the filters stay, the step goes");
	(void)key(KEY_VM);
	CHECK(listens_on == 43755000u, "ISS after typed");
	for (int i = 0; i < 3; i++)
		(void)key(KEY_VM);
	CHECK(listens_on == 14450000u, "round to typed");
	hash();
	(void)run(6000);
	CHECK(!strncmp(text_at[TEXT_Y], "144.500 TYP FL 320", 18), "%s", text_at[TEXT_Y]);
	(void)key(KEY_AB);
	(void)run(50);
	CHECK(text_at[TEXT_Y + 9][0] == 'C', "%s", text_at[TEXT_Y + 9]);
	CHECK(s_rate > 23900u && s_rate < 24100u && s_low > 23900u && !strncmp(text_at[TEXT_Y], "S2", 2) && strstr(text_at[TEXT_Y], " MIN 2"), "%s", text_at[TEXT_Y]);
	lose = 25;                           // one block in 25 never comes: 4 %
	(void)run(3000);
	lose = 0;
	CHECK(s_low > 22900u && s_low < 23200u && !s_ovr, "lost samples show: %u", s_low);
	(void)key(KEY_STAR);
	CHECK(!s_wipe && !s_low, "* with A/B: the counters alone");
	(void)run(3000);
	CHECK(s_low > 22900u, "%u", s_low);
	lit = false;                         // the system's timer
	(void)run(10);
	CHECK(lit, "the display stays lit");
	(void)key(KEY_AB);
	(void)key(KEY_STAR);
	CHECK(s_wipe, "* clears the picture");
	CHECK(key(KEY_ACT_EXIT) == APPS_EXIT, "EXIT");
	close_app();
	open_app();
	CHECK(listens_on == 14450000u && reg2b == 0x0711 && s_keep.format == SSTV_F_PD, "remembered (%u saves)", saves);
	(void)run(2000);
	CHECK(!s_ovr, "overflow");
	(void)samples(24000 / 5);            // no tick for 200 ms: the wire went round
	(void)run(20);
	CHECK(s_ovr == 1, "overflow is counted: %u", s_ovr);
	(void)run(1000);
	CHECK(s_ovr == 1, "once: %u", s_ovr);
	close_app();
	no_io = true;
	enter();
	(void)tick(true);
	CHECK(!strcmp(text_at[27], "NO IO FEATURE") && key(KEY_1) == APPS_STAY && key(KEY_MENU) == APPS_STAY, "%s", text_at[27]);
	(void)tick(false);
	CHECK(key(KEY_ACT_EXIT) == APPS_EXIT, "EXIT");
	leave();
	CHECK(!allocs, "memory");
}

static void server(void)
{
	open_app();
	(void)run(30);
	CHECK(gBtRaw.adv_len <= 31, "advertising");
	connected();
	discover();
	(void)run(3000);
	CHECK(!notified, "nothing before the phone listens");
	listen();
	CHECK(reply[0] == 5 && reply[1] == 0x12 && wide == 80, "128 points: asks for a long interval, %u", wide);
	hash();
	(void)run(300);
	CHECK(wide == 24, "320 points: a short one, %u", wide);
	hash();
	(void)run(300);
	CHECK(wide == 80, "and back, %u", wide);
	notified = 0;
	(void)run(5000);
	CHECK(notified >= 4 && notified <= 6, "a STATUS a second: %u", notified);
	disconnected();
	(void)run(30);
	CHECK(advertising && !BLE_Linked(), "to be found again");
	connected();
	discover();
	listen();
	mute = true;                         // completed packets are not reported
	(void)run(10000);
	CHECK(notified > 10, "goes on");
	mute = false;
	for (unsigned i = 0; i < 300000u; i++) {  // anything at all from the phone
		uint8_t p[40], n = (uint8_t)(rand() % 36 + 4);
		for (unsigned k = 0; k < n; k++)
			p[k] = (uint8_t)(rand() % 4 ? rand() % 12 : rand());
		p[0] = HANDLE; p[1] = rand() % 4 ? 0x20 : 0x10; p[2] = (uint8_t)(n - 4u); p[3] = 0;
		if (rand() % 3) { p[4] = (uint8_t)(n - 8u); p[5] = 0; p[6] = (uint8_t)(4 + rand() % 3); p[7] = 0; }
		gBtRaw.acl(p, n);
		if (rand() % 2) { BLE_Tick(); interval(); }
	}
	(void)run(100);
	ASK(0x02, 0x05, 0x02);
	(void)run(30);
	CHECK(BLE_Linked(), "still there");
	close_app();
}

#ifndef SIM
int main(int argc, char **argv)
{
	const char *what = argc > 1 ? argv[1] : "";
	bool to_the_end = true;

	if (!strcmp(what, "keys"))
		keys();
	else if (!strcmp(what, "server"))
		server();
	else if (argc > 4) {
		small = strstr(what, "small");
		audio = fopen(argv[2], "rb");
		frames = fopen(argv[3], "wb");
		open_app();
		if (strstr(what, "320"))
			hash();
		waves = strstr(what, "waves");
		bool after = strstr(what, "after"), again = strstr(what, "again");
		if (strstr(what, "late"))
			to_the_end = run(40000);
		if (!strstr(what, "alone") && !after) {
			(void)run(20);
			connected();
			listen();
		}
		if (strstr(what, "slow"))        // 67 packets a second: under half of what 320 points need
			per_event = 2;
		for (unsigned s = 0; to_the_end; s++) {   // stall: the phone hears nothing for 3.5 s, just short of losing the link
			stalled = strstr(what, "stall") && s % 40u >= 20u && s % 40u < 27u;
			to_the_end = run(500);
			if (again && (s == 20u || s == 50u)) {   // the link is lost for 4 s, 10 and 25 s after the start
				disconnected();
				(void)run(4000);
				connected();
				listen();
			}
			if (strstr(what, "tuned") && s >= 10u && s % 10u == 0 && s <= 60u)   // the Doppler followed through the picture
				(void)key(KEY_DOWN);
			if (strstr(what, "gone") && s == 52u)      // tuned too far: 5 s without a signal, as on a radio on 2026-12-24
				deaf = 5u * 24000u;
			if (strstr(what, "switch") && (s == 20u || s == 24u))
				hash();
		}
		stalled = false;
		fclose(audio);
		audio = 0;
		if (after) {
			(void)run(3000);
			connected();
			listen();
		}
		(void)run(20000);
		if (after || again) {            // a phone that has the picture does not get it again
			unsigned was = notified;
			disconnected();
			(void)run(1000);
			connected();
			listen();
			(void)run(5000);
			CHECK(notified - was < 12u, "%u notifications after the end", notified - was);
		}
		CHECK(!s_ovr, "%u overflows", s_ovr);
		printf("%u notifications, %u packets held at most, %u frames dropped, %u rows left out, line \"%s\"\n", notified, most_held, BLE_Dropped(), s_left, text_at[TEXT_Y + 9]);
		close_app();
		fclose(frames);
		frames = fopen(argv[4], "wb");
		fwrite(lcd[TOP], 2, 99 * 128, frames);
		fclose(frames);
	}
	return fails != 0;
}
#endif
