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
    # Pavel Durov's own emblem, traced from the picture the owner sent (2026-11-30): outline, face, eye, ear, collar
    'durov': ('Durov logotipi',
              'M9.6 1L10.5 1L11.3 1.1L12.3 1.4L12.5 1.7L12.6 2L13.1 1.9L13.5 1.9L14.9 2.9L15.9 4L16.3 5'
              'L16.6 6.1L17.4 8.2L17.1 8.1L17.3 9.2L17.1 12.1L16.8 12.6L16 13.5L15.8 16.3L16.4 16.8L17 18.4'
              'L17.2 18.8L18.9 19.3L19.6 19.8L19.5 20.1L19.2 20.5L18.5 21.1L17.8 21.6L16.5 22.2L14.5 22.8'
              'L12.2 23L9.3 22.9L7.3 22.4L5.2 21.6L4.4 20.9L4.7 20.6L6.3 20L8 18.1L8 16.9L7.5 16.2L7.1 14.7'
              'L5.9 12L5.7 11L5.6 10.9L5.4 11.1L5.3 11.1L5 7.6L5.1 6.6L5.4 5L6.2 3.4L6.6 2.9L7.2 2.5'
              'L6.3 2.5L6.3 2.4L8.1 1.4ZM9.2 5.6L9.3 5.8L9 6.3L9 6.6L10.1 6.5L11.1 6.7L11.6 7L12.3 7.6'
              'L12.7 8.4L12.6 8.9L12.3 9.2L10.9 9.7L10.6 10.3L10.6 11.8L10.7 13.1L10.7 13.3L10.2 13.7'
              'L10.2 13.9L10.5 14.1L10.5 14.6L10.6 14.7L10.9 14.6L11 14.9L10.3 15.2L9.1 15.3L9.1 15.4'
              'L9.9 15.5L10.9 15.5L11 15.7L10.8 15.8L10.4 15.9L10.1 16.2L10.5 16.6L10.8 16.8L11.5 17.2'
              'L11.1 17.8L10.6 18L10.3 18L9.3 17.6L8.4 16.7L7.7 15.7L7.4 14.2L6.8 13.2L6.5 12.1L6.4 8.6'
              'L6.7 7.9L6.9 7.6L7.2 7.3L7.2 8.4L8 7L8.1 6.9L8.1 7.1L8.2 7.1L8.6 6.4ZM8 9.8L9.1 9.9L9.3 10'
              'L9.7 10.6L9.6 10.7L9.2 11L9 11L8.8 10.8L8.6 11.1L8.3 11.1L8.1 11.1L7.8 10.7L7.2 10.9'
              'L7.7 10.3L7.2 10.1L7.6 9.8ZM12 10.5L12.2 10.5L12.5 10.8L12.9 10.8L12.7 11.1L12.9 11.2'
              'L14.1 11.2L14.4 11.5L14.4 12.1L13.9 12.5L12.6 13.3L12.3 13.1L11.9 12.1L11.8 11ZM8.7 17.8'
              'L8.8 17.8L9.3 18.2L10.1 18.6L11.6 19.1L11.7 19.4L11.2 19.9L11.3 20.3L11.3 20.8L10.1 20.8'
              'L9.6 20.6L9.2 20.2Z'),
    'uzexam': ('UzExam belgisi', 'M5 5.5V13A6 6 0 0 0 17 13V5.2M13.4 8.8L17 4.6L20.6 8.8'
                                 'M8.6 8.5H13.4M8.6 10.7H13.4M8.6 12.9H13.4M8.6 15.1H13.4'
                                 'M21.6 3.4A0.8 0.8 0 1 1 20 3.4A0.8 0.8 0 1 1 21.6 3.4Z'),
    'gift': ("Sovg'a qutisi", 'M4 10.5H20V20.5H4ZM3 7H21V10.5H3ZM12 7V20.5'
                              'M12 7C10.5 3.2 6 3 7 5.6C7.6 7 10 7 12 7C14 7 16.4 7 17 5.6C18 3 13.5 3.2 12 7'),
    'plane': ('Telegram samolyotchasi', 'M21.5 2.5L2.5 10.5L9.5 13.5L12.5 21ZM21.5 2.5L9.5 13.5'),
    'planet': ('Sayyora', 'M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12ZM4.5 15.5C1 17.5 2 19.5 6.5 18.5'
                          'C10.5 17.6 16 14.8 19.5 11.5C22.5 8.6 22.5 6.3 19.5 6.8'),
    'key': ('Kalit', 'M12.5 8A4.5 4.5 0 1 1 3.5 8A4.5 4.5 0 1 1 12.5 8ZM11.2 11.2L20.5 20.5M16.5 16.5L19 14M19 19L21 17'),
    'clock': ('Soat', 'M21.5 12A9.5 9.5 0 1 1 2.5 12A9.5 9.5 0 1 1 21.5 12ZM12 6.5V12L16 14.5'),
}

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


def shapes_for(post) -> list[dict]:
    """What the page hands to starfield.js: `{'d': path}` for a motif, `{'text': word}` for anything else."""
    tokens = parse(post.star_motifs) or _guess(post)
    return [{'d': MOTIFS[token.lower()][1]} if token.lower() in MOTIFS else {'text': token[:MAX_WORD_LENGTH]}
            for token in tokens]
