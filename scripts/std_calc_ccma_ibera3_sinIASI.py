#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys

from std_calc_ccma import parse_args, run


def main():
    args, config = parse_args(["--preset", "ibera3_siniasi", *sys.argv[1:]])
    run(
        config,
        reset_date=args.reset_date,
        reprocess_all=args.reprocess_all,
        max_archivos=args.max_archivos,
    )


if __name__ == "__main__":
    main()
