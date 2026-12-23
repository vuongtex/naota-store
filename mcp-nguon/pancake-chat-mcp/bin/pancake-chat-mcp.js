#!/usr/bin/env node
'use strict';

const { version } = require('../package.json');
const { Pancake } = require('../lib/pancake');
const { Toolbox } = require('../lib/toolbox');
const { serve } = require('../lib/wire');

const page = new Pancake({
  pageId: process.env.PANCAKE_PAGE_ID,
  token: process.env.PANCAKE_PAGE_ACCESS_TOKEN,
  testBase: process.env.PANCAKE_API_BASE,
});

serve({
  name: 'pancake-chat-mcp',
  version,
  toolbox: new Toolbox(page),
  input: process.stdin,
  output: process.stdout,
});
