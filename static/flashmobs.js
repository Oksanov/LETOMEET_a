async function loadFlashmobs() {
  if (!currentUser) return {today: '', flashmobs: []};
  return clubRequest('/api/flashmobs');
}

function flashmobPhase(item, today) {
  if (!item.published) return 'draft';
  if (item.starts > today) return 'upcoming';
  return item.ends < today ? 'past' : 'active';
}

function flashmobFilters(data) {
  const active = data.flashmobs.filter(item => flashmobPhase(item, data.today) === 'active');
  const upcoming = data.flashmobs.some(item => flashmobPhase(item, data.today) === 'upcoming');
  if (!active.length && !upcoming) return '';
  return `<fieldset class="flash-filters flash-panel"><legend>Флешмобы ✨</legend>
    ${active.map(item => `<label class="flash-filter"><input type="checkbox" name="flashmob" value="${item.id}" ${filters.flashmob.includes(String(item.id)) ? 'checked' : ''}>${escapeHtml(item.name)}</label>`).join('')}
    ${upcoming ? '<a href="#flashmobs/upcoming">Посмотреть будущие...</a>' : ''}
  </fieldset>`;
}

async function bindEventFlashmob(form, values) {
  const field = form.querySelector('#event-flashmob-field');
  try {
    const data = await loadFlashmobs();
    if (!form.isConnected) return;
    const available = data.flashmobs.filter(item => item.published && item.ends >= data.today);
    const selected = String(values?.flashmob_id ?? '');
    const missing = selected && !available.some(item => String(item.id) === selected);
    field.innerHTML = `<label class="field">Добавить событие к Флешмобу
      <select name="flashmob_id">
        <option value="">Без флешмоба</option>
        ${available.map(item => `<option value="${item.id}">${escapeHtml(item.name)}</option>`).join('')}
        ${missing ? `<option value="${escapeHtml(selected)}">${escapeHtml(values.flashmob_name || 'Текущий флешмоб недоступен')}</option>` : ''}
      </select>
    </label><p class="small muted">Добавляйте событие, только если это заранее было согласовано с организаторами флешмоба. Флешмоб является официальным делом. Если организатор не подтвердит, что вы заранее согласовали событие, его вернут вам на доработку.</p>`;
    form.elements.flashmob_id.value = selected;
  } catch (error) {
    field.innerHTML = `<p class="small error">${escapeHtml(error.message)}</p>`;
  }
}

function flashmobDates(item) {
  const display = value => new Date(value + 'T12:00:00').toLocaleDateString('ru-RU');
  return item.starts === item.ends ? display(item.starts) : display(item.starts) + ' – ' + display(item.ends);
}

function flashmobCard(item) {
  return `<a class="flash-card flash-panel" href="#flashmob/${item.id}">
    <span class="flash-date">${flashmobDates(item)}</span>
    <h3>${escapeHtml(item.name)}</h3>
    <p>${escapeHtml(item.organizer)}</p>
  </a>`;
}

function flashmobGuest() {
  content.innerHTML = '<section class="empty"><h1>Флешмобы ✨✨</h1><p>Зарегистрируйтесь, чтобы увидеть.</p><div class="actions"><a class="primary" href="#register">Регистрация</a><a href="#login">Войти</a></div></section>';
}

async function flashmobsPage(upcoming) {
  if (!currentUser) return flashmobGuest();
  const route = location.hash;
  content.innerHTML = '<p class="muted" role="status">Загружаем флешмобы…</p>';
  try {
    const data = await loadFlashmobs();
    if (location.hash !== route) return;
    const section = (phase, title, empty = '') => {
      const items = data.flashmobs.filter(item => flashmobPhase(item, data.today) === phase);
      if (phase === 'past') items.sort((a,b) => b.ends.localeCompare(a.ends));
      return items.length || empty ? `<section class="flash-section flash-${phase}" id="flash-${phase}"><h2>${title}</h2>
        ${items.length ? `<div class="flash-grid">${items.map(flashmobCard).join('')}</div>` : `<p class="muted">${empty}</p>`}</section>` : '';
    };
    content.innerHTML = `<section class="flash-page">
      <h1>Флешмобы ✨✨</h1>
      ${section('active', 'Сейчас', 'Сейчас флешмобов нет.')}
      ${section('upcoming', 'Будущие')}
      ${section('past', 'Недавно прошедшие')}
      ${section('draft', 'Черновики с вашим участием')}
      <p class="small muted flash-footer">Если хотите добавить свой флешмоб, пишите вот <a href="https://t.me/oksanapank" target="_blank" rel="noopener noreferrer">сюда</a> :D</p>
    </section>`;
    if (upcoming) requestAnimationFrame(() => content.querySelector('#flash-upcoming')?.scrollIntoView());
  } catch (error) {
    if (location.hash === route) content.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  }
}

