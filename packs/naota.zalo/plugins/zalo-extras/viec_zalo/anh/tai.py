"""Fetching one photo from a link a stranger sent.

httpx does the travelling, and two checkpoints ride along: one sees every address before it is asked, redirects included,
the other meters what comes back. What arrived is judged afterwards, by its content.
"""

import asyncio
import re

import httpx
import image_gen

_REDIRECTS = 3
_PATIENCE = 90  # seconds for one photo, however slowly it drips in
_PRIVATE_ENDINGS = {'localhost', 'local', 'internal', 'lan', 'home', 'intranet', 'corp', 'arpa'}
# A public name: labels with dots between, the last one made of letters. That leaves out every way of writing an IP.
_PUBLIC_NAME = re.compile(r'(?:[a-z0-9_-]+\.)+(?:[a-z]{2,}|xn--[a-z0-9-]+)')


class NoPhoto(Exception):
    """Why this one photo could not be had."""


def on_public_web(url):
    host = url.raw_host.decode('ascii', 'replace').lower()
    if url.scheme != 'https' or url.userinfo or url.port not in (None, 443):
        return False
    return bool(_PUBLIC_NAME.fullmatch(host)) and host.rsplit('.', 1)[-1] not in _PRIVATE_ENDINGS


async def _address_checkpoint(request):
    if not on_public_web(request.url):
        raise NoPhoto('link ảnh không an toàn nên không mở')


def _too_heavy():
    return NoPhoto(f'ảnh nặng quá {image_gen.MAX_REF_BYTES // 1048576} MB')


class _Metered(httpx.AsyncByteStream):
    """A response body that refuses to grow past what ChatGPT can take."""

    def __init__(self, body):
        self.body, self.left = body, image_gen.MAX_REF_BYTES

    async def __aiter__(self):
        async for piece in self.body:
            self.left -= len(piece)
            if self.left < 0:
                raise _too_heavy()
            yield piece

    async def aclose(self):
        await self.body.aclose()


async def _size_checkpoint(response):
    # A packed body could swell after the meter, so only plain ones are taken (and only plain ones are asked for).
    if response.headers.get('content-encoding', 'identity').lower() != 'identity':
        raise NoPhoto('máy chủ ảnh trả dữ liệu nén lạ')
    response.stream = _Metered(response.stream)


# How each format opens: (where, bytes, extension).
_OPENINGS = (
    (0, b'\xff\xd8\xff', 'jpg'),
    (0, b'\x89PNG\r\n\x1a\n', 'png'),
    (0, b'GIF8', 'gif'),
    (8, b'WEBP', 'webp'),
)


def _is_writing(data):
    """Readable text: an error page or message in a photo's place."""
    head = data[:512]
    try:
        text = head.decode('utf-8')
    except UnicodeDecodeError as broken:
        if broken.start < len(head) - 3:  # further on it is only a letter cut in half by our own slice
            return False
        text = head[: broken.start].decode('utf-8')
    return all(char.isprintable() or char.isspace() for char in text)


def extension_of(data, label):
    """What the file is. Its content decides; the server's label is asked only about formats not in the table."""
    if not data:
        raise NoPhoto('máy chủ gửi về một file không có gì bên trong')
    for place, opening, extension in _OPENINGS:
        if data.startswith(opening, place):
            return extension
    named = re.fullmatch(r'image/(bmp|heic|heif|avif|jxl|tiff)', label.split(';')[0].strip().lower())
    if not named or _is_writing(data):
        raise NoPhoto('link không dẫn tới ảnh')
    return named[1]


async def _get(link):
    checkpoints = {'request': [_address_checkpoint], 'response': [_size_checkpoint]}
    async with httpx.AsyncClient(
        event_hooks=checkpoints,
        follow_redirects=True,
        max_redirects=_REDIRECTS,
        timeout=httpx.Timeout(30, connect=10),
        headers={'accept-encoding': 'identity'},
    ) as web:
        return await web.get(link)


async def fetch(link):
    """(bytes, extension) of the photo, or NoPhoto."""
    if not link:
        raise NoPhoto('tin này không kèm link ảnh')
    try:
        answer = await asyncio.wait_for(_get(link), _PATIENCE)
    except asyncio.TimeoutError:
        raise NoPhoto('máy chủ ảnh quá chậm') from None
    except httpx.TooManyRedirects:
        raise NoPhoto('link ảnh dẫn vòng qua nhiều nơi mà không tới ảnh') from None
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise NoPhoto(f'không tải được ({type(exc).__name__})') from None
    if answer.status_code != 200:
        raise NoPhoto(f'máy chủ ảnh trả mã {answer.status_code}, có thể link đã hết hạn')
    if len(answer.content) > image_gen.MAX_REF_BYTES:  # a transport that hands over the body whole passes the meter by
        raise _too_heavy()
    return answer.content, extension_of(answer.content, answer.headers.get('content-type', ''))
