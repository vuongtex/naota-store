'use strict';

const { readArguments } = require('./arguments');
const { Trouble } = require('./trouble');

const ALL = [...require('./tools/look'), ...require('./tools/sort'), ...require('./tools/reply')];

// NAOTA stops listening after 120 seconds. An answer has to get there first.
const TIME_FOR_ONE_JOB = 100_000;
const LONGEST_TEXT = 60_000;

function published(tool) {
  return {
    name: tool.name,
    description: tool.about,
    inputSchema: {
      type: 'object',
      properties: tool.fields || {},
      required: tool.needs || [],
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: tool.level === 'read',
      destructiveHint: tool.level === 'danger',
      openWorldHint: true,
    },
  };
}

function shorten(text, less) {
  if (text.length <= LONGEST_TEXT) return text;
  const notice = `\n\n[Đã cắt bớt vì dữ liệu dài ${text.length} ký tự. Phần trên chưa đủ, đừng cộng số từ đó.` +
    `${less ? ` Muốn xem đủ: ${less}.` : ''}]`;
  // Do not leave half an emoji at the cut.
  return text.slice(0, LONGEST_TEXT - notice.length).replace(/[\uD800-\uDBFF]$/, '') + notice;
}

class Toolbox {
  constructor(page) {
    this.page = page;
    this.tools = new Map(ALL.map((tool) => [tool.name, { ...tool, card: published(tool) }]));
  }

  list() {
    return [...this.tools.values()].map((tool) => tool.card);
  }

  has(name) {
    return this.tools.has(name);
  }

  /** Never rejects: a failed job is still an answer the assistant can explain to the owner. */
  async use(name, given) {
    const tool = this.tools.get(name);
    const by = Date.now() + TIME_FOR_ONE_JOB;
    let text;
    let failed = false;
    try {
      const args = readArguments(tool.card.inputSchema, given, { lenient: tool.level === 'read' });
      text = await tool.run(args, { page: this.page, by });
    } catch (error) {
      failed = true;
      text = error instanceof Trouble ? error.message : `Lỗi trong phần kết nối Pancake: ${error.message}.`;
      // An unexpected fault says nothing about what already went out, so it counts as unknown too.
      if (error.fate !== 'untouched' && !error.advised && tool.doubt) text += ` ${tool.doubt}`;
    }
    // Hide first, cut second, or a cut through the token would leave half of it readable.
    text = shorten(this.page.hide(text), tool.less);
    return { content: [{ type: 'text', text }], ...(failed && { isError: true }) };
  }
}

module.exports = { Toolbox };
