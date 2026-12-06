// Federation Board — classical chess club UI (vanilla JS).

const state = { view: 'top', board: null, speed: 'overall', year: null, month: null };

// --- API ---

async function api(path) {
  const resp = await fetch(path);
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  return resp.json();
}

// --- Тема ---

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

// --- Утилиты ---

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (ch) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
  ));
}

const MONTH_NAMES = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];
const MONTH_GEN = ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'];

function formatDate(value) {
  if (!value) return '';
  const text = String(value);
  if (/^\d{4}-\d{2}-\d{2}$/.test(text)) {
    const [year, month, day] = text.split('-').map(Number);
    return `${day} ${MONTH_GEN[month - 1]} ${year}`;
  }
  const date = new Date(/^\d+$/.test(text) ? Number(text) : text);
  if (Number.isNaN(date.getTime())) return text;
  return `${date.getDate()} ${MONTH_GEN[date.getMonth()]} ${date.getFullYear()}`;
}

function genderLabel(gender) {
  if (gender === 'm') return 'м';
  if (gender === 'f') return 'ж';
  return '—';
}

function regionClass(region) {
  if (region === 'ВКО') return 'region-vko';
  if (region === 'Абай') return 'region-abay';
  return 'region-neutral';
}

const WHATSAPP_URL = "https://chat.whatsapp.com/CXwHrmHCGK62WzUwS6Hh9R?s=cl&p=i&iam=2";

function waIcon(size = 18) {
  return `<svg class="wa-icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/></svg>`;
}

function rankClass(rank) {
  return rank <= 3 ? `rank-${rank}` : '';
}

// --- Навигация ---

const views = ['top', 'tournament', 'register', 'tournaments', 'activity'];

function navigate(view) {
  if (!views.includes(view)) view = 'top';
  state.view = view;
  // Регистрация — часть турнира: подсвечиваем вкладку «Турнир».
  const activeView = view === 'register' ? 'tournament' : view;
  document.querySelectorAll('#nav a').forEach((link) => {
    link.classList.toggle('active', link.dataset.view === activeView);
  });
  render();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function setupNav() {
  document.addEventListener('click', (event) => {
    const viewLink = event.target.closest('[data-view]');
    if (viewLink) {
      event.preventDefault();
      navigate(viewLink.dataset.view);
      return;
    }
    const playerLink = event.target.closest('[data-player]');
    if (playerLink) {
      event.preventDefault();
      openPlayer(playerLink.dataset.player);
    }
  });
}

// --- Итоги (месяц) ---

const SPEED_NAMES = { rapid: 'Рапид', blitz: 'Блиц', bullet: 'Пуля', overall: 'Общий' };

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
    .map(([nick, points], index) => {
      const rank = index + 1;
      return `<tr class="${rankClass(rank)}">
        <td class="rank-cell"><span class="rank-badge">${rank}</span></td>
        <td><span class="player-link">${esc(nick)}</span></td>
        <td class="col-num points">${points}</td>
      </tr>`;
    })
    .join('');
  const tabs = speeds
    .map((key) => `<button class="btn btn-secondary${key === state.speed ? ' btn-active' : ''}" data-speed="${key}">${SPEED_NAMES[key]}</button>`)
    .join('');
  const body = rows || '<tr><td colspan="3" class="center empty-cell">В этом месяце турниров не было.</td></tr>';
  const prelimNote = (state.year === 2026 && state.month === 12)
    ? '<div class="alert alert-warn">Итоги предварительные — будет античитерская проверка. Призы выдаются только после неё.</div>'
    : '';
  app.innerHTML = `
    <div class="page-head">
      <div>
        <div class="eyebrow">Клубный зачёт</div>
        <h1>Итоги</h1>
      </div>
      <div class="month-nav">
        <button class="btn" data-shift="-1" aria-label="Предыдущий месяц">◀</button>
        <strong>${MONTH_NAMES[state.month - 1]} ${state.year}</strong>
        <button class="btn" data-shift="1" aria-label="Следующий месяц">▶</button>
      </div>
    </div>
    <div class="tabs">${tabs}</div>
    ${prelimNote}
    <div class="card leaderboard"><div class="table-wrap"><table>
      <thead><tr><th class="rank-cell">#</th><th>Игрок</th><th class="col-num">Очки</th></tr></thead>
      <tbody>${body}</tbody>
    </table></div></div>`;
  app.querySelectorAll('[data-speed]').forEach((btn) => {
    btn.addEventListener('click', () => { state.speed = btn.dataset.speed; render(); });
  });
  app.querySelectorAll('[data-shift]').forEach((btn) => {
    btn.addEventListener('click', () => shiftMonth(Number(btn.dataset.shift)));
  });
}

// --- Турнир: стартовый список ---

