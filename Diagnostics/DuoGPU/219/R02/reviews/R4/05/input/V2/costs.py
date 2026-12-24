"""V2 logical storage & encoder counts, never elapsed time or GPU traffic."""
import argparse
import csv
import sys


def cost(w, h, n):
    if not (0 < w <= 8192 and 0 < h <= 8192 and w*h <= 8388608 and 0 < n <= 262144):
        raise ValueError('outside V2 diagnostic caps')
    x, y, levels, words, threads = w, h, 0, 0, 0
    while True:
        x, y = (x+1)//2, (y+1)//2
        levels += 1
        words += x*y
        threads += ((x+7)//8)*((y+7)//8)*64
        if max(x, y) <= 4:
            break
    depth, tree, control = 4*w*h, 4*(words+2*levels), 16
    return dict(width=w, height=h, slots=n, depth_bytes=depth, color_bytes=0,
                color_bytes_removed=4*w*h, levels=levels, tree_bytes=tree,
                control_bytes=control, upload_bytes=n*32, rows_bytes=n*48,
                metal_payload_bytes=depth+tree+control+80*n,
                cpu_zero_bytes=tree+control+48*n, cpu_poison_bytes=8*levels, cpu_input_bytes=32*n,
                cpu_checked_rows_bytes=48*n, compute_constant_bytes=32*levels+32+208,
                depth_passes=1, compute_encoders=levels+1, reducer_threads=threads,
                query_threads=((n+63)//64)*64, max_query_reads=16*n,
                extra_submits=0, extra_waits=0, skipped_draws=0,
                v3_full_plus_proposal_args_bytes_separate=40*n)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('samples', nargs='*', metavar='WIDTHxHEIGHTxSLOTS',
                        default=['1536x1081x1000','2853x2007x1000'])
    rows=[cost(*map(int,s.split('x'))) for s in parser.parse_args().samples]
    out=csv.DictWriter(sys.stdout, fieldnames=rows[0].keys(), lineterminator='\n')
    out.writeheader()
    out.writerows(rows)


if __name__ == '__main__':
    main()
