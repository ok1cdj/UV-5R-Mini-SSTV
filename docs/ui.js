// The page: the live picture, the gallery and the log.
import { Parser, STATE, END } from './protocol.js';
import { Receiver, modeName, heightOf } from './image.js';
import { RadioLink, supported, reason } from './ble.js';
import * as store from './store.js';
import { t, language, switchLanguage } from './texts.js';

const $ = id => document.getElementById(id);
function texts() {                       // those that stay; the others are made anew by draw(), buttons() and gallery()
  document.documentElement.lang = language;
  document.title = t.title;
  for (const e of document.querySelectorAll('[data-t]')) e.textContent = t[e.dataset.t];
  $('picture').setAttribute('aria-label', t.pictureLabel);
  $('rail').setAttribute('aria-label', t.railLabel);
  $('language').textContent = t.other;
  $('language').lang = language === 'cs' ? 'en' : 'cs';
  $('help-text').replaceChildren(...t.helpText.flatMap(([title, items]) => {
    const h = document.createElement('h3'), ul = document.createElement('ul');
    h.textContent = title;
    ul.append(...items.map(s => {
      const li = document.createElement('li');
      if (typeof s === 'string') li.textContent = s;
      else {
        const a = document.createElement('a');
        [a.textContent, a.href] = s;
        a.target = '_blank';             // the link to the radio stays
        a.rel = 'noreferrer';
        li.append(a);
      }
      return li;
    }));
    return [h, ul];
  }));
}
texts();

/* ------------------------------------------------------------------ the log */
function log(text) {
  const li = document.createElement('li'), when = document.createElement('time');
  when.textContent = new Date().toLocaleTimeString(t.locale);
  li.append(when, text);
  $('log').prepend(li);
  while ($('log').children.length > 300) $('log').lastChild.remove();
}
let errorKey = null;
function error(key) {
  errorKey = key;
  $('error').hidden = !key;
  $('error').textContent = key ? t[key] : '';
}

/* ------------------------------------------------------------------ messages in */
let link = null, linkState = 'off', status = null, dirty = false, saved = false;
let loggedBad = 0, dropped = 0;

const receiver = new Receiver((event, d) => {
  const p = d.picture;
  if (event === 'start') {
    p.key = `${p.started}-${Math.random().toString(36).slice(2, 8)}`;
    saved = false;
    log(d.implied ? t.logImplied(p) : t.logStart(p, modeName(p.mode)));
  } else if (event === 'resume') { saved = false; log(t.logResume(p)); }
  else if (event === 'gap') log(t.logGap(d.from, d.to));
  else if (event === 'drop') dropped++;
  else if (event === 'status') status = d;
  else if (event === 'end') {
    if (p.closed === 'quiet') log(t.logQuiet(p));
    else if (p.closed === 'replaced') log(t.logReplaced(p));
    else log(t.logEnd(p, p.missing));
    if (p.flags & END.NOSTART) log(t.logLate);
    if (p.flags & END.LOST) log(t.logSync);
    save(p);
  }
  dirty = true;
});
const parser = new Parser(m => receiver.message(m));
const bytes = b => { parser.push(b); dirty = true; };

setInterval(() => {
  receiver.tick();
  if (parser.bad !== loggedBad) { log(t.logCrc(parser.bad - loggedBad)); loggedBad = parser.bad; dirty = true; }
  if (dropped) { log(t.logDrop(dropped)); dropped = 0; }
}, 1000);

/* ------------------------------------------------------------------ the live picture */
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
function drawRail(p) {
  const c = $('rail'), g = c.getContext('2d'), colour = [css('--void'), css('--part'), css('--limb')];
  c.height = p.lines;
  for (let k = 0; k < p.lines; k++) {
    const s = p.lineState(k);
    g.fillStyle = s || k < p.top ? colour[s] : css('--edge');       // not reached yet: neither come nor missing
    g.fillRect(0, k, 1, 1);
  }
}
function draw() {
  const p = receiver.picture, c = $('picture');
  if (p) {
    if (c.width !== p.width || c.height !== p.height) { c.width = p.width; c.height = p.height; }
    c.style.aspectRatio = `640 / ${heightOf(p)}`;
    c.getContext('2d').putImageData(new ImageData(p.rgba, p.width, p.height), 0, 0);
    drawRail(p);
  }
  $('progress').textContent = p ? t.progress(p.row, p.height) : '';
  $('mode').textContent = p ? modeName(p.mode) : '';
  const live = p && !p.closed;
  $('hint').textContent = live ? t.receiving
    : p && saved ? (p.missing ? t.doneMissing(p.missing) : t.done)
    : linkState === 'on' && status?.state === STATE.TONE ? t.tone
    : linkState === 'on' ? t.waiting : linkState === 'off' && !p ? (supported() ? t.empty : t.noBluetooth) : '';
  $('signal').textContent = status && linkState !== 'off' ? t.signal(status.rssi, status.snr) : '';
  $('bad').textContent = parser.bad ? t.badFrames(parser.bad) : '';
}
(function frame() {
  if (dirty) { dirty = false; draw(); }
  requestAnimationFrame(frame);
})();

