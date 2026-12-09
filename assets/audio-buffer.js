const bufferPanel = document.getElementById('buffer-panel');
const bufferSummary = bufferPanel.querySelector('.buffer-summary');
const bufferCurrent = bufferPanel.querySelector('.buffer-current');
const cancelBuffer = document.getElementById('cancel-buffer');
const audioEncoder = new TextEncoder();
const articleAudio = new WeakMap();
const fetchingAudio = new Map();
let cachedAudio = new Set(), pendingAudio = new Set();
let cacheRequest = 0, buttonPaint = 0, manualBuffer = null;

function voiceLabel(voice) {
  return [...voiceSel.options].find(option => option.value === voice)?.textContent || voice;
}

async function audioKey(voice, text) {
  const excerpt = text.length > 3000 ? Array.from(text).slice(0, 3000).join('') : text;
  const hash = await crypto.subtle.digest('SHA-1', audioEncoder.encode(voice + '|' + excerpt));
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
}

function blockLabel(article, index) {
  return article.dataset.title + ' · reply ' + article.dataset.n + ' · part ' + (index + 1);
}

function clipTasks(article, voice) {
  let voices = articleAudio.get(article);
  if (!voices) {
    voices = new Map();
    articleAudio.set(article, voices);
  }
  if (!voices.has(voice)) {
    voices.set(voice, Promise.all(speechBlocks(article).map(async (block, index) => {
      const text = spoken(block);
      return {text, voice, key: await audioKey(voice, text), label: blockLabel(article, index)};
    })));
  }
  return voices.get(voice);
}

function uniqueClips(clips) {
  return [...new Map(clips.map(clip => [clip.key, clip])).values()];
}

function showBufferQueue() {
  const job = manualBuffer;
  const active = [...fetchingAudio.values()];
  bufferSummary.textContent = job
    ? (job.cancelled ? 'Stopping buffer' : job.title + ' · ' + voiceLabel(job.voice) + ' · '
       + (job.total ? job.done + '/' + job.total + ' checked' : 'checking clips'))
    : '';
  bufferCurrent.textContent = active.length
    ? [...new Set(active.map(clip => 'Buffering ' + voiceLabel(clip.voice) + ' · ' + clip.label))].join('  |  ')
    : '';
  cancelBuffer.hidden = !job;
  cancelBuffer.disabled = !!job?.cancelled;
  bufferPanel.hidden = !job && !active.length;
}

async function readCacheState() {
  const request = ++cacheRequest;
  try {
    const response = await fetch('/audio-cache', {cache: 'no-store'});
    if (!response.ok) throw new Error(response.status);
    const snapshot = await response.json();
    if (request !== cacheRequest) return;
    cachedAudio = new Set(snapshot.ready);
    pendingAudio = new Set(snapshot.pending);
  } catch (_) {
    if (request !== cacheRequest) return;
    cachedAudio = new Set();
    pendingAudio = new Set();
  }
  paintBufferButtons();
}

async function paintBufferButtons() {
  const paint = ++buttonPaint;
  const voice = voiceSel.value;
  const cards = [...list.querySelectorAll(':scope > article:not(.hid)')];
  const bySession = new Map();
  const rows = await Promise.all(cards.map(async article => [article, await clipTasks(article, voice)]));
  if (paint !== buttonPaint) return;
  const activeKeys = new Set([...fetchingAudio.values()].map(clip => clip.key));
  const update = (button, clips, group = false) => {
    const count = clips.filter(clip => cachedAudio.has(clip.key)).length;
    const busy = clips.some(clip => pendingAudio.has(clip.key) || activeKeys.has(clip.key));
    const ready = clips.length > 0 && count === clips.length;
    const label = ready ? 'Ready' : busy ? 'Buffering' : count ? count + '/' + clips.length : 'Buffer';
    button.textContent = group ? (ready ? '✓' : busy ? '…' : count ? label : '↓') : label;
    button.dataset.state = ready ? 'ready' : busy ? 'busy' : '';
    button.title = (group ? 'Buffer shown replies' : 'Buffer this reply') + ' · ' + voiceLabel(voice)
      + ' · ' + count + '/' + clips.length + ' buffered';
    button.setAttribute('aria-label', button.title);
    button.disabled = !!manualBuffer || ready || !clips.length;
  };
  for (const [article, clips] of rows) {
    update(article.querySelector('.buffer-reply'), uniqueClips(clips));
    const sid = article.dataset.sid;
    if (!bySession.has(sid)) bySession.set(sid, []);
    bySession.get(sid).push(...clips);
  }
  for (const row of conversations.querySelectorAll('.ci')) {
    update(row.querySelector('.buffer-group'), uniqueClips(bySession.get(row.dataset.sid) || []), true);
  }
}

async function audioFor(text, prefetch, label, voice = voiceSel.value) {
  const key = await audioKey(voice, text);
  const id = Symbol();
  if (!cachedAudio.has(key)) {
    fetchingAudio.set(id, {key, voice, label});
    showBufferQueue();
    paintBufferButtons();
  }
  try {
    const response = await fetch('/tts', {method: 'POST',
      body: JSON.stringify({voice, text, prefetch})});
    if (!response.ok) throw new Error(response.status);
    if (!prefetch) return await response.blob();
  } finally {
    fetchingAudio.delete(id);
    showBufferQueue();
    if (prefetch) await readCacheState();
    else readCacheState();
  }
}

async function bufferReplies(articles, title) {
  if (manualBuffer) return;
  const job = {title, voice: voiceSel.value, total: 0, done: 0, cancelled: false};
  manualBuffer = job;
  showBufferQueue();
  let failed = 0;
  try {
    const clips = uniqueClips((await Promise.all(articles.map(article => clipTasks(article, job.voice)))).flat());
    job.total = clips.length;
    showBufferQueue();
    paintBufferButtons();
    await readCacheState();
    for (const clip of clips) {
      if (job.cancelled) break;
      if (!cachedAudio.has(clip.key)) {
        try {
          await audioFor(clip.text, true, clip.label, job.voice);
        } catch (_) {
          failed++;
        }
      }
      job.done++;
      showBufferQueue();
    }
    if (failed && job.voice === voiceSel.value) status.textContent = failed + ' audio clips could not be buffered';
  } finally {
    manualBuffer = null;
    showBufferQueue();
    readCacheState();
  }
}

cancelBuffer.onclick = () => {
  if (manualBuffer) manualBuffer.cancelled = true;
  showBufferQueue();
};
voiceSel.addEventListener('change', () => {
  if (manualBuffer) cancelBuffer.onclick();
  paintBufferButtons();
});
document.addEventListener('replies-updated', paintBufferButtons);
readCacheState();
setInterval(readCacheState, 2500);