function flashmobForm(item, admin) {
  return `<form class="flash-form">
    <div class="form-grid">
      <label class="field full">Название<input name="name" maxlength="150" required placeholder="Например, Неделя географии" value="${escapeHtml(item.name)}"></label>
      <label class="field full">Официальные организаторы<input name="organizer" maxlength="200" required placeholder="Например, кафедра географии" value="${escapeHtml(item.organizer)}"></label>
      <label class="field">Начало<input name="starts" type="date" required value="${escapeHtml(item.starts)}"></label>
      <label class="field">Окончание<input name="ends" type="date" required value="${escapeHtml(item.ends)}"></label>
      <label class="field full">Описание<textarea name="description" rows="5" maxlength="6000" required placeholder="Что будет происходить и как принять участие?">${escapeHtml(item.description)}</textarea></label>
      <label class="field full">Дополнительные теги <span class="small muted">Через запятую, до 12 тегов</span><input name="tags" maxlength="800" value="${escapeHtml((item.tags || []).join(', '))}" placeholder="Например, экология, путешествия"></label>
      ${admin ? `<label class="field full">Школьная почта соавторов <span class="small muted">Через запятую. Соавторы должны быть зарегистрированы на LETOMEET.</span><textarea rows="2" name="authors">${escapeHtml((item.authors || []).join(', '))}</textarea></label>` : ''}
    </div>
    <div class="actions">
      ${admin
        ? `<button class="primary" type="submit" value="publish">${item.published ? 'Сохранить опубликованным' : 'Опубликовать'}</button><button class="secondary" type="submit" value="draft">${item.published ? 'Снять с публикации' : 'Сохранить черновик'}</button>`
        : '<button class="primary" type="submit">Отправить правки</button>'}
    </div>
    <p class="small" role="status"></p>
  </form>`;
}

function bindFlashmobForm(form, item, admin, onSaved) {
  form.onsubmit = async event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    const split = value => value.split(/[\n,]+/).map(piece => piece.trim()).filter(Boolean);
    data.tags = split(data.tags);
    data.version = item.version;
    if (admin) {
      data.authors = split(data.authors);
      data.published = event.submitter?.value !== 'draft';
    }
    const route = admin
      ? '/api/admin/flashmobs' + (item.id ? '/' + item.id : '')
      : `/api/flashmobs/${item.id}/proposal`;
    const status = form.querySelector('[role="status"]');
    status.textContent = '';
    const buttons = [...form.querySelectorAll('button[type="submit"]')];
    buttons.forEach(button => button.disabled = true);
    try {
      await clubRequest(route, clubJSON(admin && item.id ? 'PUT' : 'POST', data));
      if (form.isConnected) await onSaved();
    } catch (error) {
      status.textContent = error.message;
      status.classList.add('error');
    } finally {
      buttons.forEach(button => button.disabled = false);
    }
  };
}

function flashDescription(item) {
  return `<p class="flash-description">${escapeHtml(item.description)}</p><div class="chips">
    ${item.tags.map(tag => `<span class="tag flash-tag">${escapeHtml(tag)}</span>`).join('')}
  </div>`;
}

async function flashmobPage(id) {
  if (!currentUser) return flashmobGuest();
  const route = location.hash;
  content.innerHTML = '<p class="muted" role="status">Загружаем флешмоб…</p>';
  try {
    const item = await clubRequest(`/api/flashmobs/${id}`);
    if (location.hash !== route) return;
    const proposal = item.proposal;
    const proposalLabels = {pending:'Правки на модерации.', approved:'Правки одобрены.', rejected:'Правки отклонены.'};
    content.innerHTML = `<article class="flash-page">
      <a class="back" href="#flashmobs">← Все флешмобы</a>
      <section class="flash-panel flash-hero">
        <p class="flash-date">${flashmobDates(item)}${item.published ? '' : ' · Черновик'}</p>
        <h1>${escapeHtml(item.name)}</h1>
        <p class="flash-organizer">${escapeHtml(item.organizer)}</p>
        ${flashDescription(item)}
        ${item.published ? '<button class="secondary" id="flash-follow" type="button"></button><p class="small" id="flash-follow-status" role="status"></p>' : ''}
      </section>
      <section class="flash-section"><h2>События флешмоба</h2>
        ${item.events.length ? `<ul class="flash-event-links">${item.events.map(event => `<li><a href="#event/${event.id}">${escapeHtml(event.title)}</a> <span class="muted">${dateLabel(event.date)} · ${escapeHtml(event.time)}</span></li>`).join('')}</ul>` : '<p class="muted">Одобренных событий пока нет.</p>'}
      </section>
      ${item.can_propose ? `<details class="flash-panel flash-section" ${proposal ? 'open' : ''}><summary>Предложить правки</summary>
        ${proposal ? `<p>${proposalLabels[proposal.status]} ${escapeHtml(proposal.comment || '')}</p>` : ''}
        ${flashmobForm({...item, ...(proposal?.status === 'approved' ? null : proposal?.changes)}, false)}
      </details>` : ''}
    </article>`;
    const follow = content.querySelector('#flash-follow');
    if (follow) bindNoticeFollow(follow, content.querySelector('#flash-follow-status'), 'flashmob', id, item.following);
    const form = content.querySelector('.flash-form');
    if (form) bindFlashmobForm(form, item, false, () => flashmobPage(id));
  } catch (error) {
    if (location.hash === route) content.innerHTML = `<p class="error">${escapeHtml(error.message)}</p><a href="#flashmobs">Все флешмобы</a>`;
  }
}

