// The decoder on the PC: raw int16 samples (24 kHz, stdin) in, the frames for the phone out (stdout), a report on stderr.
//   gcc -std=c11 -O2 -Wall -Wextra -Werror -o /tmp/sstv_host sstv_host.c ../sstv/sstv_core.c ../sstv/sstv_link.c
//   /tmp/sstv_host 0|1 < rec.s16 > frames.bin         0: 128 points RGB565, 1: 320 points in planes, packed
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include "../sstv/sstv_link.h"

static Sstv_t S;
static SstvLink_t L;

void SSTV_Out(uint8_t type, const uint8_t *f, unsigned n)
{
	(void)type;
	fwrite(f, 1, n, stdout);
}

void SSTV_OutRow(uint16_t row, const uint8_t *p) { (void)row; (void)p; }

int main(int argc, char **argv)
{
	uint8_t format = argc > 1 && atoi(argv[1]) ? SSTV_F_PACK : SSTV_F_RGB565;
	int16_t x[240];
	unsigned long n = 0, next = 5u * SSTV_RATE;
	size_t k;
	clock_t t, used = 0;

	SSTV_Init(&S, format == SSTV_F_PACK ? SSTV_PD_W : SSTV_RGB_W);
	SSTV_LinkInit(&L, format, 0);
	while ((k = fread(x, 2, 240, stdin)) > 0) {
		t = clock();
		SSTV_Feed(&S, x, (unsigned)k);
		used += clock() - t;
		n += k;
		if (n >= next) {
			SSTV_LinkStart();
			next += 5u * SSTV_RATE;
		}
	}
	fprintf(stderr, "%lu samples, state %u, snr %u, period %.3f, %.1f ns a sample, %u + %u bytes\n", n, SSTV_State(&S), SSTV_Snr(&S),
	        S.p / 65536.0, n ? used * 1e9 / CLOCKS_PER_SEC / n : 0, (unsigned)sizeof S, (unsigned)sizeof L);
	SSTV_Stop(&S);
	return 0;
}
