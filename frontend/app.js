// Federation Board — vanilla JS, те же классы что Chess Trainer (без разрыва).

const state = { view: 'top', board: null, speed: 'overall', year: null, month: null };

// --- API ---

async function api(path) {
  const resp = await fetch(path);
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  return resp.json();
}

// --- Тема (как в тренере) ---

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const btn = document.querySelector('[data-theme-toggle]');
  if (btn) btn.textContent = theme === 'dark' ? '☀' : '☾';
}

function setupTheme() {
  let theme = 'light';
  try { if (localStorage.getItem('theme') === 'dark') theme = 'dark'; } catch { /* приватный режим */ }
  applyTheme(theme);
  document.querySelector('[data-theme-toggle]').addEventListener('click', () => {
    theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    applyTheme(theme);
    try { localStorage.setItem('theme', theme); } catch { /* приватный режим */ }
  });
}

// --- Навигация ---

const views = ['top', 'tournament', 'tournaments', 'activity'];

function navigate(view) {
  if (!views.includes(view)) view = 'top';
  state.view = view;
  document.querySelectorAll('#nav a').forEach((link) => {
    link.classList.toggle('active', link.dataset.view === view);
  });
  render();
}

function setupNav() {
  document.querySelectorAll('[data-view]').forEach((link) => {
    link.addEventListener('click', (event) => {
      event.preventDefault();
      navigate(link.dataset.view);
    });
  });
}

// --- Вьюхи ---

const SPEED_NAMES = { rapid: 'Рапид', blitz: 'Блиц', bullet: 'Пуля', overall: 'Общий' };
const MONTH_NAMES = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];

function shiftMonth(delta) {
  let month = state.month + delta;
  let year = state.year;
  if (month < 1) { month = 12; year -= 1; }
  if (month > 12) { month = 1; year += 1; }
  state.year = year;
  state.month = month;
  state.board = null;
  state.speed = 'overall';
  render();
}

async function renderTop(app) {
  if (!state.board) {
    if (!state.year || !state.month) {
      const now = new Date();
      state.year = now.getFullYear();
      state.month = now.getMonth() + 1;
    }
    try {
      state.board = await api(`/api/month?year=${state.year}&month=${state.month}`);
    } catch {
      app.innerHTML = '<div class="alert alert-error">Нет связи с API.</div>';
      return;
    }
  }
  const board = state.board;
  const speeds = ['overall', 'rapid', 'blitz', 'bullet'].filter((key) => (board[key] || []).length);
  if (!board[state.speed] || !board[state.speed].length) state.speed = speeds[0] || 'overall';
  const rows = (board[state.speed] || [])
    .map(([nick, points], i) => `<tr><td>${i + 1}</td><td>${nick}</td><td>${points}</td></tr>`)
    .join('');
  const tabs = speeds
    .map((key) => `<button class="btn btn-secondary${key === state.speed ? ' btn-active' : ''}" data-speed="${key}">${SPEED_NAMES[key]}</button>`)
    .join(' ');
  const body = rows || '<tr><td colspan="3">В этом месяце турниров не было.</td></tr>';
  app.innerHTML = `
    <h1>Итоги</h1>
    <div class="month-nav">
      <button class="btn btn-secondary" data-shift="-1" aria-label="Предыдущий месяц">◀</button>
      <strong>${MONTH_NAMES[state.month - 1]} ${state.year}</strong>
      <button class="btn btn-secondary" data-shift="1" aria-label="Следующий месяц">▶</button>
    </div>
    <p>${tabs}</p>
    <div class="card"><div class="table-wrap"><table>
      <thead><tr><th>#</th><th>Игрок</th><th>Очки</th></tr></thead>
      <tbody>${body}</tbody>
    </table></div></div>`;
  app.querySelectorAll('[data-speed]').forEach((btn) => {
    btn.addEventListener('click', () => { state.speed = btn.dataset.speed; render(); });
  });
  app.querySelectorAll('[data-shift]').forEach((btn) => {
    btn.addEventListener('click', () => shiftMonth(Number(btn.dataset.shift)));
  });
}

