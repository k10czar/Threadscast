(async () => {
  const check = (value, label) => { if (!value) throw Error(label); };
  const press = (key, target = document.body, options = {}) =>
    !target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...options }));
  const row = sid => document.querySelector('.ci[data-sid="' + sid + '"]');
  const card = id => document.getElementById(id);
  const help = card('empty');
  check(card('widget-pin').hidden, 'browser has no desktop widget');
  check(['engine', 'voice', 'speed', 'presets'].join() ===
        [...document.querySelectorAll('#engine, #voice, #speed, #presets')].map(el => el.id).join(),
        'choose model and voice before speed');
  check(!help.querySelector('p').onclick && !help.querySelector('p[tabindex]'), 'help is not narration');
  check(!help.hidden && !card('empty-history').hidden && !document.querySelector('article, .ci'),
        'first launch shows instructions without a reply');
  const originalPrompt = window.prompt;
  let asked = false;
  window.prompt = message => { asked = message.includes('.md'); return null; };
  await card('empty-open').onclick();
  window.prompt = originalPrompt;
  check(asked && !help.hidden, 'cancel Markdown import keeps instructions');
  window.prompt = () => 'example.md';
  document.cookie = 'sampledoc=1';
  await card('empty-open').onclick();
  window.prompt = originalPrompt;
  check(help.hidden && row('sample')?.matches('.selected') && card('sample-0'), 'open first Markdown file');
  document.cookie = 'sampledoc=; Max-Age=0';
  await refresh();
  check(!help.hidden && !row('sample'), 'instructions return after last document disappears');
  document.cookie = 'started=1';
  card('empty-refresh').click();
  await refreshing;
  check(help.hidden && row('A'), 'first replies replace instructions');
  const codex = document.querySelector('[data-source="codex"]');
  codex.click();
  check(!help.hidden && card('empty-history').hidden && card('empty-tip').textContent.includes('Codex'),
        'disabled source guidance');
  codex.click();
  for (const sid of ['A', 'B']) row(sid).querySelector('.eye').click();
  check(!help.hidden && card('empty-tip').textContent.includes('eye'), 'hidden thread guidance');
  for (const sid of ['A', 'B']) row(sid).querySelector('.eye').click();
  check(help.hidden, 'showing threads dismisses help');
  const color = sid => row(sid).style.getPropertyValue('--hue');
  const a = color('A'), b = color('B');
  const suggestion = document.querySelector('#privacy-btn + #suggest-feature');
  const url = new URL(suggestion.href);
  check(url.origin === 'https://github.com' && url.pathname === '/k10czar/Threadscast/issues/new'
        && url.searchParams.has('body') && suggestion.target === '_blank', 'feature request link');
  check(a && b && a !== b && !document.querySelector('.unseen'), 'initial history');
  await checkActivity();
  const dot = sid => row(sid).querySelector('.live');
  check(dot('A').dataset.state === 'working' && dot('B').dataset.state === 'waiting' && !dot('A').hidden
        && card('A-1').querySelector(':scope > .live') && !card('A-0').querySelector('.live')
        && document.querySelector('.activity-summary').textContent.includes('1 running · 1 waiting'), 'activity');
  const pulse = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'none' : 'live-pulse';
  for (const [sid, id, color] of [['A', 'A-1', 'rgb(255, 149, 0)'], ['B', 'B-0', 'rgb(255, 59, 48)']]) {
    for (const indicator of [dot(sid), card(id).querySelector('.live')]) {
      const style = getComputedStyle(indicator);
      check(style.backgroundImage.includes('radial-gradient') && style.boxShadow !== 'none', 'LED core and glow');
      check(style.backgroundColor === color && style.animationName === pulse, 'activity pulse ' + id);
    }
  }
  latestActivity = { A: 'finished' };
  showActivity();
  check(!dot('A').hidden && card('A-1').querySelector('.live')
        && dot('B').hidden && document.querySelector('.activity-summary').textContent === 'All idle', 'finished unplayed reply');
  for (const id of ['A-1', 'A-0', 'B-0', 'A-1']) {
    row(id[0]).click();
    check(navCard.id === id && row(id[0]).matches('.selected'), 'navigation ' + id);
  }
  const green = document.getElementById('clear-green');
  const chooseGreen = value => {
    green.value = value;
    green.dispatchEvent(new Event('change'));
  };
  const hover = el => el.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
  hover(row('A'));
  check(green.value === 'start' && !dot('A').hidden, 'default ignores hover');
  chooseGreen('hover');
  hover(card('A-0'));
  check(!dot('A').hidden, 'old reply cannot dismiss latest');
  hover(row('A').querySelector('.tt'));
  buildSide();
  check(dot('A').hidden && !card('A-1').querySelector('.live') && !card('A-1').matches('.heard'),
        'sidebar hover persists without changing progress');
  chooseGreen('start');
  const prompt = card('A-1').querySelector('.prompt');
  const details = prompt.querySelector('details');
  check(!details.open && speechBlocks(card('A-1')).length === 3, 'collapsed prompt');
  prompt.querySelector('summary').click();
  check(details.open && prompt.querySelector('.prompt-text').scrollHeight > details.clientHeight, 'expand');
  prompt.querySelector('summary').click();
  const requests = [];
  audioFor = async text => { requests.push(text); return new Blob(['fixture']); };
  player.play = async () => player.onplaying?.();
  const tick = () => new Promise(resolve => setTimeout(resolve, 5));
  prompt.querySelector('button').click();
  await tick();
  check(requests[0].startsWith('Question') && !card('A-1').matches('.heard'), 'prompt playback');
  await player.onended();
  check(requests.length === 2 && !dot('A').hidden, 'prompt playback keeps green');
  stop();
  const segments = () => speechBlocks(card('A-1'));
  const badge = () => card('A-1').querySelector('.listen-progress');
  localStorage.setItem('threadscast.history.reply.A-1', 'heard');
  buildSide();
  check(!card('A-1').matches('.heard'), 'old playback start is not completion');
  segments()[0].click();
  await tick();
  check(!document.querySelector('.played') && badge().hidden, 'starting does not finish');
  check(dot('A').hidden && !card('A-1').querySelector('.live'), 'legacy playback start clears green');
  await checkActivity();
  await player.onended();
  const interrupted = player.onended;
  stop();
  interrupted();
  check(badge().textContent === '1/3' && card('A-1').querySelectorAll('.played').length === 1,
        'interrupted second block remains pending');
  row('B').click();
  card('B-0').querySelector('.say').click();
  await tick();
  stop();
  card('A-0').querySelector('.say').click();
  await tick();
  await player.onended();
  row('A').click();
  check(!row('A').matches('.heard') && card('A-0').matches('.heard'), 'partial thread');
  check(getComputedStyle(row('A'), '::after').backdropFilter === 'none', 'partial thread keeps its color');
  const played = card('A-1').querySelector('p');
  check(getComputedStyle(played).opacity === '0.76' && getComputedStyle(prompt).opacity === '1', 'played contrast');
  played.classList.add('reading');
  check(getComputedStyle(played).opacity === '1', 'active block contrast');
  played.classList.remove('reading');
  const auto = document.getElementById('auto-refresh');
  check(auto.matches('[aria-pressed="true"]') && auto.textContent === 'Auto', 'automatic by default');
  document.cookie = 'stage=1';
  auto.click();
  await window.check();
  check(auto.textContent === 'Manual' && localStorage.getItem('auto-refresh') === '0' && !card('A-2') && refreshBtn.matches('.new'),
        'manual mode only announces new replies');
  window.scrollTo({top: 0, behavior: 'instant'});
  const screenTop = el => el.getBoundingClientRect().top;
  const firstTop = screenTop(card('A-1'));
  await auto.onclick();
  check(Math.abs(screenTop(card('A-1')) - firstTop) <= 1, 'prepend keeps first visible reply at scroll zero');
  check(localStorage.getItem('auto-refresh') === '1' && card('A-2'), 'enabling auto loads pending replies');
  check(a === color('A') && b === color('B') && ![a,b].includes(color('C')), 'stable colors');
  check(row('A').matches('.unseen:not(.heard)') && card('A-2').matches('.unseen'), 'new reply');
  check(getComputedStyle(row('A').querySelector('.tt'), '::before').content === 'none'
        && getComputedStyle(card('A-2').querySelector('.title'), '::before').content === 'none'
        && card('A-2').querySelector('.live') && !card('A-1').querySelector('.live'), 'single activity dot');
  check(badge().textContent === '1/3' && !card('C-0').matches('.unseen'), 'preserve history');
  segments()[2].click();
  await tick();
  await player.onended();
  check(badge().textContent === '2/3' && !segments()[1].matches('.played'), 'skip duplicate line');
  const resume = card('A-1').querySelector('.resume-reply');
  check(!resume.hidden, 'offer to continue a partially played reply');
  resume.click();
  await tick();
  check(segments()[1].matches('.reading'), 'continue at the skipped duplicate');
  await player.onended();
  check(resume.hidden && !card('A-1').querySelector('.reading'), 'skip finished tail and hide continue');
  stop();
  check(card('A-1').matches('.heard') && badge().textContent === '✓', 'every part finished');
  latestActivity = { A: 'finished', B: 'waiting' };
  showActivity();
  check(!dot('A').hidden && getComputedStyle(dot('A')).backgroundColor === 'rgb(52, 199, 89)'
        && getComputedStyle(dot('A')).animationName === 'none' && getComputedStyle(dot('A')).boxShadow !== 'none'
        && card('A-2').querySelector('.live').dataset.state === 'finished', 'finished unread reply');
  document.hasFocus = () => true;
  showHeader(card('A-2').querySelector('.ch'));
  window.dispatchEvent(new Event('focus'));
  await new Promise(resolve => setTimeout(resolve, 1800));
  check(!row('A').matches('.unseen, .heard') && !dot('A').hidden && card('A-2').querySelector('.live'),
        'viewing keeps green without playback');
  requests.length = 0;
  card('A-2').querySelector('.say').click();
  await tick();
  check(!requests.length && card('A-2').matches('.heard'), 'symbols-only reply finishes silently');
  buildSide();
  check(row('A').matches('.heard:not(.unseen)'), 'persisted progress');
  document.cookie = 'stage=2';
  const inProgress = segments()[2];
  inProgress.click();
  await tick();
  const audioUrl = player.src;
  const placeAtReadingPoint = el => {
    const top = head.getBoundingClientRect().bottom;
    window.scrollBy({top: screenTop(el) - top - .3 * (innerHeight - top), behavior: 'instant'});
    return screenTop(el);
  };
  goTo(card('B-0'));
  const audioTop = placeAtReadingPoint(inProgress);
  await window.check();
  check(Math.abs(screenTop(segments()[2]) - audioTop) <= 1, 'reorder keeps playing line despite recent navigation');
  check(card('B-0') === list.firstElementChild && segments()[2].matches('.reading')
        && player.src === audioUrl && segments().length === 4, 'append without restarting audio');
  await player.onended();
  check(segments()[3].matches('.reading') && nowBar.querySelector('.nb').textContent === 'part 4 of 4',
        'continue past old end');
  const beforeCheck = refreshId;
  await window.check();
  check(refreshId === beforeCheck, 'no repeated refresh for the playing card');
  stop();
  await window.check();
  check(refreshId === beforeCheck, 'unchanged replies skip full refresh');
  check(badge().textContent === '3/4' && !row('A').matches('.heard'), 'new paragraph reopens reply');
  check([...list.querySelectorAll(':scope > article')].map(c => c.id).join() === 'B-0,A-2,A-1,A-0,C-0',
        'grown card moves to its time');
  latestActivity = { A: 'finished', B: 'finished' };
  showActivity();
  check(dot('A').hidden && !dot('B').hidden, 'only updated reply is pending');
  row('B').click();
  buildSide();
  check(!dot('B').hidden && card('B-0').querySelector('.live') && !card('B-0').matches('.heard'),
        'opening keeps green across sidebar rebuilds');
  const last = segments().at(-1);
  player.play = async () => { throw new Error('Simulated playback failure'); };
  card('B-0').querySelector('.say').click();
  await tick();
  check(!dot('B').hidden, 'failed playback keeps green');
  last.click();
  await tick();
  check(!last.matches('.played') && badge().textContent === '3/4', 'failed playback stays pending');
  player.play = async () => player.onplaying?.();
  last.click();
  await tick();
  const lateEnd = player.onended;
  requests.length = 0;
  card('B-0').querySelector('.say').click();
  await tick();
  check(requests.join() === 'Olá 42!', 'skip separators in playback and prefetch');
  check(dot('B').hidden && !card('B-0').querySelector('.live'), 'first audible line clears green immediately');
  buildSide();
  check(dot('B').hidden, 'playback start persists before completion');
  lateEnd();
  check(!last.matches('.played') && !card('B-0').matches('.heard'), 'switch cancels previous part');
  await player.onended();
  check(row('B').matches('.heard') && badge().textContent === '3/4', 'independent thread progress');
  check(card('B-0').querySelectorAll('p.played').length === 4, 'silent lines count as read');
  const savedStyle = document.documentElement.dataset.theme;
  for (const theme of ['orbit', 'dark', 'light', 'paper']) {
    applyTheme(theme);
    for (const tile of [card('B-0'), row('B')]) {
      tile.getAnimations({subtree: true}).filter(a => a.transitionProperty === 'backdrop-filter').forEach(a => a.finish());
      const overlay = getComputedStyle(tile, '::after');
      check(getComputedStyle(tile).filter === 'none' && overlay.backdropFilter === 'saturate(0.2)' &&
            overlay.pointerEvents === 'none', 'preserve stripe and fade completed content in ' + theme);
    }
  }
  applyTheme(savedStyle);
  // Re-index the saved spoken part with a new separator and no saved separator IDs.
  const restored = card('B-0').cloneNode(true);
  restored.classList.remove('heard');
  restored.appendChild(document.createElement('p')).textContent = '---';
  card('B-0').replaceWith(restored);
  buildSide();
  check(restored.matches('.heard') && restored.lastChild.matches('.played'), 'restore old progress');
  latestActivity = { C: 'finished', A: 'waiting' };
  chooseGreen('hover');
  check(!dot('C').hidden, 'unplayed reply awaits hover');
  hover(row('A'));
  hover(card('C-0').querySelector('p'));
  check(!dot('A').hidden && dot('C').hidden, 'reply hover clears only green');
  chooseGreen('complete');
  const ahead = [];
  audioFor = async (text, prefetch) => { if (prefetch) ahead.push(text); return new Blob(['fixture']); };
  const long = speechBlocks(card('C-0')).map(spoken);
  card('C-0').querySelector('.say').click();
  for (let k = 0; k < 4; k++) await tick();
  check(long.length === 8 && ahead.join() === long.slice(1).join(), 'whole reply buffered ahead');
  stop();
  check(localStorage.getItem('threadscast.history.clear-green') === 'complete' && !dot('C').hidden,
        'whole reply preference uses listening progress');
  const parts = speechBlocks(card('C-0'));
  parts.at(-1).click();
  await tick();
  await player.onended();
  check(!dot('C').hidden && !card('C-0').matches('.heard'), 'skipping to end keeps green');
  parts[0].click();
  await tick();
  for (let i = 0; i < parts.length - 2; i++) await player.onended();
  check(!dot('C').hidden, 'last outstanding part still playing');
  await player.onended();
  check(dot('C').hidden && !card('C-0').querySelector('.live') && card('C-0').matches('.heard'),
        'last outstanding part clears both lights');
  stop();
  chooseGreen('start');
  const heard = [];
  audioFor = async (text, prefetch) => {
    if (!prefetch) heard.push(text);
    return new Blob(['fixture']);
  };
  const currentLast = () => speechBlocks(card('C-0')).at(-1);
  currentLast().click();
  await tick();
  const beforeAppend = player.src;
  document.cookie = 'append=1';
  await window.check();
  check(player.src === beforeAppend && spoken(currentLast()) === 'Added once', 'auto detects only playing card changed');
  await player.onended();
  document.cookie = 'append=2';
  check(press('F5') && refreshing, 'F5 refreshes in place during playback');
  const manual = refreshing;
  await player.onended();
  await manual;
  check(currentLast().matches('.reading') && spoken(currentLast()) === 'Added twice', 'manual refresh while last part ends');
  document.cookie = 'append=3';
  await player.onended();
  check(currentLast().matches('.reading') && spoken(currentLast()) === 'Added late', 'final auto check before stopping');
  await player.onended();
  check(heard.join('|') === 'Part 7|Added once|Added twice|Added late' && nowBar.hidden &&
        card('C-0').matches('.heard'), 'new parts played exactly once and counted');
  currentLast().click();
  await tick();
  const lastUrl = player.src;
  document.cookie = 'rewrite=1';
  await window.check();
  check(spoken(currentLast()) === 'Added late' && player.src === lastUrl, 'rewrite never remaps an active clip');
  const waitingForRefresh = player.onended();
  segments()[0].click();
  await waitingForRefresh;
  await tick();
  check(nowArticle === card('A-1') && segments()[0].matches('.reading'), 'late final check cannot resume previous card');
  stop();
  await window.check();
  check(spoken(currentLast()) === 'New ending', 'deferred rewrite appears after playback');
  const question = card('A-1').querySelector('details');
  question.open = true;
  question.querySelector('.prompt-text').scrollTop = 60;
  const answerTop = placeAtReadingPoint(segments()[0]);
  document.cookie = 'insert=1';
  await refresh();
  check(card('A-1').querySelector('details[open] .prompt-text')?.scrollTop === 60,
        'refresh preserves expanded question and its scroll');
  check(spoken(segments()[1]) === 'Answer' && Math.abs(screenTop(segments()[1]) - answerTop) <= 1,
        'manual refresh follows text after insertion inside a reply');
  document.cookie = 'insert=; Max-Age=0';
  const settingsButton = document.getElementById('settings-btn');
  const addSpeed = document.querySelector('.add-preset');
  const speeds = () => [...document.querySelectorAll('.preset input')];
  const changeSpeed = (from, to) => {
    const input = speeds().find(el => el.valueAsNumber === from);
    input.value = to;
    input.dispatchEvent(new Event('change'));
  };
  settingsButton.click();
  for (let i = 0; i < 3; i++) addSpeed.click();
  check(speeds().length === 8 && addSpeed.disabled, 'eight speed limit');
  changeSpeed(2.75, 3);
  changeSpeed(1.75, 1.5);
  check(speeds().length === 7 && !addSpeed.disabled, 'duplicate frees a speed slot');
  settingsButton.click();
  settingsButton.click();
  addSpeed.click();
  const savedRates = JSON.parse(localStorage.getItem('speed-presets')).map(p => p.rate);
  check(speeds().length === 8 && new Set(savedRates).size === 8 && savedRates.includes(1.75)
        && document.querySelectorAll('#presets button').length === 8, 'add missing speed with 1x and 3x present');
  const hours = document.getElementById('thread-hours');
  check(hours.value === '24', 'default activity window');
  hours.value = '1';
  await hours.onchange();
  check(row('B') && !row('A') && !row('C'), 'narrow activity window');
  hours.value = '72';
  await hours.onchange();
  check(row('A') && row('C') && document.cookie.includes('threadscast_hours=72'), 'restore and remember window');
  const migrated = resolveHotkeys({ next: 'j', previous: 'x', refresh: 'r', read: 'ArrowLeft', older: '' },
                                  0, [{ key: 'ArrowDown' }]);
  check(migrated.next === '' && migrated.previous === 'x' && migrated.refresh === 'F5' &&
        migrated.read === 'ArrowLeft' && migrated.older === '',
        'preserve overrides, cleared actions and speed bindings');
  const upgraded = resolveHotkeys({next: 'j', older: '[', newer: ']'}, 2, []);
  check(upgraded.next === 'j' && upgraded.older === 'ArrowLeft' && upgraded.newer === 'ArrowRight',
        'migrate bracket defaults without losing custom card key');
  check(resolveHotkeys({older: '[', newer: 'x'}, 3, []).older === '[', 'keep explicitly assigned bracket');
  const hints = card('hints');
  check(hints.textContent.includes('↑↓') && hints.textContent.includes('←→') &&
        !hints.textContent.includes('F5') && !hints.title.includes('F5') &&
        document.querySelector('.shortcuts').textContent.includes('F5'), 'navigation hints and settings');
  check(!press('ArrowUp', hours) && !press('ArrowLeft', document.body, {altKey: true}) &&
        !press('MediaPlayPause') && !press('MediaTrackNext'), 'let controls and media keys work');
  settingsButton.click();
  goTo(card('B-0'));
  check(press('ArrowDown') && navCard === card('A-2'), 'next card');
  check(press('ArrowDown') && navCard === card('A-1') && row('A').matches('.selected'), 'sequential cards');
  check(press('ArrowLeft') && navCard === card('A-0'), 'older reply in the same thread');
  check(press('ArrowLeft') && navCard === card('A-0'), 'stay on oldest reply');
  check(press('ArrowRight') && navCard === card('A-1'), 'newer reply in the same thread');
  check(press('ArrowRight') && navCard === card('A-2'), 'reach newest reply');
  check(press('ArrowRight') && navCard === card('A-2'), 'stay on newest reply');
  check(press('ArrowUp') && navCard === card('B-0'), 'previous card');
  row('A').querySelector('.eye').click();
  check(press('ArrowDown') && navCard === card('C-0'), 'skip hidden threads');
  check(!press('r') && !press('j') && !press('k'), 'old defaults freed');
  settingsButton.click();
  const nextKey = () => document.querySelectorAll('.shortcuts .key')[SHORTCUTS.findIndex(([id]) => id === 'next')];
  nextKey().click();
  check(!press('MediaPlayPause') && press('j') && hotkeys.next === 'j', 'ignore media during key capture');
  check(localStorage.getItem('hotkeys-version') === '3' && JSON.parse(localStorage.getItem('hotkeys')).next === 'j',
        'persist explicitly chosen legacy key');
  document.querySelector('.reset-keys').click();
  check(hotkeys.next === 'ArrowDown' && hotkeys.refresh === 'F5', 'reset to new defaults');
  document.title = 'PASS';
})().catch(error => document.title = 'FAIL ' + error.stack);