async function loadAdminFlashmobs(host) {
  if (!host) return;
  try {
    const data = await clubRequest('/api/admin/flashmobs');
    if (!host.isConnected) return;
    const groups = [['active','Текущие'],['upcoming','Будущие'],['draft','Черновики'],['past','Прошедшие']];
    const pending = data.proposals.filter(proposal => proposal.status === 'pending');
    host.innerHTML = `<details class="flash-panel flash-admin-item"><summary>Добавить Флешмоб</summary>${flashmobForm({}, true)}</details>
      ${groups.map(([phase, label]) => {
        const items = data.flashmobs.filter(item => flashmobPhase(item, data.today) === phase);
        return items.length ? `<h3>${label}</h3><div class="flash-grid">${items.map(item => `<details class="flash-panel flash-admin-item" data-flashmob="${item.id}">
          <summary><strong>${escapeHtml(item.name)}</strong><span class="flash-date">${flashmobDates(item)}</span></summary>
          ${item.published ? `<p><a href="#flashmob/${item.id}">Открыть страницу</a></p>` : ''}
          ${flashmobForm(item, true)}
        </details>`).join('')}</div>` : '';
      }).join('')}
      <details class="flash-panel flash-section" ${pending.length ? 'open' : ''}><summary>Правки соавторов (${pending.length})</summary>
        ${pending.length ? pending.map((proposal, index) => `<form class="flash-review" data-proposal="${index}">
          <h3>${escapeHtml(proposal.changes.name)}</h3>
          <p>Соавтор · ${escapeHtml(proposal.author)} · ${flashmobDates(proposal.changes)}</p>
          <a href="#flashmob/${proposal.flashmob_id}">Текущая версия</a>
          <p>${escapeHtml(proposal.changes.organizer)}</p>
          ${flashDescription(proposal.changes)}
          <label class="field">Комментарий<textarea name="comment" maxlength="2000" rows="2" placeholder="Обязателен при отклонении"></textarea></label>
          <div class="actions"><button class="primary" value="approved" type="submit">Одобрить и опубликовать</button><button class="secondary" value="rejected" type="submit">Отклонить правку</button></div>
          <p class="small error" role="alert"></p>
        </form>`).join('') : '<p class="muted">Правок на модерации нет.</p>'}
      </details>`;
    host.querySelectorAll('.flash-form').forEach(form => {
      const id = Number(form.closest('[data-flashmob]')?.dataset.flashmob);
      bindFlashmobForm(form, data.flashmobs.find(item => item.id === id) || {}, true, () => loadAdminFlashmobs(host));
    });
    host.querySelectorAll('.flash-review').forEach(form => {
      const proposal = pending[Number(form.dataset.proposal)];
      form.onsubmit = async event => {
        event.preventDefault();
        if (form.dataset.saving) return;
        form.dataset.saving = 'true';
        try {
          await clubRequest(`/api/admin/flashmobs/${proposal.flashmob_id}/proposals/${proposal.author_id}`,
            clubJSON('POST', {status: event.submitter.value, comment: form.elements.comment.value, version: proposal.version}));
          if (form.isConnected) await loadAdminFlashmobs(host);
        } catch (error) {
          form.querySelector('[role="alert"]').textContent = error.message;
        } finally {
          delete form.dataset.saving;
        }
      };
    });
  } catch (error) {
    host.textContent = error.message;
  }
}
