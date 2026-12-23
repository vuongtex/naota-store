'use strict';

/**
 * A failure written for the shop owner.
 * fate 'untouched': whatever was asked certainly did not happen.
 * fate 'unknown': Pancake may have done it before the line went dead.
 * advised: the message already says what to do next, so nobody should add to it.
 */
class Trouble extends Error {
  constructor(message, { fate = 'untouched', status = 0, advised = false } = {}) {
    super(message);
    this.fate = fate;
    this.status = status;
    this.advised = advised;
  }
}

module.exports = { Trouble };
