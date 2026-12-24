// sstv_proto.h on the PC against vectors.txt: every frame through SSTV_Frame and through the call for its type.
//   gcc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -o /tmp/proto_host proto_host.c && /tmp/proto_host vectors.txt
#include <stdio.h>
#include <string.h>
#include "../sstv/sstv_proto.h"

static unsigned hex(const char *s, uint8_t *o)
{
	unsigned n = 0, v;

	for (; sscanf(s, "%2x", &v) == 1; s += 2)
		o[n++] = (uint8_t)v;
	return n;
}

static unsigned by_type(uint8_t *o, uint8_t t, const uint8_t *d, unsigned n)
{
	switch (t) {
	case SSTV_T_START: return SSTV_Start(o, d[0], d[1], (uint16_t)(d[2] | d[3] << 8), (uint16_t)(d[4] | d[5] << 8), d[6]);
	case SSTV_T_LINE: return SSTV_Line(o, d[0], (uint16_t)(d[1] | d[2] << 8), d[3], (uint16_t)(d[4] | d[5] << 8), d + 6, n - 6);
	case SSTV_T_END: return SSTV_End(o, d[0], (uint16_t)(d[1] | d[2] << 8), d[3]);
	default: return SSTV_Status(o, d[0], (int8_t)d[1], d[2]);
	}
}

int main(int argc, char **argv)
{
	static char row[8192], name[64], ds[512], ws[512];
	uint8_t d[256], w[256], o[SSTV_WIRE_MAX];
	unsigned t, frames = 0, bad = 0;
	uint16_t crc = 0xFFFF;
	FILE *f = argc > 1 ? fopen(argv[1], "r") : 0;

	if (!f)
		return 2;
	for (const char *s = "123456789"; *s; s++)
		crc = SSTV_Crc(crc, (uint8_t)*s);
	if ((uint16_t)~crc != 0x906E)
		bad++, puts("FAIL the CRC's check value");
	while (fgets(row, sizeof row, f)) {
		if (sscanf(row, "frame %63s %x %511s %511s", name, &t, ds, ws) != 4)
			continue;
		unsigned dn = hex(ds, d), wn = hex(ws, w);
		frames++;
		if (SSTV_Frame(o, (uint8_t)t, d, dn, 0, 0) != wn || memcmp(o, w, wn))
			bad++, printf("FAIL %s: SSTV_Frame\n", name);
		if (by_type(o, (uint8_t)t, d, dn) != wn || memcmp(o, w, wn))
			bad++, printf("FAIL %s: by type\n", name);
	}
	fclose(f);
	if (SSTV_Line(o, 0, 0, 0, 0, d, SSTV_LINE_MAX + 1u))
		bad++, puts("FAIL a frame too long was made");
	printf("%u frames, %u failures\n", frames, bad);
	return bad || !frames;
}
