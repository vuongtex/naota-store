"""What the assistant can do on a connected Zalo account beyond plain text.

Importing a module below declares its tools. A new tool: a function under `@tool`, plus its name in plugin.yaml.
"""

from .anh import gui, xem  # noqa: F401
from .ban_be import loi_moi, ten_goi_nho, tim_nguoi  # noqa: F401
from .khung.so_tool import register_all  # noqa: F401
from .nhom import bang_tin, goi_ten, hen_va_hoi  # noqa: F401
