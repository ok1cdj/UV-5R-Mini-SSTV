// The little that unit.html needs of a test runner: tests run in their order, results go to the page and to window.results.
const list = document.getElementById('list');
const show = v => JSON.stringify(v, (k, x) => ArrayBuffer.isView(x) ? { [x.constructor.name]: [...x] } : x);

export const assert = {
  ok(v, why = '') { if (!v) throw new Error('not so: ' + why); },
  equal(a, b, why = '') { if (!Object.is(a, b)) throw new Error(`${a} is not ${b} ${why}`); },
  notEqual(a, b, why = '') { if (Object.is(a, b)) throw new Error(`the same: ${why}`); },
  deepEqual(a, b, why = '') { const x = show(sorted(a)), y = show(sorted(b)); if (x !== y) throw new Error(`${x.slice(0, 300)} is not ${y.slice(0, 300)} ${why}`); },
  throws(f, type) { try { f(); } catch (e) { if (e instanceof type) return; throw e; } throw new Error('did not throw'); },
};
function sorted(v) {                     // an object's keys in one order
  if (Array.isArray(v)) return v.map(sorted);
  if (!v || typeof v !== 'object' || ArrayBuffer.isView(v)) return v;
  return Object.fromEntries(Object.keys(v).sort().map(k => [k, sorted(v[k])]));
}

const tests = [];
export const test = (name, run) => tests.push([name, run]);
export async function runAll() {
  const results = [];
  for (const [name, run] of tests) {
    let error = null;
    try { await run(); } catch (e) { error = String(e.message || e); }
    results.push({ name, error });
    const li = list.appendChild(document.createElement('li'));
    li.textContent = (error ? 'FAIL ' : 'ok ') + name + (error ? ': ' + error : '');
    li.className = error ? 'bad' : '';
  }
  document.title = `${results.filter(r => r.error).length} failures`;
  window.results = results;
}

export async function load(name) {       // a file beside this one
  const r = await fetch(new URL(name, import.meta.url));
  if (!r.ok) throw new Error(name + ': ' + r.status);
  return new Uint8Array(await r.arrayBuffer());
}
