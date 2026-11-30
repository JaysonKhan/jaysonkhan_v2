"""Star motifs of a blog post: the shapes its background starfield draws while the reader scrolls.

`Post.star_motifs` is an ordered, comma-separated list. A token that names a motif below becomes that
line drawing; any other token is drawn as a word ("70", "K-LAB"). An empty field falls back to motifs
guessed from the post's category, tags and title. The drawings are SVG path data in a 24x24 box,
stroked by static/js/starfield.js (`XIVA_STARFIELD.shapes`) — this module is their only home.
"""
from __future__ import annotations

MAX_SHAPES = 6
MAX_WORD_LENGTH = 10

# key: (admin label, SVG path data in a 24x24 box)
MOTIFS: dict[str, tuple[str, str]] = {
    'rocket': ('Raketa', 'M12 2.5C15.5 5.5 16.5 9.5 16 14.5L8 14.5C7.5 9.5 8.5 5.5 12 2.5Z'
                         'M13.6 8.5A1.6 1.6 0 1 1 10.4 8.5A1.6 1.6 0 1 1 13.6 8.5Z'
                         'M8 11.5L5 15.5L5 18L8.2 14.5M16 11.5L19 15.5L19 18L15.8 14.5'
                         'M10 17C10 19 11 20.5 12 21.5C13 20.5 14 19 14 17'),
    'code': ('Kod', 'M8.5 6.5L3 12L8.5 17.5M15.5 6.5L21 12L15.5 17.5M13.5 4.5L10.5 19.5'),
    'browser': ('Sayt oynasi', 'M3 4.5H21V19.5H3ZM3 9H21M6 6.75H6.2M8.5 6.75H8.7M11 6.75H11.2M6.5 12.5H13M6.5 15.5H17'),
    'phone': ('Telefon', 'M7.5 2.5H16.5A1.5 1.5 0 0 1 18 4V20A1.5 1.5 0 0 1 16.5 21.5H7.5A1.5 1.5 0 0 1 6 20V4'
                         'A1.5 1.5 0 0 1 7.5 2.5ZM10.5 5H13.5M11 18.8H13'),
    'laptop': ('Noutbuk', 'M5 5H19V15H5ZM5 15L2.5 18.5H21.5L19 15M9 8.5L7.5 10L9 11.5M15 8.5L16.5 10L15 11.5'),
    'trophy': ('Kubok', 'M7 3.5H17V9A5 5 0 0 1 7 9ZM7 5H4.5V7A3 3 0 0 0 7.3 10M17 5H19.5V7A3 3 0 0 1 16.7 10'
                        'M12 14V17.5M9 17.5H15V20.5H9Z'),
    'medal': ('Medal', 'M8 2.5L10.5 8.5M16 2.5L13.5 8.5M8 2.5H16M18 14.5A6 6 0 1 1 6 14.5A6 6 0 1 1 18 14.5Z'
                       'M12 11.5L12.9 13.6L15.1 13.8L13.4 15.3L13.9 17.5L12 16.3L10.1 17.5L10.6 15.3L8.9 13.8L11.1 13.6Z'),
    'cap': ("Bitiruv qalpog'i", 'M12 4L22 9L12 14L2 9ZM6 11V16C6 17.7 8.7 19 12 19C15.3 19 18 17.7 18 16V11M22 9V15'),
    'book': ('Kitob', 'M12 6C10 4.5 6.5 4 3 4.5V18.5C6.5 18 10 18.5 12 20C14 18.5 17.5 18 21 18.5V4.5'
                      'C17.5 4 14 4.5 12 6ZM12 6V20'),
    'bulb': ("G'oya", 'M9 17.5H15M10 20.5H14M9 17.5C9 15.5 6.5 14 6.5 10A5.5 5.5 0 0 1 17.5 10C17.5 14 15 15.5 15 17.5'
                      'M12 1.5V2.5M4.2 4.2L4.9 4.9M19.8 4.2L19.1 4.9'),
    'mic': ('Mikrofon', 'M12 2.5A3 3 0 0 1 15 5.5V11A3 3 0 0 1 9 11V5.5A3 3 0 0 1 12 2.5Z'
                        'M5.5 10.5V11A6.5 6.5 0 0 0 18.5 11V10.5M12 17.5V21M8.5 21H15.5'),
    'wave': ("Ovoz to'lqini", 'M3 10V14M6.5 7V17M10 3.5V20.5M13.5 8V16M17 5.5V18.5M20.5 10V14'),
    'chip': ('AI chip', 'M7 7H17V17H7ZM10 10H14V14H10ZM9.5 3V7M14.5 3V7M9.5 17V21M14.5 17V21'
                        'M3 9.5H7M3 14.5H7M17 9.5H21M17 14.5H21'),
    'spark': ('AI uchqun', 'M12 2.5C12.6 8 14 9.4 21.5 12C14 14.6 12.6 16 12 21.5C11.4 16 10 14.6 2.5 12'
                           'C10 9.4 11.4 8 12 2.5ZM19 2.5V6.5M17 4.5H21'),
    'globe': ('Globus', 'M21.5 12A9.5 9.5 0 1 1 2.5 12A9.5 9.5 0 1 1 21.5 12ZM2.5 12H21.5'
                        'M12 2.5C8.5 6 8.5 18 12 21.5M12 2.5C15.5 6 15.5 18 12 21.5'),
    'server': ('Server', 'M4 4H20V10H4ZM4 14H20V20H4ZM7.5 7H7.7M7.5 17H7.7M11 7H16.5M11 17H16.5M12 10V14'),
    'database': ("Ma'lumotlar bazasi", 'M4 6C4 4 7.6 2.8 12 2.8C16.4 2.8 20 4 20 6C20 8 16.4 9.2 12 9.2C7.6 9.2 4 8 4 6Z'
                                       'M4 6V18C4 20 7.6 21.2 12 21.2C16.4 21.2 20 20 20 18V6'
                                       'M4 12C4 14 7.6 15.2 12 15.2C16.4 15.2 20 14 20 12'),
    'chart': ("O'sish grafigi", 'M3.5 3.5V20.5H20.5M7 16L11 11.5L14 14L20 6.5M16.5 6.5H20V10'),
    'checklist': ('Test / imtihon', 'M5 3.5H19V20.5H5ZM8 8L9.2 9.2L11.2 7M13.5 8.2H16.5M8 13L9.2 14.2L11.2 12'
                                    'M13.5 13.2H16.5M8 17.5H16.5'),
    'target': ('Nishon', 'M21.5 12A9.5 9.5 0 1 1 2.5 12A9.5 9.5 0 1 1 21.5 12ZM17.5 12A5.5 5.5 0 1 1 6.5 12'
                         'A5.5 5.5 0 1 1 17.5 12ZM13.5 12A1.5 1.5 0 1 1 10.5 12A1.5 1.5 0 1 1 13.5 12Z'),
    'flag': ('Bayroq', 'M5 21.5V3M5 4C8 2.5 10.5 5.5 13.5 4.5C15.5 3.8 17 3.5 19.5 4.5V13C17 12 15.5 12.3 13.5 13'
                       'C10.5 14 8 11 5 12.5'),
    'mountain': ("Cho'qqi", 'M2 20.5L9 7.5L13 14L15.5 10.5L22 20.5ZM9 7.5V3L12.5 4.5L9 6'),
    'people': ('Jamoa', 'M15 7.5A3 3 0 1 1 9 7.5A3 3 0 1 1 15 7.5ZM5.5 20.5C5.5 16.5 8.4 14 12 14C15.6 14 18.5 16.5 18.5 20.5'
                        'M6.6 9.2A1.8 1.8 0 1 1 3 9.2A1.8 1.8 0 1 1 6.6 9.2ZM1.5 18.5C1.5 16 3 14.3 5.2 14'
                        'M21 9.2A1.8 1.8 0 1 1 17.4 9.2A1.8 1.8 0 1 1 21 9.2ZM22.5 18.5C22.5 16 21 14.3 18.8 14'),
    'heart': ('Yurak', 'M12 20.5C5 15.5 2.5 12 2.5 8.5C2.5 5.5 4.8 3.5 7.3 3.5C9.2 3.5 11 4.6 12 6.5'
                       'C13 4.6 14.8 3.5 16.7 3.5C19.2 3.5 21.5 5.5 21.5 8.5C21.5 12 19 15.5 12 20.5Z'),
    'star': ('Yulduz', 'M12 3L14.35 9.26L21.04 9.56L15.8 13.74L17.58 20.19L12 16.5L6.42 20.19L8.2 13.74'
                       'L2.96 9.56L9.65 9.26Z'),
    'shield': ('Xavfsizlik', 'M12 2.5L20 5.5V11.5C20 16.5 16.5 20 12 21.5C7.5 20 4 16.5 4 11.5V5.5ZM8.5 12L11 14.5L15.5 9.5'),
    'gear': ('Mexanizm', 'M15.2 12A3.2 3.2 0 1 1 8.8 12A3.2 3.2 0 1 1 15.2 12ZM18.5 12A6.5 6.5 0 1 1 5.5 12'
                         'A6.5 6.5 0 1 1 18.5 12ZM12 2.5V5.5M12 18.5V21.5M2.5 12H5.5M18.5 12H21.5'
                         'M5.3 5.3L7.4 7.4M16.6 16.6L18.7 18.7M18.7 5.3L16.6 7.4M7.4 16.6L5.3 18.7'),
    'chat': ('Suhbat', 'M4 4.5H20A1.5 1.5 0 0 1 21.5 6V15A1.5 1.5 0 0 1 20 16.5H11L6.5 20.5V16.5H4'
                       'A1.5 1.5 0 0 1 2.5 15V6A1.5 1.5 0 0 1 4 4.5ZM7.5 9H16.5M7.5 12H13.5'),
    'camera': ('Kamera', 'M3 7.5H7.5L9 5H15L16.5 7.5H21V19H3ZM16 13A4 4 0 1 1 8 13A4 4 0 1 1 16 13Z'),
    'building': ('Universitet binosi', 'M2.5 9L12 3L21.5 9ZM5.5 9V18M9.8 9V18M14.2 9V18M18.5 9V18M3 18H21M2 21H22'),
    'calendar': ('Taqvim', 'M3.5 5.5H20.5V20.5H3.5ZM3.5 10H20.5M8 3V7.5M16 3V7.5M7.5 14H7.7M12 14H12.2M16.5 14H16.7'
                           'M7.5 17.3H7.7M12 17.3H12.2'),
    'cake': ('Yubiley torti', 'M4 20.5H20V13H4ZM4 16.5C6 18 8 15 10 16.5C12 18 14 15 16 16.5C17.5 17.6 19 16.5 20 16.5'
                              'M7.5 13V9.5M12 13V9.5M16.5 13V9.5M7.5 7.5V6.5M12 7.5V6.5M16.5 7.5V6.5'),
    'pen': ('Qalam', 'M4 20L5 15.5L16.5 4A2.5 2.5 0 0 1 20 7.5L8.5 19ZM14.5 6L18 9.5M4 20H20'),
    'cloud': ('Bulut', 'M7 18.5A4.5 4.5 0 0 1 6.5 9.6A6 6 0 0 1 18 9A4.8 4.8 0 0 1 17.5 18.5Z'),
    'bot': ('Robot / bot', 'M5 8.5H19V19H5ZM12 8.5V5M13.3 3.7A1.3 1.3 0 1 1 10.7 3.7A1.3 1.3 0 1 1 13.3 3.7Z'
                           'M9 12.5V14M15 12.5V14M9.5 16.5H14.5M2.5 12V16M21.5 12V16'),
    # The three logos (durov, uzexam, plane) are FILLED — see FILLED below: every sub-path is closed and the inside
    # of the shape is strewn with stars too.
    # Pavel Durov's emblem, drawn over the picture the owner sent (2026-11-30): silhouette, lit face, brow and eye,
    # cheek light, collar. Filled even-odd, so the emblem's black is stars and its lit face stays empty sky.
    'durov': ('Durov logotipi',
              'M5.4 11.3C5 9.6 4.9 7.4 5.3 5.6C5.6 4.2 6.3 3.1 7.3 2.4L6.1 2.5L8 1.45C9.3 0.9 11 0.9 12.2 1.35'
              'L12.6 2C13.2 1.7 13.8 2 14.3 2.4C15.5 3.4 16.2 4.6 16.6 6L17.45 8.2L17.05 8'
              'C17.4 9.8 17.3 11.4 17 12.3C16.8 12.8 16.4 13.2 16.1 13.5L15.95 16.3C16.5 16.8 16.8 17.8 17.2 18.8'
              'C18.2 19 19.2 19.4 19.6 19.9C18.4 22 15.2 23 11.9 23C8.6 23 5.6 22.2 4.5 20.9L6.4 19.95L8 18.15L8 17'
              'C7.6 16 7 14.4 6.4 13C6.1 12.3 5.8 11.6 5.6 10.9ZM7.2 7.2L7.15 8.5L8.05 6.85L8.2 7.3L9.45 5.45'
              'L8.95 6.55C10.3 6.4 11.6 6.9 12.4 7.9C12.8 8.5 12.7 9 12 9.35C11.4 9.6 10.9 9.7 10.75 9.95'
              'C10.55 10.8 10.7 12.2 10.75 13.2L10.15 13.75L10.55 14.1L10.5 14.6L11 14.75L9 15.35L11.05 15.5'
              'C10.6 15.9 10.2 16 10.15 16.25C10.5 16.7 11 16.9 11.45 17.15C11.3 17.7 10.8 18 10.4 18'
              'C9.3 17.8 8.4 16.9 7.9 16.1C7.5 15 7.3 14.2 6.85 13.3C6.4 12 6.3 9.6 6.45 8.6'
              'C6.6 7.9 6.9 7.5 7.2 7.2ZM7.2 10.1C8 9.7 9.1 9.75 9.75 10.6C9.3 10.95 9 11.1 8.6 11.15'
              'C8.2 11.15 8 11 7.85 10.75L7.15 11L7.7 10.4ZM11.9 10.6C12.4 10.6 12.6 11.2 13.2 11.25L14.1 11.25'
              'C14.6 11.5 14.6 12.1 13.9 12.55L12.6 13.35C12 12.6 11.85 11.6 11.9 10.6ZM8.65 17.75'
              'C9.6 18.5 10.6 18.8 11.7 19.1L11.25 19.95L11.4 20.75C10.6 20.9 9.7 20.9 9.25 20.25Z'),
    # UzExam's mark: the thick U whose right arm is an arrow, the dot above it, four lines of a sheet inside
    'uzexam': ('UzExam belgisi',
              'M3.4 5.5V14.2A8.1 8.1 0 0 0 19.6 14.2V7.3H21.3L17.35 3.6L13.4 7.3H15.1V14.2A3.6 3.6 0 0 1 7.9 14.2'
              'V5.5ZM21 2.7A1 1 0 1 1 19 2.7A1 1 0 1 1 21 2.7ZM9.55 9.75H13.45A0.45 0.45 0 0 1 13.45 10.65H9.55'
              'A0.45 0.45 0 0 1 9.55 9.75ZM9.55 11.55H13.45A0.45 0.45 0 0 1 13.45 12.45H9.55'
              'A0.45 0.45 0 0 1 9.55 11.55ZM9.55 13.35H13.45A0.45 0.45 0 0 1 13.45 14.25H9.55'
              'A0.45 0.45 0 0 1 9.55 13.35ZM9.55 15.15H13.45A0.45 0.45 0 0 1 13.45 16.05H9.55'
              'A0.45 0.45 0 0 1 9.55 15.15Z'),
    'gift': ("Sovg'a qutisi", 'M4 10.5H20V20.5H4ZM3 7H21V10.5H3ZM12 7V20.5'
                              'M12 7C10.5 3.2 6 3 7 5.6C7.6 7 10 7 12 7C14 7 16.4 7 17 5.6C18 3 13.5 3.2 12 7'),
    # the plane of Telegram's logo, with its fold
    'plane': ('Telegram samolyotchasi',
              'M2.4 11.2L20.3 3.7C21.3 3.3 22.1 3.9 21.9 4.9L19.6 19.2C19.4 20.4 18.4 20.8 17.5 20.1L10.9 15.2'
              'C10.4 14.8 10.4 14.4 10.8 14L16.9 8.3C17.4 7.9 17.1 7.4 16.6 7.7L7.6 13.3C7.2 13.5 6.9 13.6 6.5 13.5'
              'L2.9 12.4C1.9 12.1 1.8 11.5 2.4 11.2Z'),
    'planet': ('Sayyora', 'M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12ZM4.5 15.5C1 17.5 2 19.5 6.5 18.5'
                          'C10.5 17.6 16 14.8 19.5 11.5C22.5 8.6 22.5 6.3 19.5 6.8'),
    'key': ('Kalit', 'M12.5 8A4.5 4.5 0 1 1 3.5 8A4.5 4.5 0 1 1 12.5 8ZM11.2 11.2L20.5 20.5M16.5 16.5L19 14M19 19L21 17'),
    'clock': ('Soat', 'M21.5 12A9.5 9.5 0 1 1 2.5 12A9.5 9.5 0 1 1 21.5 12ZM12 6.5V12L16 14.5'),
}

