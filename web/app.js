'use strict';
const $ = id => document.getElementById(id);
let run = null, archivedSeed = null, timer = null, requestVersion = 0, chosen = [null, null], selectedTakes = [null, null];
const players = [];
async function api(path, options) {
  const response = await fetch(path, options);
  let data; try { data = await response.json(); } catch { throw new Error('The local server returned an unreadable response.'); }
  if (!response.ok) throw new Error(data.error || `Local request failed (${response.status}).`);
  return data;
}
function node(tag, cls, text) { const el = document.createElement(tag); if (cls) el.className = cls; if (text !== undefined) el.textContent = text; return el; }
function message(text) { $('message').textContent = text; }
function pauseAll() { players.forEach(audio => audio.pause()); }
function validAudio(url) { if (!url) return null; try { const u = new URL(url, location.origin); return u.origin === location.origin && /^\/api\/audio\/[^/]+\.wav$/.test(u.pathname) ? u.pathname : null; } catch { return null; } }
function draw(canvas, peaks, progress = 0, edited = false) {
  const ratio = window.devicePixelRatio || 1, width = canvas.clientWidth || 400, height = 78;
  canvas.width = width * ratio; canvas.height = height * ratio;
  const c = canvas.getContext('2d'); c.scale(ratio, ratio);
  const gap = width / peaks.length;
  peaks.forEach((peak, i) => { const h = Math.max(1, Math.min(1, Math.abs(Number(peak) || 0)) * 68); c.fillStyle = i / peaks.length < progress ? '#e44828' : edited ? '#a66b57' : '#72786a'; c.fillRect(i * gap, (height - h) / 2, Math.max(1, gap * .55), h); });
}
function renderPlayers() {
  pauseAll(); players.length = 0; $('players').replaceChildren();
  const cases = run.cases || [], takes = run.takes || [];
  for (let side = 0; side < 2; side++) {
    if (!cases.some(c => c.id === chosen[side])) chosen[side] = cases[Math.min(side, Math.max(0, cases.length - 1))]?.id;
    const item = cases.find(c => c.id === chosen[side]);
    const card = node('article', 'player'), top = node('div', 'player-top'), badge = node('span', 'badge');
    badge.append(node('b', '', side ? 'B' : 'A'), document.createTextNode(side ? 'SCRIPT B' : 'SCRIPT A')); top.append(badge); card.append(top);
    const select = node('select', 'case-select'); select.setAttribute('aria-label', `${side ? 'B' : 'A'} script variant`);
    cases.forEach(c => { const option = node('option', '', typeof c.edit === 'string' ? c.edit : c.id); option.value = c.id; select.append(option); });
    select.value = chosen[side] || ''; select.addEventListener('change', () => { chosen[side] = select.value; selectedTakes[side] = null; renderPlayers(); }); card.append(select);
    card.append(node('p', 'script', item?.text || 'No archived script available.'));
    const available = takes.filter(t => t.case_id === item?.id && t.status === 'ok' && validAudio(t.audio_url));
    let take = available.find(t => t.id === selectedTakes[side]) || available[0]; selectedTakes[side] = take?.id;
    const takeSelect = node('select'); takeSelect.setAttribute('aria-label', `${side ? 'B' : 'A'} recording take`);
    available.forEach((t, i) => { const option = node('option', '', `Take ${i + 1} · ${t.id}`); option.value = t.id; takeSelect.append(option); });
    takeSelect.value = take?.id || ''; takeSelect.disabled = !available.length; takeSelect.addEventListener('change', () => { selectedTakes[side] = takeSelect.value; renderPlayers(); }); top.append(takeSelect);
    if (take) {
      const peaks = Array.isArray(take.peaks) ? take.peaks : [], canvas = node('canvas', 'wave'); canvas.setAttribute('aria-label', 'Waveform from recording amplitude'); canvas.setAttribute('role', 'img');
      if (peaks.length) card.append(canvas); else card.append(node('div', 'wave-empty', 'Waveform unavailable for this recording.'));
      const row = node('div', 'audio-row'), audio = node('audio'); audio.controls = true; audio.preload = 'metadata'; audio.src = validAudio(take.audio_url); audio.setAttribute('aria-label', `Play ${side ? 'variant' : 'reference'} recording`); players[side] = audio;
      audio.addEventListener('play', () => players.forEach(other => { if (other !== audio) other.pause(); }));
      audio.addEventListener('timeupdate', () => { if (peaks.length) draw(canvas, peaks, audio.currentTime / (audio.duration || 1), !!side); });
      audio.addEventListener('error', () => message('This saved audio could not be loaded. Check the local archive.'));
      audio.addEventListener('ended', () => { if (side === 0 && $('auto-switch').checked && players[1]) { players[1].currentTime = 0; players[1].play().catch(() => message('Press play on B to continue the comparison.')); } });
      row.append(audio); const duration = Number(take.measurements?.duration_ms); row.append(node('span', 'duration', Number.isFinite(duration) ? `${(duration / 1000).toFixed(2)} s` : 'Duration unavailable')); card.append(row);
      const evidence = node('details', 'evidence'); evidence.append(node('summary', '', 'Reveal machine readbacks'));
      const recovered = take.evidence?.recovered || {}; evidence.append(node('div', '', `Saaras: ${recovered.saaras ?? 'unavailable'}`), node('div', '', `Whisper: ${recovered.whisper ?? 'unavailable'}`), node('div', '', `Evidence: ${take.evidence?.status || 'unreviewed'}`));
      evidence.append(node('div','','Expected: '+(take.evidence?.expected || 'acoustic checks only')));
      const distinct = new Map(available.map(row=>[row.measurements.pcm_sha256,row]));
      const flags = [...distinct.values()].filter(t=>t.evidence?.status === 'shared_mismatch');
      evidence.append(node('div','','Shared mismatches: '+flags.length+' / '+distinct.size+' distinct takes · listening review pending'));
      if (take.prism?.choice) {
        evidence.append(node("div", "", "Prism · " + take.prism.choice + " readbacks · " +
          (take.listening_priority || "review").replaceAll("_"," ")));
      }
      for (const [reader, words] of Object.entries(take.transcripts || {})) {
        evidence.append(node("div", "raw", reader + " · " + words));
      }
      (take.warnings || []).forEach(w => evidence.append(node('div', '', `Provider warning: ${typeof w === 'string' ? w : JSON.stringify(w)}`))); card.append(evidence);
      if (peaks.length) requestAnimationFrame(() => draw(canvas, peaks, 0, !!side));
    } else card.append(node('div', 'wave-empty', 'No playable saved take for this variant.'));
    $('players').append(card);
  }
  $('compare').disabled = !(players[0] && players[1]);
}
function render(data) {
  const previous = run; run = data;

  $('seed').value = typeof archivedSeed === 'string' ? archivedSeed : JSON.stringify(archivedSeed);
  const running = data.status === 'running';
  $('provenance').textContent = `${data.source === 'saved' ? 'ARCHIVE · OFFLINE' : 'RECORDED API RUN'} / ${data.id}`;
  $('run-status').textContent = data.status || 'Unknown'; $('run').disabled = running || !archivedSeed; $('stop').disabled = !running;
  $('attempts').textContent = `${Array.isArray(data.attempts) ? data.attempts.length : data.attempts ?? 0} / ${data.budget ?? '—'} attempts`;
  $('pair-note').textContent = 'Compare scripts and takes. Machine readbacks remain hidden until you choose to reveal them.';
  const signals = data.takes.filter(t => t.evidence?.status === "shared_mismatch");
  const decisions = data.takes.filter(t => t.prism?.choice);
  const summary = [data.takes.length+" clips", signals.length+" shared mismatches", decisions.length+" Prism checks"];
  $("pair-note").textContent = summary.join("  ·  ")+"  ·  Listen before opening the readbacks.";
  $("seed").value = data.seed;
  $("run").disabled = running || data.source !== "saved";
  $("budget").disabled = data.source !== "saved" || running;
  $("run").textContent = data.source === "saved" ? "Run saved search ↗" : "Select archive to replay";
  document.querySelectorAll("#library button").forEach(el => {
    el.setAttribute("aria-pressed", String(el.dataset.key === (data.source === "saved" ? "archive" : data.id)));
  });
  const activity = $('activity'); activity.replaceChildren();
  (data.decisions || []).forEach((d, i) => { const li = node('li'), body = node('div'); li.append(node('span', 'step', String(i + 1).padStart(2, '0'))); body.append(node('strong', '', d.phase || 'Decision'), node('div', '', typeof d.case === 'object' ? d.case?.text || d.case?.id : d.case), node('div', 'muted', (d.reason || "").replaceAll("_"," "))); li.append(body); activity.append(li); });
  if (!activity.children.length) activity.append(node('li', 'empty', 'No search decisions recorded yet.'));
  $('next-probe').replaceChildren(); if (data.next_probe?.case) { $('next-probe').append(node('strong', '', 'Next proposed probe'), node('div', '', typeof data.next_probe.case === 'object' ? data.next_probe.case?.text || data.next_probe.case?.id : data.next_probe.case), node('div', 'muted', data.next_probe.reason || '')); }
  if (data.stop_reason) message(`Search ${data.status}: ${data.stop_reason}`);
  document.querySelectorAll("#library button").forEach(button=>button.disabled=running);
  // Preserve current playback while the background replay collects more takes.
  if (running && !previous?.takes?.length && data.takes.length) renderPlayers();
  if (!running && (previous?.id !== data.id || previous?.status === 'running')) {
    if (chosen[0] === chosen[1] && data.cases.length > 1) {
      chosen[1] = data.cases[1].id;
      selectedTakes[1] = null;
    }
    if (players.some(a => a && !a.paused)) {
      const current = run;
      const update = () => {
        if (run === current && players.every(a=>a.paused)) renderPlayers();
      };
      players.forEach(a => a.addEventListener("pause",()=>setTimeout(update,120),{once:true}));
    } else renderPlayers();
  }
}
function schedulePoll(id, version) {
  clearTimeout(timer); timer = setTimeout(async () => { try { const data = await api(`/api/runs/${encodeURIComponent(id)}`); if (version !== requestVersion) return; render(data); if (data.status === 'running') schedulePoll(id, version); } catch (error) { if (version === requestVersion) { message(`${error.message} Retrying local status…`); schedulePoll(id, version); } } }, 600);
}
$('compare').addEventListener('click', () => { pauseAll(); if (players[0]) { players[0].currentTime = 0; players[0].play().catch(() => message('Playback unavailable. Use the recording controls.')); } });
$('budget').addEventListener('input', () => { $('budget-value').value = $('budget').value; });
$('search-form').addEventListener('submit', async event => { event.preventDefault(); if (!archivedSeed || run?.source !== 'saved' || run?.status === 'running') return; $('run').disabled = true; message('Opening saved search…'); const version = ++requestVersion; clearTimeout(timer); try { const data = await api('/api/search', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ seed: archivedSeed, budget: Number($('budget').value) }) }); chosen = [null, null]; render(data); message('Saved-only replay. No provider calls.'); if (data.status === 'running') schedulePoll(data.id, version); } catch (error) { message(error.message); $('run').disabled = false; } });
$('stop').addEventListener('click', async () => { if (!run) return; $('stop').disabled = true; try { const data = await api(`/api/runs/${encodeURIComponent(run.id)}/stop`, { method: 'POST' }); render(data); if (data.status !== 'running') { clearTimeout(timer); ++requestVersion; } } catch (error) { message(error.message); $('stop').disabled = false; } });
$('design').addEventListener('click', async () => { const text = $('probe').value.trim(); if (!text) { message('Enter a script to preview its edits.'); return; } $('design').disabled = true; $('design-results').textContent = 'Designing offline edits…'; try { const result = await api(`/api/design?text=${encodeURIComponent(text)}`); const items = Array.isArray(result) ? result : result.seed || result.cases || []; $('design-results').replaceChildren(); if (Array.isArray(items)) items.forEach(c => $('design-results').append(node('p', '', typeof c === 'string' ? c : c.text || JSON.stringify(c)))); else $('design-results').append(node('p', '', typeof items === 'string' ? items : JSON.stringify(items))); if (!$('design-results').children.length) $('design-results').textContent = 'No edits returned for this script.'; } catch (error) { $('design-results').textContent = error.message; } finally { $('design').disabled = false; } });
window.addEventListener('resize', () => { document.querySelectorAll('.wave').forEach((canvas, side) => { const take = run?.takes?.find(t => t.id === selectedTakes[side]); if (take?.peaks?.length) draw(canvas, take.peaks, players[side]?.currentTime / (players[side]?.duration || 1), !!side); }); });
const labels = {archive:"Original 20",en:"English",hi:"हिन्दी",kn:"ಕನ್ನಡ",mix:"Hinglish",time:"Train time"};
async function openRun(key) {
  const version = ++requestVersion;
  clearTimeout(timer);
  const data = await api("/api/runs/"+encodeURIComponent(key));
  if (version !== requestVersion) return;
  pauseAll();
  const lead = data.takes.find(t => t.evidence?.status === "shared_mismatch");
  const baseline = data.cases.find(c=>c.id===data.takes.find(t=>t.id===data.findings?.[0]?.control_take_ids?.[0])?.case_id) || data.cases[0];
  const variant = data.cases.find(c=>c.id===lead?.case_id) ||
      data.cases.find(c=>c.intent === "stress") || data.cases[1] || baseline;
  chosen = [baseline?.id,variant?.id];
  selectedTakes = [null,lead?.id];
  message("");
  render(data);
}
async function boot() {
  const catalog = await api("/api/catalog");
  const ids = [...(catalog.saved ? ["archive"] : []), ...Object.keys(catalog.live)];
  for (const key of ids) {
    const btn = node("button","",labels[key] || key);
    btn.dataset.key = key;
    btn.addEventListener("click",()=>openRun(key).catch(error=>message(error.message)));
    $("library").append(btn);
  }
  archivedSeed = catalog.saved ? (await api("/api/demo")).seed : "";
  const wanted = location.hash.slice(1);
  await openRun(ids.includes(wanted) ? wanted : ids[0]);
}
boot().catch(error=>message(error.message));