async function renderTournaments(app) {
  let items = [];
  try {
    items = await api('/api/tournaments');
  } catch {
    app.innerHTML = '<div class="alert alert-error">Нет связи с API.</div>';
    return;
  }
  if (!items.length) {
    app.innerHTML = '<div class="card"><div class="card-title">Турниры</div><p>Пока пусто.</p></div>';
    return;
  }
  const cards = items.map((item) => {
    const top = (item.top || []).map((row) => `${row.rank}. ${row.nick} (${row.score})`).join('<br>');
    const pinned = item.is_need ? ' <span class="badge badge-good">Рекомендую</span>' : '';
    return `<div class="card">
      <div class="card-header"><span class="card-title"><a href="${item.link}" target="_blank" rel="noopener">${item.name}</a>${pinned}</span>
      <span class="badge badge-blue">${item.clock}</span></div>
      <div>Участников: ${item.nb_players}</div>
      <div>${top || 'Результатов пока нет'}</div>
    </div>`;
  }).join('');
  app.innerHTML = `<h1>Турниры</h1><div class="grid">${cards}</div>
    <p><button class="btn btn-secondary" id="past-btn">Прошедшие турниры</button></p>
    <div id="past-list"></div>`;
  app.querySelector('#past-btn').addEventListener('click', async (event) => {
    const list = app.querySelector('#past-list');
    const btn = event.currentTarget;
    if (list.dataset.loaded) {
      const hidden = list.style.display === 'none';
      list.style.display = hidden ? '' : 'none';
      btn.textContent = hidden ? 'Скрыть прошедшие' : 'Прошедшие турниры';
      return;
    }
    const past = await api('/api/tournaments?past=true');
    list.dataset.loaded = '1';
    list.innerHTML = past.length
      ? past.map((item) => `<div class="card">
          <div class="card-header"><span class="card-title"><a href="${item.link}" target="_blank" rel="noopener">${item.name}</a></span></div>
          <div>Участников: ${item.nb_players}</div>
        </div>`).join('')
      : '<p>Прошедших пока нет.</p>';
    btn.textContent = 'Скрыть прошедшие';
  });
}

const TIER_BADGE = { core: 'badge-good', regular: 'badge-blue', casual: 'badge-neutral', dormant: 'badge-bad' };

async function renderActivity(app) {
  let members = [];
  try {
    members = await api('/api/activity');
  } catch {
    app.innerHTML = '<div class="alert alert-error">Нет связи с API.</div>';
    return;
  }
  const rows = members.map((member) => {
    const badge = TIER_BADGE[member.tier] || 'badge-neutral';
    const active = member.is_active ? '<span class="badge badge-good">active</span>' : '';
    return `<tr><td>${member.nick}</td><td>${member.rapid ?? '—'}</td><td>${member.blitz ?? '—'}</td><td>${member.bullet ?? '—'}</td><td><span class="badge ${badge}">${member.tier}</span> ${active}</td></tr>`;
  }).join('');
  app.innerHTML = `<h1>Клубная активность</h1>
    <div class="card"><div class="table-wrap"><table>
      <thead><tr><th>Игрок</th><th>Rapid</th><th>Blitz</th><th>Bullet</th><th>Тир</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div></div>`;
}

// --- Турнир 6 декабря: регистрация и стартовый список ---

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
  ));
}

function genderLabel(gender) {
  if (gender === 'm') return 'м';
  if (gender === 'f') return 'ж';
  return '—';
}

function startRow(player, num) {
  const nick = esc(player.lichess_nick);
  return `<tr>
    <td>${num}</td>
    <td>${esc(player.razryad || '—')}</td>
    <td><a href="#" data-player="${nick}">${esc(player.name)}</a></td>
    <td><a href="https://lichess.org/@/${encodeURIComponent(player.lichess_nick)}" target="_blank" rel="noopener">${nick}</a></td>
    <td class="num">${player.blitz_rating ?? '—'}</td>
    <td>${genderLabel(player.gender)}</td>
    <td>${player.age ?? '—'}</td>
    <td>${esc(player.region || '—')}</td>
  </tr>`;
}

function showRegistrationForm(app) {
  const slot = app.querySelector('#reg-slot');
  slot.innerHTML = `
    <div class="card">
      <div class="card-header">
        <span class="card-title">Заявка на турнир</span>
        <button class="btn btn-link" id="close-reg" aria-label="Закрыть">✕</button>
      </div>
      <form id="reg-form">
        <div class="form-row">
          <div class="form-group"><label>Имя *</label><input type="text" name="name" required maxlength="80"></div>
          <div class="form-group"><label>Год рождения</label><input type="number" name="birth_year" min="1900" max="2030"></div>
        </div>
        <div class="form-row">
          <div class="form-group"><label>Пол</label>
            <select name="gender"><option value="">—</option><option value="m">М</option><option value="f">Ж</option></select>
          </div>
          <div class="form-group"><label>Регион *</label>
            <select name="region" required><option value="ВКО">ВКО</option><option value="Абай">Абай</option></select>
          </div>
        </div>
        <div class="form-row">
          <div class="form-group"><label>Разряд</label><input type="text" name="razryad" maxlength="40" placeholder="б/р, III, II, I, КМС, МС"></div>
          <div class="form-group"><label>FIDE ID (если есть)</label><input type="text" name="fide_id" maxlength="20"></div>
        </div>
        <div class="form-group"><label>Lichess ник *</label><input type="text" name="lichess_nick" required maxlength="40" placeholder="например, Tleukhanov"></div>
        <p class="form-hint">Блиц-рейтинг подтянется с Lichess автоматически. FIDE ID виден только администратору.</p>
        <div id="reg-result"></div>
        <button class="btn btn-primary" type="submit">Отправить заявку</button>
      </form>
    </div>`;
  slot.querySelector('#close-reg').addEventListener('click', () => { slot.innerHTML = ''; });
  slot.querySelector('#reg-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = form.querySelector('button[type="submit"]');
    const result = form.querySelector('#reg-result');
    const data = Object.fromEntries(new FormData(form).entries());
    data.birth_year = data.birth_year ? Number(data.birth_year) : null;
    button.disabled = true;
    result.innerHTML = '';
    try {
      const resp = await fetch('/api/registrations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(body.detail || `HTTP ${resp.status}`);
      result.innerHTML = '<div class="alert alert-success">Заявка отправлена! После одобрения вы появитесь в стартовом списке.</div>';
      form.reset();
    } catch (error) {
      result.innerHTML = `<div class="alert alert-error">${esc(error.message)}</div>`;
    } finally {
      button.disabled = false;
    }
  });
}

