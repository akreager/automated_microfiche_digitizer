/* HW1 SBGGR12_CSI2P maxima and saturation count. Run after acquisition. */
#include <stdio.h>

int main(int argc, char **argv) {
    unsigned char row[6112];
    for (int i = 1; i < argc; ++i) {
        FILE *f = fopen(argv[i], "rb");
        if (!f) return 1;
        int max = 0, clipped = 0;
        for (int y = 0; y < 3040; ++y) {
            if (fread(row, 1, sizeof row, f) != sizeof row) return 2;
            for (int x = 0; x < 4056 * 3 / 2; x += 3) {
                int a = row[x]*16 + (row[x+2] & 15);
                int b = row[x+1]*16 + (row[x+2] >> 4);
                if (a > max) max = a;
                if (b > max) max = b;
                clipped += (a==4095)+(b==4095);
            }
        }
        if (fgetc(f)!=EOF || ferror(f)) return 3;
        fclose(f);
        printf("%s %d %d\n", argv[i],max,clipped);
    }
    return 0;
}