function joinedBadge(joined) {
  if (joined === true) return ' <span class="badge badge-good" title="Зашёл в Lichess">✓</span>';
  if (joined === false) return ' <span class="badge badge-neutral" title="Ещё не зашёл в Lichess">⏳</span>';
  return '';
}

function startRow(player, num) {
  const nick = esc(player.lichess_nick);
  return `<tr class="${rankClass(num)}">
    <td class="rank-cell"><span class="rank-badge">${num}</span></td>
    <td>${esc(player.razryad || '—')}</td>
    <td><a href="#" class="player-link" data-player="${nick}">${esc(player.name)}</a></td>
    <td><a href="https://lichess.org/@/${encodeURIComponent(player.lichess_nick)}" target="_blank" rel="noopener" class="nick-link">@${nick}</a>${joinedBadge(player.joined_lichess)}</td>
    <td class="col-num"><span class="rating">${player.blitz_rating ?? '—'}</span></td>
    <td>${genderLabel(player.gender)}</td>
    <td class="col-num">${player.age ?? '—'}</td>
    <td><span class="region-badge ${regionClass(player.region)}">${esc(player.region || '—')}</span></td>
  </tr>`;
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
  const federations = (info.federations || []).join(' · ');
  const list = players.map((player, index) => startRow(player, index + 1)).join('');
  const joinedCount = players.filter((player) => player.joined_lichess === true).length;
  const closed = info.registration_open === false || info.finished === true;
  const empty = `
    <div class="empty">
      <div class="empty-icon">♞</div>
      <p>Пока никто не зарегистрирован.</p>
    </div>`;
  const registerAction = closed
    ? '<button class="btn btn-primary" data-view="top">Смотреть итоги</button>'
    : '<button class="btn btn-primary" data-view="register">Зарегистрироваться</button>';
  const instruction = closed
    ? ''
    : `<section class="section">
        <div class="card instruction-card">
          <div class="card-header"><span class="card-title">Инструкция по регистрации</span></div>
          <p class="form-hint">Пошаговая инструкция в PDF — скачайте и следуйте шагам.</p>
          <div class="instruction-actions">
            <a class="btn btn-secondary" href="instruction-ru.pdf" download>Скачать (русский)</a>
            <a class="btn btn-secondary" href="instruction-kk.pdf" download>Скачать (казахский)</a>
          </div>
        </div>
      </section>`;
  const notice = closed
    ? `<div class="alert alert-warn">${esc(info.note || 'Итоги предварительные — будет античитерская проверка. Призы выдаются только после неё.')}</div>`
    : '';
  app.innerHTML = `
    <section class="hero">
      <div class="hero-eyebrow">${closed ? 'Турнир завершён' : 'Предстоящий турнир'}</div>
      <h1 class="hero-title">${esc(info.name)}</h1>
      <div class="hero-meta">
        <span class="chip chip-strong">${esc(info.time_control)}</span>
        <span class="chip">${info.rounds} туров</span>
        <span class="chip">${esc(formatDate(info.date))}${info.time ? ', ' + esc(info.time) : ''}</span>
        <span class="chip chip-brass">${esc(federations)}</span>
      </div>
      <p class="hero-note">${closed ? esc(info.note || 'Турнир завершён.') : 'Заявки проходят модерацию: игрок появляется в стартовом списке только после одобрения организатора.'}</p>
      <div class="hero-actions">
        ${registerAction}
        <a class="btn btn-ghost" href="#startlist">${closed ? 'Участники' : 'Стартовый список'}</a>
        ${info.lichess_url ? `<a class="btn btn-ghost" href="${esc(info.lichess_url)}" target="_blank" rel="noopener">Турнир на Lichess</a>` : ''}
        <a class="btn btn-whatsapp" href="${WHATSAPP_URL}" target="_blank" rel="noopener">${waIcon(16)} Группа WhatsApp</a>
      </div>
    </section>
    ${notice}
    ${instruction}
    <section class="section" id="startlist">
      <div class="section-head">
        <h2>${closed ? 'Участники' : 'Стартовый список'}</h2>
        <span class="section-count">${players.length} участник(ов)${closed ? '' : ` · в Lichess: ${joinedCount}`}</span>
      </div>
      ${players.length
        ? `<div class="card startlist"><div class="table-wrap"><table>
            <thead><tr><th class="rank-cell">#</th><th>Разряд</th><th>Имя</th><th>Lichess</th><th class="col-num">Рейтинг</th><th>Пол</th><th class="col-num">Возраст</th><th>Регион</th></tr></thead>
            <tbody>${list}</tbody>
          </table></div></div>`
        : `<div class="card">${empty}</div>`}
    </section>`;
}

// --- Регистрация (отдельная страница) ---

