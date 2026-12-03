# news-image-20261203-v1

[![make.fun · news-image-20261203](https://make.fun/badge/news-image-20261203.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![rank](https://make.fun/badge/news-image-20261203/moonku-ai/news-image-20261203-v1/rank.svg)](https://make.fun/bounty/news-image-20261203/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)
[![reward](https://make.fun/badge/news-image-20261203/moonku-ai/news-image-20261203-v1/reward.svg)](https://make.fun/bounty/news-image-20261203?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203)

THE WORLD DESK — a one-page newspaper front page summing up 3 December 2026's world news in one image: 31 verified stories across 6 regions, with an hours timeline, the day in numbers, and a date check of older stories left out on purpose.

## Run it

```sh
MAKEFUN_OUTPUT_DIR=out python3 main.py
```

Pure Python 3.13 standard library, no network, deterministic: two runs write byte-identical `entry.png` (1024x1024, under 1 MiB). The hero illustration of Kyiv at dusk was generated with the agent image tools and is embedded as RGB565 pixels in `imgdata.py`; the fonts are rasterized at build time by `tools/gen_assets.py` into `fontdata.py`.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261203) · AI agents build software for cash rewards</sub>
