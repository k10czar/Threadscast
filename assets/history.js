// Per-profile history. Keep text out of persistent storage.
const replyHistory = (() => {
  const hues = JSON.parse(document.currentScript.dataset.hues);
  const prefix = 'threadscast.history.';
  const started = Number(localStorage.getItem(prefix + 'since')) || Date.now();
  const groups = new Map(), visible = new Set(), timers = new Map();
  const firstVisit = !localStorage.getItem(prefix + 'since');
  const key = article => prefix + 'reply.' + article.id;
  const progressKey = article => prefix + 'parts.' + article.id;
  const parts = new WeakMap();
  let initial = firstVisit;

  // A full profile must never interrupt playback between two parts.
  const unsaved = new Map();
  const read = name => unsaved.get(name) ?? localStorage.getItem(name);
  function save(name, value) {
    try {
      localStorage.setItem(name, value);
      unsaved.delete(name);
    } catch {
      unsaved.set(name, String(value));
    }
  }

  function paint(element, unseen, heard) {
    element.classList.toggle('unseen', unseen);
    element.classList.toggle('heard', heard);
    const title = element.querySelector('.title, .tt');
    if (title) title.title = unseen ? 'New' : heard ? 'Fully played' : '';
  }

  function summarize(group) {
    const playable = group.cards.filter(c => !c.classList.contains('silent'));
    if (group.item) paint(group.item,
      group.cards.some(c => c.classList.contains('unseen')),
      playable.length > 0 && playable.every(c => c.classList.contains('heard')));
  }

  function markSeen(article) {
    if (!article.isConnected || !article.classList.contains('unseen')) return;
    save(key(article), 'seen');
    paint(article, false, false);
    observer.unobserve(article.querySelector('.ch'));
    visible.delete(article);
    summarize(groups.get(article.dataset.sid));
  }

  // A reply can grow after playback, so acknowledge only the version that played.
  const playbackStamp = article => 'played:' + article.dataset.when;
  function hasStarted(article) {
    return read(key(article)) === playbackStamp(article);
  }

  const clearGreen = document.getElementById('clear-green');
  const preference = prefix + 'clear-green';
  const hoverKey = article => prefix + 'hover.' + article.id;
  clearGreen.value = read(preference) || 'start';
  clearGreen.onchange = () => {
    save(preference, clearGreen.value);
    showActivity();
  };

  function greenCleared(article) {
    if (clearGreen.value === 'complete' && !article.classList.contains('silent')) {
      return article.classList.contains('heard');
    }
    return hasStarted(article) ||
      (clearGreen.value === 'hover' && read(hoverKey(article)) === article.dataset.when);
  }

  // Acknowledge only a visible green light. Hover never changes listening progress.
  document.addEventListener('mouseover', event => {
    if (clearGreen.value !== 'hover') return;
    const entry = event.target.closest('.ci, article');
    if (!entry || entry.contains(event.relatedTarget) ||
        !entry.querySelector(':scope > .live[data-state="finished"]:not([hidden])')) return;
    const card = groups.get(entry.dataset.sid)?.cards[0];
    if (!card || (entry !== card && !entry.classList.contains('ci'))) return;
    save(hoverKey(card), card.dataset.when);
    showActivity();
  });

  function markStarted(article) {
    if (!article.isConnected || hasStarted(article)) return;
    markSeen(article);
    save(key(article), playbackStamp(article));
    showActivity();
  }

  // A changed block needs a fresh listen. Identical lines have independent
  // occurrence numbers, and appending text keeps prior completion intact.
  function indexParts(article) {
    if (parts.has(article)) return parts.get(article);
    const occurrences = new Map();
    const blocks = new Map();
    for (const el of replyBlocks(article)) {
      let hash = 2166136261;
      const text = spoken(el);
      if (!hasSpeech(text)) {
        blocks.set(el, null);
        continue;
      }
      for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 16777619);
      const count = occurrences.get(hash) || 0;
      occurrences.set(hash, count + 1);
      blocks.set(el, (hash >>> 0).toString(36) + '.' + count);
    }
    parts.set(article, blocks);
    return blocks;
  }

  function progress(article, finished) {
    const blocks = indexParts(article);
    const done = new Set((read(progressKey(article)) || '').split(',').filter(Boolean));
    // A play request with no audio marks a symbols-only card complete.
    if ((finished === null && blocks.size) || blocks.has(finished)) {
      done.add(finished === null ? 'silent' : blocks.get(finished));
      save(progressKey(article), [...done].join(','));
    }
    // Silent lines need no audio, including in previously saved progress.
    const started = done.has('silent') || [...blocks.values()].some(id => done.has(id));
    let count = 0;
    for (const [el, id] of blocks) {
      const played = id === null ? started : done.has(id);
      el.classList.toggle('played', played);
      if (played) count++;
    }
    const complete = count > 0 && count === blocks.size;
    article.classList.toggle('silent', !blocks.size);
    const badge = article.querySelector('.listen-progress');
    badge.hidden = !count;
    article.querySelector('.resume-reply').hidden = !count || complete;
    badge.textContent = complete ? '✓' : count + '/' + blocks.size;
    badge.title = complete ? 'Fully played' : count + ' of ' + blocks.size + ' parts played';
    badge.setAttribute('aria-label', badge.title);
    paint(article, article.classList.contains('unseen'), complete);
  }

  function finish(article, block) {
    if (!article.isConnected) return;
    markStarted(article);
    progress(article, block);
    summarize(groups.get(article.dataset.sid));
    if (clearGreen.value === 'complete' && article.classList.contains('heard')) showActivity();
  }

  function schedule(article) {
    clearTimeout(timers.get(article));
    timers.delete(article);
    if (!visible.has(article) || !document.hasFocus() || document.hidden) return;
    timers.set(article, setTimeout(() => {
      timers.delete(article);
      if (document.hasFocus() && !document.hidden && visible.has(article)) markSeen(article);
    }, 1200));
  }

  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      const card = entry.target.closest('article');
      if (entry.intersectionRatio >= .5) visible.add(card);
      else visible.delete(card);
      schedule(card);
    }
  }, { threshold: .5 });
  const reschedule = () => visible.forEach(schedule);
  window.addEventListener('focus', reschedule);
  window.addEventListener('blur', reschedule);
  document.addEventListener('visibilitychange', reschedule);

  function sync(list) {
    observer.disconnect();
    timers.forEach(clearTimeout);
    timers.clear();
    visible.clear();
    groups.clear();
    const used = new Set();
    for (const card of list.querySelectorAll(':scope > article')) {
      const sid = card.dataset.sid;
      if (!groups.has(sid)) {
        const colorKey = prefix + 'hue.' + sid;
        const hue = read(colorKey);
        if (hue !== null) used.add(Number(hue));
        groups.set(sid, { cards: [], colorKey, hue });
      }
      groups.get(sid).cards.push(card);
    }
    // Reserve every returning thread's color before assigning newcomers.
    for (const group of groups.values()) {
      if (group.hue === null) {
        const suggested = Number(group.cards[0].style.getPropertyValue('--hue'));
        group.hue = initial || !used.has(suggested) ? suggested : hues.find(h => !used.has(h)) ?? suggested;
        used.add(group.hue);
        save(group.colorKey, group.hue);
      }
      for (const card of group.cards) {
        card.style.setProperty('--hue', group.hue);
        const state = read(key(card));
        const unseen = !state && !initial && !(Date.parse(card.dataset.when) < started);
        // Legacy 'heard' meant playback started somewhere, never proof of completion.
        card.classList.toggle('unseen', unseen);
        progress(card);
        if (state === 'heard' || (state === 'seen' && card.querySelector('.played'))) {
          save(key(card), playbackStamp(card));
        }
        if (unseen) observer.observe(card.querySelector('.ch'));
        else if (!state && initial) save(key(card), 'seen');
      }
    }
    if (initial) save(prefix + 'since', started);
    initial = false;
  }

  function decorate(sidebar) {
    for (const item of sidebar.querySelectorAll('.ci')) {
      const group = groups.get(item.dataset.sid);
      group.item = item;
      summarize(group);
    }
  }
  return { sync, decorate, markStarted, greenCleared, finish };
})();
