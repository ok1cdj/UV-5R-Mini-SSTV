// SSTV CPU: what a sample costs the radio's processor. It makes a PD120 signal itself, a picture of bars, gives it to sstv_core.c and
// sstv_link.c in blocks of 240 as the app does, and takes the time of those calls alone. No wire, no phone, nothing received or sent.
// Built with the App builder from sstvcpu.app.txt (python3 mkapp.py --cpu). Any time is right to look: the numbers are totals since the
// app was opened or # last pressed; the mean settles after a picture has run for some seconds, the longest block needs a line pair.
//   MENU: the memory left beside the SSTV app, and back. A block of that app's size is taken, then its Bluetooth is started. The largest
// free block of the FM radio's heap and of Bluetooth's heap, in bytes, the least seen: before Bluetooth, on the air, with the page connected.
//   #: 128 or 320 points, from the start.  NS: nanoseconds a sample (41667 is all there is), CPU: that in percent of the time.
#include "app/userapp.h"
#include "app/scratch.h"
#include "bt/bt.h"
#include "sstv_link.h"
#include "sstv_ble.h"

#define APP_VERSION "0.2"
#define BLOCK 240u
#define PAIR  12204u                 // 508.48 ms at 24 kHz

typedef struct { Sstv_t rx; SstvLink_t link; int16_t x[BLOCK]; } Mem_t;
static Mem_t *s_m;
static uint32_t s_at, s_phase, s_n[2], s_most, s_frames, s_rows;
static uint64_t s_raw[2];            // before a picture, in one
static uint8_t  s_pd;

/* ---------------------------------------------------------------- the memory */
typedef struct { int16_t ring[4096]; Sstv_t rx; SstvLink_t link; uint8_t row[2u * SSTV_RGB_W + 48u]; } App_t;   // sstv.c's Mem_t
#define COLOURS 6400u                // 2 x 64 x 50: what a stored picture would need of a heap
#define STEP    64u
#define TOP     24576u
#ifndef IN_BT
#define IN_BT(p) ((uintptr_t)(p) < 0xC000u)   // Bluetooth's RAM (firmware.ld)
#endif
static bool     s_mem, s_ble;
static void    *s_app;
static uint32_t s_scratch, s_least[3][2];   // before Bluetooth, on the air, connected; the FM heap, Bluetooth's

static void largest(uint32_t v[2])   // malloc looks in Bluetooth's heap first, so what it finds there is held while the other is looked at
{
	void *held[4];
	unsigned n = 0;

	v[0] = v[1] = 0;
	for (uint32_t size = TOP; size && !(v[0] && v[1]); size -= STEP) {
		void *p = malloc(size);
		if (!p)
			continue;
		if (!IN_BT(p)) {
			if (!v[0])
				v[0] = size;
			free(p);
		} else {
			if (!v[1])
				v[1] = size;
			if (v[0] || n == 4u)
				free(p);
			else {
				held[n++] = p;
				size += STEP;                // the same size again
			}
		}
	}
	while (n)
		free(held[--n]);
}

static void look(unsigned when)
{
	uint32_t v[2];

	largest(v);
	for (unsigned i = 0; i < 2u; i++)
		if (v[i] < s_least[when][i])
			s_least[when][i] = v[i];
}

static void memory_off(void)
{
	free(s_app);                         // before Bluetooth goes, as sstv.c
	s_app = 0;
	if (s_ble)
		BLE_Stop();
	s_mem = s_ble = false;
}

static void memory_on(void)
{
	free(s_m);
	s_m = 0;
	s_mem = true;
	memset(s_least, 0xFF, sizeof s_least);
	(void)SCRATCH_Get(&s_scratch);
	s_app = malloc(sizeof(App_t));
	if (!s_app)
		return;
	look(0);
	s_ble = BLE_Start();
}

static void memory_row(int row, const char *what, const uint32_t v[2])
{
	char b[64];

	if (v[0] == UINT32_MAX)
		Put(Put(b, what), " -");
	else
		PutInt(Put(PutInt(Put(Put(b, what), " "), (int)v[0]), " / "), (int)v[1]);
	Print(row, b, COLOR_TEXT);
}

static void memory(void)
{
	char b[64];

	if (!s_app) {
		Print(1, "NO MEMORY FOR SSTV", COLOR_WARN);
		return;
	}
	if (s_ble)
		look(BLE_Linked() ? 2 : 1);
	Print(0, "FREE: HEAP / BT HEAP", COLOR_ACCENT);
	memory_row(2, "BT OFF", s_least[0]);
	memory_row(3, "BT ON ", s_least[1]);
	memory_row(4, "LINKED", s_least[2]);
	PutInt(Put(PutInt(Put(b, "SSTV "), (int)sizeof(App_t)), " SCR "), (int)s_scratch);
	Print(6, b, COLOR_DIM);
	Print(7, !s_ble ? "NO BLUETOOTH" : s_least[0][0] >= COLOURS || s_least[0][1] >= COLOURS ? "6400 MORE: FITS" : "6400 MORE: NO ROOM", COLOR_ACCENT);
}

