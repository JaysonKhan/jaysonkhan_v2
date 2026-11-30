"""Animated Telegram gifts that drift behind a blog post, among its stars.

`Post.floating_gifts` is an ordered, comma-separated list of the keys below. Each key is a Lottie
animation of the gift alone (no backdrop, no pattern) at `static/blog/gifts/<key>.json`, played by
static/js/floating-gifts.js. To add one, see docs/SITE-OPERATIONS.md ("Suzuvchi sovg'alar").
"""
from __future__ import annotations

MAX_GIFTS = 8  # four down each side of the text

# key: admin label
GIFTS: dict[str, str] = {
    'durov-statuette': 'Durov haykalchasi',
    'durovs-cap-dipper': 'Durov’s Cap · Dipper',
    'plush-pepe-x-ray': 'Plush Pepe · X-Ray',
    'resistance-dog-proxy-server': 'Resistance Dog · Proxy Server',
    'timeless-book-academic': 'Timeless Book · Academic (kitoblar)',
    'star-notepad-telegram': 'Star Notepad · Telegram (daftar)',
    'mood-pack-star-pupil': 'Mood Pack · Star Pupil (ryukzak)',
    'briefcase': 'Chemodan (profildagi sovg\'a)',
    'intelligence-cup-gold': 'Intelligence Cup · Gold (AI olimpiadasi)',
    'algorithm-cup-gold': 'Algorithm Cup · Gold (informatika olimpiadasi)',
    'money-pot-uzbek-pilaf': 'Money Pot · Uzbek Pilaf',
}

_TOP, _BOTTOM, _STAGGER = 10, 76, 4  # in vh: where a side's first and last gift sit; the left side sits a little lower


def gift_choices() -> list[tuple[str, str]]:
    return list(GIFTS.items())


def gifts_for(post) -> list[dict]:
    """The post's gifts in order, each with its place: {key, path, side, top}.

    Unknown keys and repeats are left out. Gifts alternate right, left, right…; each side spreads its
    own gifts evenly down the screen (`top` is in vh).
    """
    keys = dict.fromkeys(token.strip().lower() for token in (post.floating_gifts or '').split(','))
    keys = [key for key in keys if key in GIFTS][:MAX_GIFTS]
    gifts = []
    for index, key in enumerate(keys):
        side = 'left' if index % 2 else 'right'
        on_side = len(keys[index % 2::2])
        row = index // 2
        top = (_TOP + _BOTTOM) // 2 if on_side == 1 else _TOP + round(row * (_BOTTOM - _TOP) / (on_side - 1))
        gifts.append({'key': key, 'path': f'blog/gifts/{key}.json', 'side': side,
                      'top': top + (_STAGGER if side == 'left' else 0)})
    return gifts
