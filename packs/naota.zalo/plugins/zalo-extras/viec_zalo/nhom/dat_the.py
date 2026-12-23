"""Putting coloured name tags into a sentence. Pure text work, no Zalo here."""

from dataclasses import dataclass, field

from ..khung.so_chu import Flat, flat, holds, words


@dataclass
class Guest:
    """Someone to tag: the real name, and what the caller typed for them."""

    uid: str
    name: str
    typed: list = field(default_factory=list)

    def spellings(self):
        """Every way this person may stand after an @: the full name, what was typed, and any stretch of the real
        name around what was typed, so `@Tường Vy` is taken whole when only `tuong` was asked for."""
        ways = {flat(self.name), *map(flat, self.typed)}
        parts = flat(self.name).split(' ')
        for start in range(len(parts)):
            for stop in range(start + 1, len(parts) + 1):
                stretch = ' '.join(parts[start:stop])
                if any(holds(words(stretch), words(typed)) for typed in self.typed):
                    ways.add(stretch)
        return ways - {''}


def _units(text):
    """Length as Zalo counts it, in UTF-16 code units."""
    return len(text.encode('utf-16-le')) // 2


def _find_spots(text, guests, bystanders):
    """[(start, end, guest)] for each @name in `text` that means a guest. The longest name wins an @, even when it
    belongs to a group member nobody asked to tag: then that @ is left alone."""
    look = Flat(text)
    options = [(way, guest) for guest in guests for way in guest.spellings()]
    options += [(way, None) for way in bystanders if way]
    spots, seated = [], set()
    for index, letter in enumerate(look.letters):
        # An @ glued to the word before it is an email address, not a call.
        if letter != '@' or (index and look.letters[index - 1].isalnum()):
            continue
        fitting = [
            (len(way), guest)
            for way, guest in options
            if look.letters.startswith(way, index + 1) and look.ends_a_word(index + 1 + len(way))
        ]
        longest = max((size for size, _guest in fitting), default=0)
        guest = next((g for size, g in fitting if size == longest and g and g.uid not in seated), None)
        if guest:
            spots.append((look.places[index], look.end_after(index + longest), guest))
            seated.add(guest.uid)
    return spots


def seat(text, guests, bystanders=()):
    """The sentence as it will appear, plus `{uid, name, pos, len}` per tag."""
    spots = _find_spots(text, guests, bystanders)
    seated = {guest.uid for _start, _end, guest in spots}
    pieces = [piece for guest in guests if guest.uid not in seated for piece in (guest, ' ')]
    done = 0
    for start, end, guest in spots:
        pieces += [text[done:start], guest]
        done = end
    pieces.append(text[done:])

    built, tags = '', []
    for piece in pieces:
        if isinstance(piece, Guest):
            shown = '@' + piece.name
            tags.append({'uid': piece.uid, 'name': piece.name, 'pos': _units(built), 'len': _units(shown)})
            piece = shown
        built += piece
    return built, tags