async function renderRegister(app) {
  let info = {};
  try {
    info = await api('/api/tournament');
  } catch { /* шапка не критична */ }
  const subtitle = [info.name, info.date ? formatDate(info.date) : '', info.time_control]
    .filter(Boolean).join(' · ');
  app.innerHTML = `
    <a class="back-link" href="#" data-view="tournament">← К турниру</a>
    <div class="register-wrap">
      <div class="register-intro">
        <div class="eyebrow">Регистрация</div>
        <h1>Заявка на турнир</h1>
        <p>${esc(subtitle)}</p>
        <ol class="steps">
          <li>Заполните форму и отправьте заявку.</li>
          <li>Организатор рассмотрит её в Telegram.</li>
          <li>После одобрения вы появитесь в стартовом списке.</li>
        </ol>
        <p class="form-hint">Сложности? <a href="instruction-ru.pdf" download>Скачать инструкцию (русский)</a> · <a href="instruction-kk.pdf" download>Скачать (казахский)</a></p>
      </div>
      <form class="card form-card" id="reg-form">
        <div class="form-grid">
          <label class="field field-wide">
            <span>Фамилия и имя <em>*</em></span>
            <input type="text" name="name" required maxlength="80" placeholder="Фамилия и имя" autocomplete="name">
          </label>
          <label class="field field-wide">
            <span>Телефон <em>*</em></span>
            <input type="tel" name="phone" required maxlength="20" placeholder="+7 700 000 00 00" autocomplete="tel">
          </label>
          <label class="field">
            <span>Год рождения</span>
            <input type="number" name="birth_year" min="1900" max="2030" placeholder="2005">
          </label>
          <label class="field">
            <span>Пол</span>
            <select name="gender"><option value="">—</option><option value="m">М</option><option value="f">Ж</option></select>
          </label>
          <label class="field">
            <span>Регион <em>*</em></span>
            <select name="region" required><option value="ВКО">ВКО</option><option value="Абай">Абай</option></select>
          </label>
          <label class="field">
            <span>Разряд <em>*</em></span>
            <select name="razryad" required>
              <option value="" disabled selected>Выберите разряд</option>
              <option value="б/р">б/р</option>
              <option value="3 разряд">3 разряд</option>
              <option value="2 разряд">2 разряд</option>
              <option value="1 разряд">1 разряд</option>
              <option value="КМС">КМС</option>
            </select>
          </label>
          <label class="field field-wide">
            <span>Lichess ник <em>*</em></span>
            <input type="text" name="lichess_nick" required maxlength="40" placeholder="например, Tleukhanov" autocomplete="off" spellcheck="false">
          </label>
          <label class="field field-wide">
            <span>FIDE ID <small>если есть — виден только организатору</small></span>
            <input type="text" name="fide_id" maxlength="20" placeholder="12345678" inputmode="numeric">
          </label>
        </div>
        <p class="form-hint">Блиц-рейтинг подтянется с Lichess автоматически.</p>
        <div id="reg-result"></div>
        <button class="btn btn-primary btn-lg" type="submit">Отправить заявку</button>
      </form>
    </div>`;
  const form = app.querySelector('#reg-form');
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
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
      app.querySelector('.form-card').outerHTML = `
        <div class="card form-card success-panel">
          <div class="success-icon">♞</div>
          <h2>Заявка отправлена</h2>
          <p class="form-hint">Она ушла организатору на модерацию. После одобрения вы появитесь в стартовом списке.</p>
          <a class="btn btn-whatsapp" href="${WHATSAPP_URL}" target="_blank" rel="noopener">${waIcon(18)} Вступить в группу WhatsApp</a>
          <a class="btn btn-secondary" href="#" data-view="tournament">Вернуться к турниру</a>
        </div>`;
    } catch (error) {
      result.innerHTML = `<div class="alert alert-error">${esc(error.message)}</div>`;
      button.disabled = false;
    }
  });
}

// --- Архив турниров ---

async function renderTournaments(app) {
  let items = [];
  try {
    items = await api('/api/tournaments?past=true');
  } catch {
    app.innerHTML = '<div class="alert alert-error">Нет связи с API.</div>';
    return;
  }
  const cards = items.map((item) => {
    const podium = (item.top || []).map((row) => `<li>
      <span class="podium-rank">${row.rank}</span>
      <span class="podium-nick">${esc(row.nick)}</span>
      <span class="podium-score">${row.score}</span>
    </li>`).join('');
    return `<article class="card archive-card">
      <div class="archive-top">
        <span class="badge badge-blue">${esc(item.clock)}</span>
        <span class="archive-date">${esc(formatDate(item.starts_at))}</span>
      </div>
      <h3><a href="${item.link}" target="_blank" rel="noopener">${esc(item.name)}</a></h3>
      <div class="archive-meta">${item.nb_players} участников</div>
      ${podium ? `<ol class="podium">${podium}</ol>` : '<p class="form-hint">Результатов нет</p>'}
    </article>`;
  }).join('');
  app.innerHTML = `
    <div class="page-head">
      <div>
        <div class="eyebrow">История клуба</div>
        <h1>Архив турниров</h1>
      </div>
    </div>
    <div class="grid">${cards || '<div class="card">Пока пусто.</div>'}</div>`;
}

