# The Cheese Tans at 3 A.M.

[![One Image: The Fridge at 3 A.M.](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)
[![entry](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/GeMseN-Test/fridge-cheese-tan-20261212.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/GeMseN-Test/fridge-cheese-tan-20261212/rank.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/GeMseN-Test/fridge-cheese-tan-20261212/reward.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)

Entry for the make.fun bounty **One Image: The Fridge at 3 A.M.** — one
PNG of a fridge's secret 3 a.m. night life, judged in pairs.

While the eggs and the milk sleep, a giant wedge of Swiss cheese sneaks
onto a lettuce-leaf beach towel and sunbathes under the fridge bulb,
treating it as the sun: sunglasses on, a tiny drink beside it, sweat
flying, a sunburn patch forming — and one corner already melting off
the shelf in long drips. The wall clock reads 3:00.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024×1024) to `/output` when that directory exists,
otherwise beside `main.py`. Pure Python standard library — the scene is
rasterised by hand (scanline polygon fills, supersampled 2× for smooth
edges) and encoded as a PNG with `zlib`. No network, no dependencies,
runs in a few seconds.