# Logos: besides the outline, the inside of the shape gets stars (starfield.js fills the same path, even-odd).
# A bare outline of a logo reads as a tangle of lines; as a mass it reads as the logo. Every sub-path must be closed.
FILLED = frozenset({'durov', 'uzexam', 'plane'})

# What a post with an empty field is about, read off its category, tags and title (any language).
KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ('durov', ('durov', 'дуров')),
    ('trophy', ('hackathon', 'xakaton', 'хакатон', "g'olib", 'tanlov', 'award', 'mukofot', 'побед')),
    ('cake', ('yubiley', 'yillik', 'anniversary', 'юбилей')),
    ('rocket', ('ishga tush', 'launch', 'запуск', 'startup', 'startap', 'стартап')),
    ('browser', ('portfolio', 'sayt', 'website', 'сайт')),
    ('phone', ('flutter', 'mobil', 'android', 'ios', 'мобильн')),
    ('mic', ('ovoz', 'voice', 'голос')),
    ('spark', ("sun'iy", 'искусствен', 'llm', 'claude', 'gpt', 'neyro')),
    ('uzexam', ('uzexam',)),
    ('checklist', ('imtihon', 'exam', 'экзамен', 'dtm', 'ielts')),
    ('cap', ('akademiya', 'academy', 'академ', 'universitet', 'университет', 'talaba', 'student', 'студент')),
    ('book', ("ta'lim", 'education', 'образован', "o'qish", 'kurs', 'course')),
    ('bulb', ("g'oya", 'idea', 'идея', 'innovat', 'инновац')),
    ('chart', ('statistika', 'analitika', 'статистик', 'аналитик', "o'sish", 'growth')),
    ('plane', ('telegram', 'телеграм')),
    ('gift', ('nft', "sovg'a", 'gift', 'подарок')),
    ('server', ('server', 'backend', 'devops', 'django', 'сервер')),
    ('shield', ('xavfsizlik', 'security', 'безопасност')),
    ('people', ('jamoa', 'team', 'команд')),
    ('planet', ('kelajak', 'future', 'будущ')),
    ('code', ('dastur', 'програм', 'code', 'kod', 'python', 'developer')),
)
DEFAULT_KEYS = ('code', 'spark', 'planet')


