// The gallery in IndexedDB: { key, time, mode, width, height, missing, flags, png (Blob) }
const wait = r => new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });

let db;
function open() {
  return db ??= new Promise((res, rej) => {
    const r = indexedDB.open('sstv', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('pictures', { keyPath: 'key' });
    r.onsuccess = () => res(r.result);
    r.onerror = () => { db = undefined; rej(r.error); };
  });
}
async function run(mode, f) {
  const t = (await open()).transaction('pictures', mode);
  const done = new Promise((res, rej) => { t.oncomplete = res; t.onerror = t.onabort = () => rej(t.error); });
  const out = await wait(f(t.objectStore('pictures')));
  await done;
  return out;
}

export const put = rec => run('readwrite', s => s.put(rec));
export const putAll = recs => run('readwrite', s => recs.map(r => s.put(r)).at(-1));          // one transaction: all or none
export const remove = keys => run('readwrite', s => keys.map(k => s.delete(k)).at(-1));
export const all = async () => (await run('readonly', s => s.getAll())).sort((a, b) => b.time - a.time);

const two = n => String(n).padStart(2, '0');
export function fileName(rec) {
  const d = new Date(rec.time);
  return `sstv-${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}-${two(d.getHours())}${two(d.getMinutes())}${two(d.getSeconds())}-${rec.mode}.png`;
}