/* ------------------------------------------------------------------ saving */
// 640 points wide whatever came, so that other programs don't blur a small picture and a tall one has its shape
function png(p) {
  const from = document.createElement('canvas'), to = document.createElement('canvas');
  from.width = p.width; from.height = p.height;
  from.getContext('2d').putImageData(new ImageData(p.rgba, p.width, p.height), 0, 0);
  to.width = 640;
  to.height = heightOf(p);
  const g = to.getContext('2d');
  g.imageSmoothingEnabled = false;
  g.drawImage(from, 0, 0, to.width, to.height);
  return new Promise((res, rej) => to.toBlob(b => b ? res(b) : rej(new Error('no png')), 'image/png'));
}
async function save(p) {
  if (!p.points) return;
  try {
    await store.put({ key: p.key, time: p.started, mode: modeName(p.mode), width: p.width, height: p.height, missing: p.missing, flags: p.flags, png: await png(p) });
    if (p === receiver.picture && p.closed) saved = true;
    dirty = true;
    await gallery();
  } catch { error('errStore'); }
}
// the phone may end the page while it is hidden: keep what there is
document.addEventListener('visibilitychange', () => {
  const p = receiver.picture;
  if (document.hidden && p && !p.closed) save(p);
  if (!document.hidden) awake();
});

