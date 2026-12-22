# pancake-chat-mcp

A small MCP server, written for NAOTA, that works with the inbox of one Pancake page (pages.fm).

## What it needs

- Node.js 18 or newer. No npm dependencies. Runs over stdio.
- Two environment variables: `PANCAKE_PAGE_ID` and `PANCAKE_PAGE_ACCESS_TOKEN`.
  The token is in Pancake under page Settings > Tools and does not expire.
- It only ever calls `https://pages.fm` (Pancake's public Page API).

## Tools

| Group | Tools |
| --- | --- |
| Read | conversations, messages, customers, tags, posts, staff, and statistics for the page, tags, staff and customer engagement |
| Write | add or remove a tag, mark read or unread, assign to staff, add a note to a customer |
| Send (reaches real customers) | send a text reply, send local images |

Images must be local jpg, png, gif or webp files of at most 10 MB. The file type is checked from its first bytes,
and all files are checked before anything is uploaded.

## Packing

`python tools/mcp_dong_goi.py pancake-chat-mcp` builds `mcp/pancake-chat-mcp-<version>.tgz` from this folder.