async function renderTournament(app) {
  let info;
  let players;
  try {
    [info, players] = await Promise.all([api('/api/tournament'), api('/api/registrations')]);
  } catch {
    app.innerHTML = '<div class="alert alert-error">Нет связи с API.</div>';
    return;
  }
  const rows = players.length
    ? players.map((player, index) => startRow(player, index + 1)).join('')
    : '<tr><td colspan="8" class="center">Пока никто не зарегистрирован.</td></tr>';
  const federations = (info.federations || []).join(' / ');
  app.innerHTML = `
    <h1>${esc(info.name)}</h1>
    <div class="card">
      <div class="tournament-meta">
        <span class="badge badge-blue">${esc(info.time_control)}</span>
        <span class="badge badge-neutral">${info.rounds} туров</span>
        <span class="badge badge-neutral">${esc(info.date)}</span>
        <span class="badge badge-good">${esc(federations)}</span>
      </div>
      <p>Регистрация открыта. Заявки проходят модерацию — после одобрения игрок появляется в стартовом списке.</p>
      <button class="btn btn-primary" id="show-reg">Зарегистрироваться</button>
    </div>
    <div id="reg-slot"></div>
    <h2>Стартовый список</h2>
    <div class="card"><div class="table-wrap"><table>
      <thead><tr><th>№</th><th>Разряд</th><th>Имя</th><th>Lichess</th><th>Рейтинг</th><th>Пол</th><th>Возраст</th><th>Регион</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div></div>`;
  app.querySelector('#show-reg').addEventListener('click', () => showRegistrationForm(app));
  app.querySelectorAll('[data-player]').forEach((link) => {
    link.addEventListener('click', (event) => {
      event.preventDefault();
      openPlayer(link.dataset.player);
    });
  });
}

async function openPlayer(nick) {
  let data;
  try {
    data = await api(`/api/players/${encodeURIComponent(nick)}`);
  } catch {
    window.alert('Не удалось загрузить профиль игрока.');
    return;
  }
  const registration = data.registration || {};
  const perfs = data.perfs || {};
  const member = data.member || {};
  const blitz = perfs.blitz ?? member.blitz ?? registration.blitz_rating;
  const fields = [
    ['Имя', esc(registration.name || '—')],
    ['Разряд', esc(registration.razryad || '—')],
    ['Год рождения', registration.birth_year || '—'],
    ['Регион', esc(registration.region || '—')],
    ['Lichess', `<a href="${esc(data.lichess_url)}" target="_blank" rel="noopener">${esc(data.nick)}</a>`],
    ['Блиц', blitz ?? '—'],
    ['Рапид', perfs.rapid ?? member.rapid ?? '—'],
    ['Пуля', perfs.bullet ?? member.bullet ?? '—'],
    ['Перфоманс', '—'],
    ['Очки', '—'],
    ['Место', '—'],
  ];
  const body = fields.map(([key, value]) => `<tr><th>${key}</th><td>${value}</td></tr>`).join('');
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal">
      <div class="modal-header">
        <strong>${esc(registration.name || data.nick)}</strong>
        <button class="btn btn-link" data-close aria-label="Закрыть">✕</button>
      </div>
      <table class="profile-table"><tbody>${body}</tbody></table>
      <p class="form-hint">Перфоманс, очки и место появятся после турнира.</p>
    </div>`;
  overlay.addEventListener('click', (event) => {
    if (event.target === overlay || event.target.hasAttribute('data-close')) overlay.remove();
  });
  document.body.appendChild(overlay);
}

function render() {
  const app = document.getElementById('app');
  if (state.view === 'tournament') return renderTournament(app);
  if (state.view === 'tournaments') return renderTournaments(app);
  if (state.view === 'activity') return renderActivity(app);
  return renderTop(app);
}

setupTheme();
setupNav();
navigate('top');
