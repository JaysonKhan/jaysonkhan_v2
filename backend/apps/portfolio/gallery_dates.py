"""The day a gallery frame was taken, written the way the owner writes it in each language.

Django's own date formats cannot do this: xo is not a Django locale, and its wording is the owner's.
"""
_LATIN = ('yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr')
_RU = ('января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября',
       'декабря')
_EN = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
       'December')


def day_text(day, lang):
    month = day.month - 1
    if lang == 'ru':
        return f'{day.day} {_RU[month]} {day.year}'
    if lang == 'en':
        return f'{_EN[month]} {day.day}, {day.year}'
    if lang == 'uz':
        return f'{day.year}-yil {day.day}-{_LATIN[month]}'
    return f'{day.year} {day.day}-{_LATIN[month]}'


def year_text(day, lang):
    return str(day.year) if lang in ('ru', 'en') else f'{day.year}-yil'
