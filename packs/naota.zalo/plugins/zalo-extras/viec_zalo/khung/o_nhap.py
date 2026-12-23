"""Input boxes. One object both tells the model what to send and checks what it sent."""

import json
import re


class Refusal(Exception):
    """A sentence for the owner explaining why the tool stopped."""


def clean_text(value):
    """Text as given, minus the two things no process argument can carry: NUL and broken surrogates."""
    return str(value).replace('\0', '').encode('utf-8', 'ignore').decode('utf-8')


def _is_blank(value):
    return value is None or (isinstance(value, str) and not value.strip()) or value in ([], {})


class Box:
    kind = 'string'

    def __init__(self, about, required=False, default=None, advice=''):
        self.about, self.required, self.default, self.advice = about, required, default, advice

    def schema(self):
        return {'type': self.kind, 'description': self.about}

    def read(self, name, value):
        if _is_blank(value):
            if self.required:
                raise self.wrong(f'Còn thiếu {name}.')
            return self.default
        return self.parse(name, value)

    def wrong(self, sentence):
        return Refusal(f'{sentence} {self.advice}'.strip())

    def parse(self, name, value):
        raise NotImplementedError


class Text(Box):
    """Free text, passed on untouched unless `tidy` (names and other one-line values)."""

    def __init__(self, about, most, least=1, tidy=False, **more):
        super().__init__(about, **more)
        self.most, self.least, self.tidy = most, least, tidy

    def parse(self, name, value):
        if isinstance(value, (dict, list, bool)):
            raise self.wrong(f'{name} phải là chữ.')
        text = clean_text(value)
        if self.tidy:
            text = ' '.join(text.split())
        if not text.strip():
            raise self.wrong(f'Còn thiếu {name}.')
        if len(text) > self.most:
            raise Refusal(f'{name} dài {len(text)} ký tự, tối đa {self.most}. Hãy viết ngắn lại.')
        if len(text.strip()) < self.least:
            raise Refusal(f'{name} cần ít nhất {self.least} ký tự.')
        return text


class Key(Box):
    """An id. Zalo ids do not fit a floating point number, so they stay text from end to end."""

    def __init__(self, about, shape=r'\d{1,30}', **more):
        super().__init__(about, **more)
        self.shape = re.compile(shape)

    def parse(self, name, value):
        if isinstance(value, float):
            raise self.wrong(f'{name} phải viết dạng chữ trong ngoặc kép, viết dạng số thì Zalo id bị sai đuôi.')
        text = clean_text(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ''
        if not self.shape.fullmatch(text):
            raise self.wrong(f"{name} '{str(value)[:60]}' không phải id Zalo.")
        return text


class Flag(Box):
    kind = 'boolean'
    YES = {'true', '1', 'yes', 'y', 'on', 'có', 'co', 'đúng', 'dung'}
    NO = {'false', '0', 'no', 'n', 'off', 'không', 'khong', 'sai'}

    def parse(self, name, value):
        word = str(value).strip().lower()
        if word in self.YES:
            return True
        if word in self.NO:
            return False
        raise self.wrong(f"{name} chỉ nhận true hoặc false, không hiểu '{word[:40]}'.")


class Whole(Box):
    """A whole number. `lenient` pulls it into range, since a wrong value there harms nobody."""

    kind = 'integer'

    def __init__(self, about, low, high, lenient=False, **more):
        super().__init__(about, **more)
        self.low, self.high, self.lenient = low, high, lenient

    def parse(self, name, value):
        try:
            number = None if isinstance(value, bool) else int(str(value).strip().removesuffix('.0'))
        except ValueError:
            number = None
        if self.lenient:
            return self.default if number is None else max(self.low, min(self.high, number))
        if number is None or not self.low <= number <= self.high:
            raise self.wrong(f'{name} phải là số nguyên từ {self.low} đến {self.high}.')
        return number


class OneOf(Box):
    def __init__(self, about, choices, **more):
        super().__init__(about, **more)
        self.choices = list(choices)
        self.kind = 'integer' if isinstance(self.choices[0], int) else 'string'

    def schema(self):
        return {**super().schema(), 'enum': self.choices}

    def parse(self, name, value):
        word = '' if isinstance(value, bool) else str(value).strip().lower().removesuffix('.0')
        for choice in self.choices:
            if str(choice) == word:
                return choice
        raise self.wrong(f"{name} chỉ nhận: {', '.join(map(str, self.choices))}.")


class Many(Box):
    """A list. A lone value counts as a list of one, and a list written as JSON text is unpacked."""

    kind = 'array'

    def __init__(self, about, item=None, split='', **more):
        super().__init__(about, **more)
        self.item, self.split = item or {'type': 'string'}, split

    def schema(self):
        return {**super().schema(), 'items': self.item}

    def parse(self, name, value):
        if isinstance(value, str):
            value = self._from_text(value)
        rows = value if isinstance(value, (list, tuple)) else [value]
        rows = [clean_text(r).strip() if isinstance(r, (str, int)) else r for r in rows if not _is_blank(r)]
        if not rows and self.required:
            raise self.wrong(f'Còn thiếu {name}.')
        return rows

    def _from_text(self, text):
        if text.lstrip().startswith('['):
            try:
                return json.loads(text)
            except ValueError:
                pass
        return re.split(self.split, text) if self.split else [text]
