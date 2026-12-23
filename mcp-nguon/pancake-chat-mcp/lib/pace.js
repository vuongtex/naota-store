'use strict';

const { Trouble } = require('./trouble');

const LANES = 5;
const REST_MS = 1050;

/**
 * Pancake counts calls when they ARRIVE, which we cannot see. We do know a call has arrived once it
 * is answered, so a lane reopens a full second after its answer. Any six calls in a row then span
 * more than a second at Pancake's end, however uneven the network is.
 */
class Pace {
  constructor() {
    this.openAt = new Array(LANES).fill(0);
    this.pausedUntil = 0;
    this.waiting = [];
    this.timer = null;
  }

  /** Resolves to a function the caller must run when its call is over. */
  enter(deadline) {
    return new Promise((resolve, reject) => {
      const place = { resolve };
      place.alarm = setTimeout(() => {
        this.waiting = this.waiting.filter((other) => other !== place);
        reject(new Trouble('Đang có quá nhiều việc xếp hàng nên lệnh này chưa được gọi. Hãy thử lại sau ít phút.'));
      }, Math.max(0, deadline - Date.now()));
      this.waiting.push(place);
      this.admit();
    });
  }

  /** Pancake said "too many": nobody starts before `ms` have passed. */
  pause(ms) {
    this.pausedUntil = Math.max(this.pausedUntil, Date.now() + ms);
  }

  admit() {
    clearTimeout(this.timer);
    while (this.waiting.length) {
      const soonest = Math.min(...this.openAt);
      const wait = Math.max(soonest, this.pausedUntil) - Date.now();
      if (wait > 0) {
        // Infinity: all lanes are busy, and leaving one calls admit() again.
        if (wait !== Infinity) this.timer = setTimeout(() => this.admit(), wait);
        return;
      }
      const lane = this.openAt.indexOf(soonest);
      this.openAt[lane] = Infinity;
      const place = this.waiting.shift();
      clearTimeout(place.alarm);
      place.resolve(() => {
        this.openAt[lane] = Date.now() + REST_MS;
        this.admit();
      });
    }
  }
}

module.exports = { Pace };