/* ---------------------------------------------------------------- the time */
void SSTV_Out(uint8_t type, const uint8_t *f, unsigned n) { (void)type; (void)f; (void)n; s_frames++; }
void SSTV_OutRow(uint16_t row, const uint8_t *p) { (void)row; (void)p; s_rows++; }

static void fresh(void)
{
	s_at = s_phase = s_n[0] = s_n[1] = s_most = s_frames = s_rows = 0;
	s_raw[0] = s_raw[1] = 0;
	SSTV_Init(&s_m->rx, s_pd ? SSTV_PD_W : SSTV_RGB_W);
	SSTV_LinkInit(&s_m->link, s_pd, 0);
}

static int16_t sine(uint32_t p)      // of the top 16 bits, a parabola: near enough
{
	int32_t t = (int16_t)(p >> 16), a = t < 0 ? -t : t;

	return (int16_t)((t * (32768 - a)) >> 17);
}

static void make(void)
{
	for (unsigned i = 0; i < BLOCK; i++) {
		uint32_t t = s_at % PAIR, f = t < 480u ? 1200u : t < 530u ? 1500u : 1500u + 100u * (t / 365u % 9u);
		s_phase += f * 178957u;          // 2^32 / 24000
		s_m->x[i] = sine(s_phase);
		s_at++;
	}
}

static void enter(void)
{
	s_pd = 0;
	s_m = (Mem_t *)malloc(sizeof *s_m);
	if (s_m)
		fresh();
}

static void leave(void)
{
	memory_off();
	free(s_m);
	s_m = 0;
}

static bool s_full;                  // the page changed

static AppsResult_t key(KEY_Code_t k)
{
	if (k == KEY_ACT_EXIT)
		return APPS_EXIT;
	if (k == KEY_MENU) {
		if (s_mem) {
			memory_off();
			enter();
		} else
			memory_on();
		s_full = true;
	}
	if (k == KEY_HASH && s_m) {
		s_pd = !s_pd;
		fresh();
	}
	return APPS_STAY;
}

static void show(int row, const char *what, uint64_t raw, uint32_t n)
{
	char b[64];
	uint32_t ns = n ? (uint32_t)(raw * 1000000000u / SYSTEM_TicksPerSec() / n) : 0;

	PutInt(Put(PutInt(Put(Put(b, what), " NS "), (int)ns), " CPU "), (int)(ns / 417u));
	Print(row, b, COLOR_TEXT);
}

static AppsResult_t tick(bool full)
{
	static uint32_t drawn;
	char b[64];
	uint32_t t;
	int in;

	full |= s_full;
	s_full = false;
	if (full)
		Clear("SSTV CPU", APP_VERSION);
	if (s_mem) {
		if (s_ble)
			BLE_Tick();
		if (full || SYSTEM_Ms() - drawn >= 1000u) {
			drawn = SYSTEM_Ms();
			memory();
		}
		return APPS_STAY;
	}
	if (!s_m) {
		Print(1, "NO MEMORY", COLOR_WARN);
		return APPS_STAY;
	}
	make();
	in = s_m->rx.m != 0;
	t = SYSTEM_Raw();
	SSTV_Feed(&s_m->rx, s_m->x, BLOCK);
	t = SYSTEM_Raw() - t;
	s_raw[in] += t;
	s_n[in] += BLOCK;
	if (t > s_most)
		s_most = t;
	if (!full && SYSTEM_Ms() - drawn < 1000u)
		return APPS_STAY;
	drawn = SYSTEM_Ms();
	Print(0, s_pd ? "320 POINTS" : "128 POINTS", COLOR_ACCENT);
	show(2, "WAIT ", s_raw[0], s_n[0]);
	show(3, "IMAGE", s_raw[1], s_n[1]);
	PutInt(Put(b, "10 MS TOOK US "), (int)((uint64_t)s_most * 1000000u / SYSTEM_TicksPerSec()));
	Print(5, b, COLOR_TEXT);
	PutInt(Put(PutInt(Put(b, "FRAMES "), (int)s_frames), " ROWS "), (int)s_rows);
	Print(6, b, COLOR_DIM);
	return APPS_STAY;
}

USER_APP_RX("SSTV CPU", enter, key, tick, leave, "TIMES THE SSTV\nDECODER ON ITS OWN\nSIGNAL\n#: 128 OR 320 POINTS\nMENU: FREE MEMORY");
