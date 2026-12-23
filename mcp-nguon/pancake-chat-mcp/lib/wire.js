'use strict';

// Newest first: the first one is offered when the client asks for something else.
const PROTOCOLS = ['2025-06-18', '2024-11-05'];
const NEWLINE = 0x0a;

const fault = (code, message) => ({ error: { code, message } });

/**
 * Splits bytes, not text, at "\n". Text helpers also split at U+2028 and U+2029, which customers'
 * messages may contain, and would break a character whose bytes arrive in two reads.
 */
function eachLine(input, onLine) {
  let held = [];
  input.on('data', (chunk) => {
    let from = 0;
    for (let at = chunk.indexOf(NEWLINE); at !== -1; at = chunk.indexOf(NEWLINE, from)) {
      onLine(Buffer.concat([...held, chunk.subarray(from, at)]).toString('utf8'));
      held = [];
      from = at + 1;
    }
    if (from < chunk.length) held.push(chunk.subarray(from));
  });
  input.on('end', () => {
    if (held.length) onLine(Buffer.concat(held).toString('utf8'));
  });
}

function serve({ name, version, toolbox, input, output }) {
  const answers = {
    initialize: ({ protocolVersion: asked }) => ({
      result: {
        protocolVersion: PROTOCOLS.includes(asked) ? asked : PROTOCOLS[0],
        capabilities: { tools: {} },
        serverInfo: { name, version },
        instructions: 'Kết nối này phục vụ đúng một trang trên Pancake. Lấy mã từ công cụ danh sách trước, đừng tự đoán mã. ' +
          'Hai công cụ pancake_send_* gửi thẳng tới khách thật.',
      },
    }),
    ping: () => ({ result: {} }),
    'tools/list': () => ({ result: { tools: toolbox.list() } }),
    'tools/call': async ({ name: tool, arguments: given }) => {
      if (typeof tool !== 'string' || !toolbox.has(tool)) return fault(-32602, 'Không có công cụ này.');
      return { result: await toolbox.use(tool, given) };
    },
  };

  function say(id, answer) {
    // Legal inside JSON, but some readers end a line at them. Escaped, they mean exactly the same.
    const frame = JSON.stringify({ jsonrpc: '2.0', id, ...answer })
      .replaceAll('\u2028', '\\u2028')
      .replaceAll('\u2029', '\\u2029');
    output.write(`${frame}\n`);
  }

  async function hear(line) {
    if (!line.trim()) return;
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      say(null, fault(-32700, 'Dòng nhận được không phải JSON.'));
      return;
    }
    const isObject = message !== null && typeof message === 'object' && !Array.isArray(message);
    const { id, method, params } = isObject ? message : {};
    const idFits = typeof id === 'string' || typeof id === 'number';

    if (typeof method !== 'string') {
      // An answer to a question we never asked needs no reply.
      if (isObject && ('result' in message || 'error' in message)) return;
      say(idFits ? id : null, fault(-32600, 'Yêu cầu không đúng dạng JSON-RPC 2.0.'));
    } else if (id === undefined) {
      // A notification. Nothing we do can be asked for this way, least of all sending a message.
    } else if (!idFits) {
      say(null, fault(-32600, 'Trường id phải là chữ hoặc số.'));
    } else if (!Object.hasOwn(answers, method)) {
      say(id, fault(-32601, 'Không hỗ trợ lệnh này.'));
    } else if (params !== undefined && (params === null || typeof params !== 'object')) {
      say(id, fault(-32602, 'Trường params phải là một đối tượng.'));
    } else {
      say(id, await answers[method](params || {}));
    }
  }

  // Each line runs on its own, so a ping is answered while a slow call is still out.
  // When the input ends nothing keeps the process alive except calls still running.
  eachLine(input, hear);
  // The client is gone: there is nobody left to answer, and more calls could still reach customers.
  output.on('error', () => process.exit(0));
}

module.exports = { serve };
