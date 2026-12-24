// The link to the radio over Web Bluetooth: notifications in, and the connection brought back when it drops.
import { UUID_SERVICE, UUID_TX } from './protocol.js';

const within = (ms, p) => {
  let t;
  return Promise.race([p, new Promise((_, rej) => { t = setTimeout(() => rej(Object.assign(new Error('timeout'), { name: 'TimeoutError' })), ms); })]).finally(() => clearTimeout(t));
};

export const supported = () => !!globalThis.navigator?.bluetooth;

// What went wrong, as a key of the texts
export function reason(e) {
  const s = `${e?.name} ${e?.message}`.toLowerCase();
  if (/authenti|encrypt|authoriz|not permitted|pair/.test(s)) return 'errAuth';
  if (/no services|service.*not found|no characteristics/.test(s)) return 'errService';
  if (/notfounderror/.test(s)) return 'errNone';              // the chooser was closed, or nothing was in it
  if (/adapter|bluetooth.*(off|unavailable)|globally disabled/.test(s)) return 'errOff';
  return 'errLink';
}

// onState: 'connecting', 'connected', 'lost' (trying again), 'closed'
export class RadioLink {
  constructor({ onBytes, onState }) {
    this.onBytes = onBytes;
    this.onState = onState;
    this.wanted = false;
    this.value = e => { const v = e.target.value; this.onBytes(new Uint8Array(v.buffer, v.byteOffset, v.byteLength)); };
    this.gone = () => { if (this.wanted && this.up) this.#again(); };
  }
  // from a tap: the browser shows its list of radios
  async connect() {
    this.device = await navigator.bluetooth.requestDevice({ filters: [{ services: [UUID_SERVICE] }] });
    this.device.addEventListener('gattserverdisconnected', this.gone);
    this.wanted = true;
    this.onState('connecting');
    try { await this.#attach(); } catch (e) { this.close(); throw e; }
  }
  async #attach() {
    try {
      const gatt = await within(20000, this.device.gatt.connect());
      const service = await within(10000, gatt.getPrimaryService(UUID_SERVICE));
      const tx = await within(10000, service.getCharacteristic(UUID_TX));
      this.tx?.removeEventListener('characteristicvaluechanged', this.value);
      this.tx = tx;
      tx.addEventListener('characteristicvaluechanged', this.value);
      await within(30000, tx.startNotifications());
    } catch (e) {
      try { this.device.gatt.disconnect(); } catch { /* it was not connected */ }
      throw e;
    }
    if (!this.wanted) { this.device.gatt.disconnect(); return; }
    if (!this.device.gatt.connected) throw new Error('disconnected');
    this.up = true;
    this.onState('connected', this.device.name);
  }
  async #again() {
    this.up = false;
    this.onState('lost');
    for (let wait = 500; this.wanted; wait = Math.min(wait * 2, 8000)) {
      await new Promise(r => setTimeout(r, wait));
      if (!this.wanted) return;
      try { await this.#attach(); return; } catch { /* the next try */ }
    }
  }
  close() {
    const was = this.wanted;
    this.wanted = this.up = false;
    this.device?.removeEventListener('gattserverdisconnected', this.gone);
    this.tx?.removeEventListener('characteristicvaluechanged', this.value);
    this.tx = null;
    try { this.device?.gatt.disconnect(); } catch { /* it was not connected */ }
    if (was) this.onState('closed');
  }
}
