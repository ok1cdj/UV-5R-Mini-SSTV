// The radio app running on the PC, for sim.py: app_host.c's system at the pace of real time, with text on the display.
//   sim SAMPLES SPEED     stdin: lines "k CODE" a key, "c" the phone connects, "d" it goes, "s N" speed
//                         stdout: records of type (1 byte), length (4, low byte first), data: L the display, N a notification
#define SIM
#include "app_host.c"
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
#include "ui/font.h"

static void record(char type, const void *p, uint32_t n)
{
	if (putchar(type) < 0 || fwrite(&n, 4, 1, stdout) != 1 || fwrite(p, 1, n, stdout) != n)
		exit(0);                         // sim.py is gone
}
static void note(const uint8_t *p, unsigned n) { record('N', p, n); }

uint8_t UI_PrintString(const char *s, uint8_t x, uint8_t y, uint16_t fg, uint16_t bg, uint8_t k)   // as src/ui/helper.c
{
	for (; *s && x + 6u * k <= 128u; s++, x = (uint8_t)(x + 6u * k)) {
		char c = *s >= 'a' && *s <= 'z' ? (char)(*s - 32) : *s;
		const uint8_t *g = gFont5x7[(c < FONT_FIRST || c > FONT_LAST ? '?' : c) - FONT_FIRST];
		for (unsigned r = 0; r < 8u * k && y + r < 128u; r++)
			for (unsigned i = 0; i < 6u * k; i++)
				lcd[y + r][x + i] = i / k < 5u && g[i / k] >> r / k & 1 ? fg : bg;
	}
	return x;
}
uint8_t UI_PrintPadded(const char *s, uint8_t x, uint8_t y, uint16_t fg, uint16_t bg, uint8_t w)
{
	char b[32];
	snprintf(b, sizeof b, "%-*.*s", w, w, s);
	return UI_PrintString(b, x, y, fg, bg, 1);
}
void UI_TitleBar(const char *t, const char *r)
{
	ST7735S_FillRect(0, 0, 128, 11, COLOR_BAR);
	UI_PrintString(t, 2, 2, COLOR_TEXT, COLOR_BAR, 1);
	if (r)
		UI_PrintString(r, (uint8_t)(126u - 6u * strlen(r)), 2, COLOR_DIM, COLOR_BAR, 1);
}

int main(int argc, char **argv)
{
	unsigned speed = argc > 2 ? (unsigned)atoi(argv[2]) : 1u, n = 0, quiet = 200;
	bool wanted = false;
	char in[256];

	if (argc < 2 || !speed)
		return 1;
	fcntl(0, F_SETFL, O_NONBLOCK);
	heard = note;
	open_app();
	for (;; n++) {
		ssize_t got = read(0, in, sizeof in - 1);
		if (!got)
			return 0;                    // sim.py is gone
		in[got > 0 ? got : 0] = 0;
		for (char *l = strtok(in, "\n"); l; l = strtok(0, "\n")) {
			int v = atoi(l + 1);
			if (*l == 'k' && v == KEY_HASH)
				hash();
			else if (*l == 'k' && key(v == KEY_EXIT ? KEY_ACT_EXIT : (KEY_Code_t)v) == APPS_EXIT) {
				close_app();             // and opened again
				memset(lcd, 0, sizeof lcd);
				open_app();
			} else if (*l == 's' && v > 0)
				speed = (unsigned)v;
			else if (*l == 'c')
				wanted = true;
			else if (*l == 'd') {
				wanted = false;
				if (linked)
					disconnected();
			}
		}
		if (wanted && !linked && advertising) {
			connected();
			listen();
		}
		if (!audio && quiet && !--quiet)     // 2 s of noise, then the recording, round and round
			audio = fopen(argv[1], "rb");
		if (!run(10)) {
			fclose(audio);
			audio = 0;
			quiet = 300;
		}
		if (n % (6u * speed) == 0)
			record('L', lcd, sizeof lcd);
		fflush(stdout);
		nanosleep(&(struct timespec){ 0, 10000000L / speed }, 0);
	}
}
