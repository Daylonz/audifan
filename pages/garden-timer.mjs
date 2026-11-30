const key = 'audifan-gardens-v1';
const types = [
  ['water', 'Water'], ['dust', 'Dust'], ['fertilize', 'Fertilize'],
  ['rosemary', 'Rosemary'], ['spearmint', 'Spearmint'], ['peppermint', 'Peppermint'],
];
const formatter = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
});
export function deadlineFor(type, now = Date.now(), secret = false) {
  const parts = Object.fromEntries(formatter.formatToParts(new Date(now - 19000)).map(p => [p.type, Number(p.value)]));
  const second = parts.second;
  const hourSecond = parts.minute * 60 + second;
  let duration;
  if (type === 'water') {
    duration = 3600 + (secret ? 600 - hourSecond % 600 : 300 - hourSecond % 300);
    if (secret && duration === 3600 + 300 - hourSecond % 300) duration += 600;
  } else if (type === 'dust') {
    duration = 3600 + 600 - hourSecond % 600 + (secret ? 600 : 0);
  } else if (type === 'fertilize') {
    duration = 86400 + 1200 - hourSecond % 1200;
  } else {
    const minutes = { rosemary: 7, spearmint: 23, peppermint: 127 }[type];
    if (!minutes) throw new Error('Unknown timer');
    duration = minutes * 60 + 60 - second;
  }
  return now + duration * 1000;
}
export function remaining(until, now = Date.now()) {
  const seconds = Math.max(0, Math.ceil((until - now) / 1000));
  const hours = Math.floor(seconds / 3600);
  return `${hours}:${String(Math.floor(seconds % 3600 / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`;
}

const list = document.getElementById('garden-list');
if (list) {
  let gardens;
  try { gardens = JSON.parse(localStorage.getItem(key) || '[]'); } catch { gardens = []; }
  if (!Array.isArray(gardens)) gardens = [];
  gardens = gardens.slice(0, 6).filter(g => g && typeof g.name === 'string' && typeof g.timers === 'object');
  const status = document.getElementById('garden-status');
  const save = () => localStorage.setItem(key, JSON.stringify(gardens));
  const notices = document.getElementById('garden-notifications');
  notices.addEventListener('change', async () => {
    if (notices.checked && 'Notification' in window) {
      const permission = await Notification.requestPermission();
      if (permission !== 'granted') { notices.checked = false; status.textContent = 'Notifications were not allowed.'; }
    }
  });
  document.getElementById('add-garden').addEventListener('click', () => {
    if (gardens.length >= 6) { status.textContent = 'You can track up to six gardens.'; return; }
    const name = prompt('Garden name', `Garden ${gardens.length + 1}`)?.trim();
    if (!name) return;
    gardens.push({ id: crypto.randomUUID(), name: name.slice(0, 30), timers: {} });
    save(); render();
  });
  function render() {
    list.replaceChildren();
    document.getElementById('add-garden').disabled = gardens.length >= 6;
    if (!gardens.length) { list.textContent = 'Add a garden to start tracking timers.'; return; }
    for (const garden of gardens) {
      const section = document.createElement('section'); section.className = 'panel garden';
      const heading = document.createElement('div'); heading.className = 'section-heading';
      const title = document.createElement('h2'); title.textContent = garden.name;
      const remove = document.createElement('button'); remove.type = 'button'; remove.textContent = 'Remove garden';
      remove.addEventListener('click', () => { gardens = gardens.filter(g => g.id !== garden.id); save(); render(); });
      heading.append(title, remove); section.append(heading);
      const grid = document.createElement('div'); grid.className = 'garden-grid';
      for (const [type, label] of types) {
        const cell = document.createElement('div'); cell.className = 'garden-timer';
        const name = document.createElement('strong'); name.textContent = label;
        const countdown = document.createElement('output'); countdown.dataset.garden = garden.id; countdown.dataset.type = type;
        const start = document.createElement('button'); start.type = 'button'; start.textContent = 'Start';
        const stop = document.createElement('button'); stop.type = 'button'; stop.textContent = 'Clear';
        const secret = document.createElement('label');
        let secretInput;
        if (type === 'water' || type === 'dust') {
          secretInput = document.createElement('input'); secretInput.type = 'checkbox';
          secret.append(secretInput, document.createTextNode(' Secret seed'));
        }
        start.addEventListener('click', () => { garden.timers[type] = deadlineFor(type, Date.now(), secretInput?.checked); save(); tick(); });
        stop.addEventListener('click', () => { delete garden.timers[type]; save(); tick(); });
        cell.append(name, countdown, start, stop, secret); grid.append(cell);
      }
      section.append(grid); list.append(section);
    }
    tick();
  }
  function tick() {
    const now = Date.now();
    document.getElementById('audition-time').textContent = formatter.format(new Date(now - 19000));
    for (const output of list.querySelectorAll('output')) {
      const garden = gardens.find(g => g.id === output.dataset.garden);
      const end = garden?.timers[output.dataset.type];
      output.textContent = end ? (end > now ? remaining(end, now) : 'Ready') : 'Not running';
      output.classList.toggle('ready', Boolean(end && end <= now));
      if (end && end <= now && notices.checked && Notification.permission === 'granted' && !garden.notified?.[output.dataset.type]) {
        new Notification(`${garden.name}: ${output.dataset.type} is ready`);
        garden.notified ||= {}; garden.notified[output.dataset.type] = true; save();
      }
      if (end > now && garden?.notified?.[output.dataset.type]) { delete garden.notified[output.dataset.type]; save(); }
    }
  }
  render(); setInterval(tick, 1000);
}
