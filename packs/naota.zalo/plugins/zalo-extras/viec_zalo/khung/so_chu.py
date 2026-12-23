"""Comparing names the way a Vietnamese shop owner types them: no accents, any case, loose spaces."""

import unicodedata


def _plain(char):
    """One character without accent or case; '' for marks that only decorate the character before."""
    kept = [
        part
        for part in unicodedata.normalize('NFKD', char.casefold())
        if not unicodedata.category(part).startswith('M') and unicodedata.category(part) != 'Cf'
    ]
    return ''.join(kept).replace('đ', 'd')


class Flat:
    """A text in plain letters that still knows where each letter sat in the original."""

    def __init__(self, text):
        self.source, letters, places = text, [], []
        for place, char in enumerate(text):
            shown = (char if char == '\n' else ' ') if char.isspace() else _plain(char)
            if shown == ' ' and letters and letters[-1] == ' ':
                continue
            for letter in shown:
                letters.append(letter)
                places.append(place)
        self.letters, self.places = ''.join(letters), places

    def end_after(self, index):
        """Original position just past letter `index`, decorating marks included."""
        end = self.places[index] + 1
        while end < len(self.source) and not self.source[end].isspace() and not _plain(self.source[end]):
            end += 1
        return end

    def ends_a_word(self, stop):
        """Is letters[:stop] cut where a word ends, not in the middle of one?"""
        after = self.letters[stop : stop + 1]
        return not (self.letters[stop - 1].isalnum() and (after.isalnum() or after == '_'))


def flat(text):
    return ' '.join(Flat(str(text)).letters.split()).lstrip('@').strip()


def words(text):
    return ''.join(c if c.isalnum() else ' ' for c in flat(text)).split()


def holds(longer, shorter):
    """Do the words of `shorter` stand side by side in `longer`?"""
    size = len(shorter)
    return bool(size) and any(longer[i : i + size] == shorter for i in range(len(longer) - size + 1))