/* ------------------------------------------------------------------ the gallery */
let urls = [], shown = null, undo = null, toastTimer, records = [];
const picks = new Set();                 // keys of the pictures ticked
const when = rec => new Date(rec.time).toLocaleString(t.locale, { day: 'numeric', month: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const facts = rec => [rec.mode, rec.missing ? t.missing(rec.missing) : t.complete].join(', ');
let turn = 0;
async function gallery() {
  const mine = ++turn, recs = await store.all();
  if (mine !== turn) return;
  urls.forEach(u => URL.revokeObjectURL(u));
  urls = [];
  records = recs;
  for (const k of picks) if (!recs.some(r => r.key === k)) picks.delete(k);
  bulk();
  $('none').hidden = recs.length > 0;
  $('list').replaceChildren(...recs.map(rec => {
    const li = document.createElement('li'), b = document.createElement('button'), img = document.createElement('img');
    const text = document.createElement('span'), small = document.createElement('small');
    img.src = URL.createObjectURL(rec.png);
    urls.push(img.src);
    img.className = 'picture';
    img.alt = '';
    small.textContent = facts(rec);
    text.append(when(rec), small);
    b.type = 'button';
    b.setAttribute('aria-label', `${t.open(when(rec))}, ${facts(rec)}`);
    b.append(img, text);
    b.onclick = () => view(rec);
    const label = document.createElement('label'), box = document.createElement('input');
    box.type = 'checkbox';
    box.checked = picks.has(rec.key);
    box.setAttribute('aria-label', t.pick(when(rec)));
    box.onchange = () => { if (box.checked) picks.add(rec.key); else picks.delete(rec.key); bulk(); };
    label.append(box, t.picked);
    li.append(b, label);
    return li;
  }));
}
// the buttons are for the ticked pictures, or for all when none is
const chosen = () => picks.size ? records.filter(r => picks.has(r.key)) : records;
function bulk() {
  const n = chosen().length;
  $('bulk').hidden = !records.length;
  $('save-many').textContent = picks.size ? t.savePicked(n) : t.saveAll(n);
  $('remove-many').textContent = picks.size ? t.removePicked(n) : t.removeAll(n);
}
function toast(text, recs = null) {      // recs: what Undo puts back
  undo = recs;
  $('toast-text').textContent = text;
  $('undo').hidden = !recs;
  $('toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $('toast').hidden = true; undo = null; }, 8000);
}
async function removeThem(recs) {
  error(null);
  try { await store.remove(recs.map(r => r.key)); } catch { error('errRemove'); return; }
  await gallery();
  toast(t.removed(recs.length), recs);
}
$('save-many').onclick = async () => {
  const recs = chosen();
  error(null);
  $('save-many').disabled = true;
  try {
    if (window.showDirectoryPicker) {    // Chrome: a folder of the user's choice
      const dir = await showDirectoryPicker({ id: 'sstv', mode: 'readwrite' });
      for (const rec of recs) {
        const w = await (await dir.getFileHandle(store.fileName(rec), { create: true })).createWritable();
        await w.write(rec.png);
        await w.close();
      }
      toast(t.savedTo(recs.length, dir.name));
    } else {
      for (const rec of recs) {
        const a = document.createElement('a');
        a.href = URL.createObjectURL(rec.png);
        a.download = store.fileName(rec);
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 60000);
        await new Promise(r => setTimeout(r, 300));      // a browser drops downloads that come all at once
      }
      toast(t.savedDown(recs.length));
    }
  } catch (e) { if (e.name !== 'AbortError') error('errSave'); }        // AbortError: no folder was chosen
  $('save-many').disabled = false;
};
let doomed = [];
$('remove-many').onclick = () => {
  doomed = chosen();
  $('sure-text').textContent = t.sure(doomed.length);
  $('sure').showModal();
};
$('sure-no').onclick = () => $('sure').close();
$('sure-yes').onclick = () => { $('sure').close(); removeThem(doomed); };
function view(rec) {
  shown = { rec, url: URL.createObjectURL(rec.png), file: new File([rec.png], store.fileName(rec), { type: 'image/png' }) };
  $('view').src = shown.url;
  $('view').alt = `${when(rec)}, ${facts(rec)}`;
  $('view-text').textContent = `${when(rec)}, ${facts(rec)}`;
  $('download').href = shown.url;
  $('download').download = shown.file.name;
  $('share').hidden = !navigator.canShare?.({ files: [shown.file] });
  $('viewer').showModal();
}
$('viewer').addEventListener('close', () => { URL.revokeObjectURL(shown.url); shown = null; });
$('close').onclick = () => $('viewer').close();
$('share').onclick = () => navigator.share({ files: [shown.file] }).catch(() => { /* closed without sharing */ });
$('remove').onclick = async () => {
  const rec = shown.rec;
  $('viewer').close();
  await removeThem([rec]);
};
$('undo').onclick = async () => {
  $('toast').hidden = true;
  if (undo) await store.putAll(undo);
  undo = null;
  await gallery();
};

/* ------------------------------------------------------------------ the screen stays on while connected */
let lock = null;
async function awake() {
  const want = linkState !== 'off' && !document.hidden;
  if (want && !lock) {
    try {
      lock = await navigator.wakeLock?.request('screen') ?? null;
      lock?.addEventListener('release', () => { lock = null; });
      if (linkState === 'off') lock?.release();
    } catch { lock = null; }
  } else if (!want && lock) lock.release();
}

/* ------------------------------------------------------------------ the radio */
const LINK = { off: 'linkOff', on: 'linkOn', lost: 'linkLost' };
function setLink(state) {
  linkState = state;
  $('link').dataset.state = state;
  $('link').textContent = t[LINK[state]];
  if (state === 'off') status = null;
  buttons();
  awake();
  dirty = true;
}
let connecting = false;
function buttons() {
  const radio = !!link && !connecting;
  $('connect').textContent = connecting ? t.connecting : radio ? t.disconnect : t.connect;
  $('connect').toggleAttribute('data-on', radio);
  $('connect').disabled = connecting || !supported();
}
$('connect').onclick = async () => {
  if (link) { link.close(); return; }
  error(null);
  connecting = true;
  buttons();
  link = new RadioLink({
    onBytes: bytes,
    onState: (s, name) => {
      if (s === 'connected') { parser.reset(); setLink('on'); log(t.logConnected(name)); }
      else if (s === 'lost') { setLink('lost'); log(t.logLost); }
      else if (s === 'closed') { link = null; setLink('off'); log(t.logClosed); }
    },
  });
  try { await link.connect(); navigator.storage?.persist?.(); } catch (e) { link = null; error(reason(e)); setLink('off'); }
  connecting = false;
  buttons();
};

$('needs').onclick = () => { $('help').open = true; $('help').scrollIntoView({ block: 'start' }); };
$('language').onclick = () => {          // the link and a picture under way go on
  switchLanguage();
  texts();
  error(errorKey);
  $('link').textContent = t[LINK[linkState]];
  $('toast').hidden = !undo;             // its text was in the other language; Undo stays
  if (undo) $('toast-text').textContent = t.removed(undo.length);
  buttons();
  draw();
  gallery().catch(() => error('errStore'));
};

setLink('off');
gallery().catch(() => error('errStore'));
navigator.serviceWorker?.register('sw.js').catch(() => { /* no offline copy, the page works */ });
