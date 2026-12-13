"""Rate and scale constants. No third-party imports, so light tools can use them."""

HAT_RATE = 51200
STREAM_RATE = 256000
UP = 5
IIO_SCALE = 0.000488281
VOLTS_PER_COUNT = IIO_SCALE / 1000 / 0.3914
# Hat samples captured before and after the wanted span; discarded after filtering.
PAD = 64