// --- Активность ---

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
    const active = member.is_active ? '<span class="badge badge-good">активен</span>' : '';
    return `<tr>
      <td><span class="player-link">${esc(member.nick)}</span></td>
      <td class="col-num">${member.rapid ?? '—'}</td>
      <td class="col-num">${member.blitz ?? '—'}</td>
      <td class="col-num">${member.bullet ?? '—'}</td>
      <td><span class="badge ${badge}">${member.tier}</span> ${active}</td>
    </tr>`;
  }).join('');
  app.innerHTML = `
    <div class="page-head">
      <div>
        <div class="eyebrow">Состав клуба</div>
        <h1>Активность</h1>
      </div>
    </div>
    <div class="card leaderboard"><div class="table-wrap"><table>
      <thead><tr><th>Игрок</th><th class="col-num">Рапид</th><th class="col-num">Блиц</th><th class="col-num">Пуля</th><th>Тир</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div></div>`;
}

// --- Карточка игрока ---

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
  const result = data.tournament_result || {};
  const blitz = perfs.blitz ?? member.blitz ?? registration.blitz_rating;
  const name = registration.name || data.nick;
  const overlay = document.createElement('div');
  let removeEscape = null;
  const close = () => {
    overlay.remove();
    if (removeEscape) removeEscape();
  };
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal" role="dialog" aria-modal="true">
      <div class="modal-head">
        <div class="modal-avatar" aria-hidden="true">♞</div>
        <div>
          <div class="modal-name">${esc(name)}</div>
          <a class="modal-nick" href="${esc(data.lichess_url)}" target="_blank" rel="noopener">@${esc(data.nick)}</a>
        </div>
        <button class="icon-btn" data-close-modal aria-label="Закрыть">✕</button>
      </div>
      <div class="modal-body">
        <div class="modal-badges">
          ${registration.region ? `<span class="region-badge ${regionClass(registration.region)}">${esc(registration.region)}</span>` : ''}
          ${registration.razryad ? `<span class="badge badge-neutral">${esc(registration.razryad)}</span>` : ''}
        </div>
        <div class="stat-grid">
          <div class="stat-tile"><span class="stat-value">${blitz ?? '—'}</span><span class="stat-label">Блиц</span></div>
          <div class="stat-tile"><span class="stat-value">${perfs.rapid ?? member.rapid ?? '—'}</span><span class="stat-label">Рапид</span></div>
          <div class="stat-tile"><span class="stat-value">${perfs.bullet ?? member.bullet ?? '—'}</span><span class="stat-label">Пуля</span></div>
        </div>
        <dl class="profile-list">
          <div><dt>Год рождения</dt><dd>${registration.birth_year || '—'}</dd></div>
          <div><dt>Пол</dt><dd>${genderLabel(registration.gender)}</dd></div>
          <div><dt>Разряд</dt><dd>${esc(registration.razryad || '—')}</dd></div>
          <div><dt>Регион</dt><dd>${esc(registration.region || '—')}</dd></div>
          <div><dt>Перфоманс</dt><dd>${result.performance ?? '—'}</dd></div>
          <div><dt>Очки</dt><dd>${result.points ?? '—'}</dd></div>
          <div><dt>Место</dt><dd>${result.rank ?? '—'}</dd></div>
          ${result.tie_break != null ? `<div><dt>Тай-брейк</dt><dd>${result.tie_break}</dd></div>` : ''}
        </dl>
        <p class="form-hint">${result.rank ? 'Итоги предварительные — будет античитерская проверка. Призы выдаются только после неё.' : 'Перфоманс, очки и место появятся после турнира.'}</p>
      </div>
    </div>`;
  overlay.addEventListener('click', (event) => {
    if (event.target === overlay) close();
  });
  overlay.querySelector('[data-close-modal]').addEventListener('click', close);
  const onEscape = (event) => { if (event.key === 'Escape') close(); };
  document.addEventListener('keydown', onEscape);
  removeEscape = () => document.removeEventListener('keydown', onEscape);
  document.body.appendChild(overlay);
}

// --- Роутинг ---

function render() {
  const app = document.getElementById('app');
  if (state.view === 'tournament') return renderTournament(app);
  if (state.view === 'register') return renderRegister(app);
  if (state.view === 'tournaments') return renderTournaments(app);
  if (state.view === 'activity') return renderActivity(app);
  return renderTop(app);
}

setupTheme();
setupNav();
navigate('tournament');