def motif_choices() -> list[tuple[str, str]]:
    return [(key, label) for key, (label, _path) in MOTIFS.items()]


def parse(value: str) -> list[str]:
    """The field's tokens in order: trimmed, without empties and repeats, at most MAX_SHAPES."""
    tokens: list[str] = []
    for raw in (value or '').split(','):
        token = raw.strip()
        if token and token not in tokens:
            tokens.append(token)
    return tokens[:MAX_SHAPES]


def _guess(post) -> list[str]:
    parts = [post.title or '', post.slug or '']
    if post.category_id:
        parts += [post.category.name or '', post.category.slug or '']
    parts += [tag.name or '' for tag in post.tags.all()]
    text = ' '.join(parts).lower().replace('‘', "'").replace('’', "'").replace('ʻ', "'")
    matched = [key for key, words in KEYWORDS if any(word in text for word in words)][:5]
    padding = [key for key in DEFAULT_KEYS if key not in matched]
    return matched + padding[:max(0, 3 - len(matched))]


def _shape(token: str) -> dict:
    key = token.lower()
    if key not in MOTIFS:
        return {'text': token[:MAX_WORD_LENGTH]}
    return {'d': MOTIFS[key][1], 'fill': True} if key in FILLED else {'d': MOTIFS[key][1]}


def shapes_for(post) -> list[dict]:
    """What the page hands to starfield.js: `{'d': path}` for a motif (with `'fill': True` for a logo), `{'text': word}`
    for anything else."""
    return [_shape(token) for token in parse(post.star_motifs) or _guess(post)]
