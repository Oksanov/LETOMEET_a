const CLUB_REGULAR = 'Регулярная встреча клуба';
const CLUB_SPECIAL = 'Специальная встреча клуба';
const clubFrequencies = {
  daily: 'Каждый день', weekly: 'Каждую неделю', biweekly: 'Раз в 2 недели',
  triweekly: 'Раз в 3 недели', monthly: 'Раз в месяц'
};
const clubWeekdays = ['Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота', 'Воскресенье'];
const clubStatuses = {pending: 'На модерации', approved: 'Опубликовано', revision: 'На доработке', rejected: 'Отклонено'};

async function clubRequest(url, options) {
  const response = await fetch(url, options);
  const data = await readResponse(response);
  if (!response.ok) throw new Error(data.error || 'Не удалось загрузить клубы.');
  return data;
}

function clubJSON(method, data) {
  return {method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)};
}

function clubError(host, error) {
  if (host?.isConnected || host === content) {
    host.innerHTML = '<p class="error" role="alert">' + escapeHtml(error.message) + '</p>';
  }
}

function clubScheduleText(schedule) {
  if (!schedule?.frequency) return 'Без регулярных встреч';
  const day = schedule.frequency === 'daily' ? '' : ' · ' + clubWeekdays[schedule.weekday];
  return clubFrequencies[schedule.frequency] + day + ' · ' + schedule.time + '–' + schedule.end;
}

function eventRecurrence(event) {
  return event.club_frequency ? clubFrequencies[event.club_frequency] : (event.regular ? 'Каждую неделю' : '');
}

function clubsHomePage() {
  content.innerHTML = `<section class="home home-start clubs-start" aria-label="Клубы">
    <div class="home-choices">
      <a class="home-choice" href="#clubs/list"><span>Список клубов</span><span class="arrow" aria-hidden="true">↗</span></a>
      <a class="home-choice" href="#clubs/create"><span>Добавить страницу клуба</span><span class="arrow" aria-hidden="true">+</span></a>
    </div></section>`;
}

function clubImage(club, extraClass = '') {
  return club.image_url ? `<img class="club-avatar ${extraClass}" src="${escapeHtml(club.image_url)}" alt="">` :
    `<span class="club-avatar club-initial ${extraClass}" aria-hidden="true">${escapeHtml(Array.from(club.name)[0].toUpperCase())}</span>`;
}

function clubCreatorMarkup(names, photo = null, organizers = null) {
  const items = organizers?.length ? organizers : names ? [{name:names,avatar_url:photo}] : [];
  if (!items.length) return '';
  return `<div class="club-organizers-display"><span>Организаторы:</span>${items.map(item=>`<span class="club-creators">${item.avatar_url ? `<img src="${escapeHtml(item.avatar_url)}" alt="" loading="lazy">` : ''}<span>${escapeHtml(item.name)}</span></span>`).join('')}</div>`;
}

function clubTags(club) {
  return [club.activity, club.duration, club.place, club.schedule?.frequency ? clubFrequencies[club.schedule.frequency] : 'Без регулярного сбора']
    .filter(Boolean).map(tag => `<span class="tag">${escapeHtml(tag)}</span>`).join('');
}

const clubFilters = {activity:[], duration:[], place:[], frequency:[]};
async function clubsListPage() {
  const hash = location.hash;
  const groups = [...filterGroups.filter(group => ['activity','duration'].includes(group.key)),
    {key:'frequency', label:'Регулярный сбор', options:[...Object.values(clubFrequencies),'Без регулярного сбора']}];
  content.innerHTML = `<a class="back" href="#clubs">← Клубы</a><h1>Список клубов</h1>
    <div class="catalog-layout">
      <button class="mobile-filter-toggle secondary" id="mobile-filter-toggle" type="button" aria-expanded="false" aria-controls="catalog-filter-panel">☷ Фильтры</button>
      <aside class="sidebar" id="catalog-filter-panel"><div class="catalog-filters"><h2>Фильтры клубов</h2>
      <button type="button" class="plain mobile-filter-close" id="mobile-filter-close">Закрыть ×</button>
      <form id="club-filter-form">${filterFields(groups,clubFilters,false)}<button type="button" class="plain" id="reset-clubs">Сбросить фильтры</button></form></div></aside>
      <section id="results" aria-live="polite">Загрузка…</section></div>`;
  const host = content.querySelector('#results');
  try {
    const clubs = await clubRequest('/api/clubs');
    if (location.hash !== hash || !host.isConnected) return;
    const form = content.querySelector('#club-filter-form');
    const toggle = content.querySelector('#mobile-filter-toggle');
    const panel = content.querySelector('#catalog-filter-panel');
    const close = () => {panel.classList.remove('is-open');toggle.setAttribute('aria-expanded','false');};
    toggle.onclick = () => toggle.setAttribute('aria-expanded',String(panel.classList.toggle('is-open')));
    content.querySelector('#mobile-filter-close').onclick = close;
    panel.onkeydown = event => {if(event.key==='Escape'){close();toggle.focus();}};
    function update() {
      const filtered = clubs.filter(club => groups.every(group => {
        const values = clubFilters[group.key];
        if (!values.length) return true;
        const value = group.key === 'frequency' ? (clubFrequencies[club.schedule?.frequency] || 'Без регулярного сбора') : club[group.key];
        return values.some(selected => group.key === 'place' ? locationMatches(value,selected) : value === selected);
      }));
      host.innerHTML = `<div class="list-heading"><p>Найдено: ${filtered.length}</p></div>` +
        (filtered.length ? filtered.map(club => `<a href="#club/${club.id}" class="club-list-card event-card event-card-${PROFILE_EVENT_COLORS.some(c=>c[0]===club.card_color)?club.card_color:'cream'} club-event-card">
          ${clubImage(club)}<div class="club-list-copy"><div class="event-card-title"><span class="event-card-emoji">${escapeHtml(resolveCardEmoji(club))}</span><h2>${escapeHtml(club.name)}</h2></div>
          <p>${escapeHtml(club.summary || club.description.slice(0,220))}</p>
          <div class="chips">${clubTags(club)}</div>${clubCreatorMarkup(club.creator_names || club.representative, club.creator_avatar_url, club.organizers)}
          <p class="small muted">${escapeHtml(clubScheduleText(club.schedule))}</p></div></a>`).join('') : '<p class="muted">Подходящих клубов нет.</p>');
    }
    form.onchange = () => {const data = new FormData(form);for(const group of groups)clubFilters[group.key]=data.getAll(group.key);update();};
    form.onsubmit = event => event.preventDefault();
    form.querySelector('#reset-clubs').onclick = () => {for(const group of groups)clubFilters[group.key]=[];form.querySelectorAll('input[type=checkbox]').forEach(input=>input.checked=false);update();};
    update();
  } catch (error) { clubError(host, error); }
}

async function clubDetailPage(id) {
  const hash = location.hash;
  content.innerHTML = '<a class="back" href="#clubs/list">← К списку клубов</a><div id="club-detail">Загрузка…</div>';
  const host = content.querySelector('#club-detail');
  try {
    const club = await clubRequest('/api/clubs/' + id);
    if (location.hash !== hash || !host.isConnected) return;
    const owner = currentUser?.id === club.owner_id;
    host.innerHTML = `<article class="club-detail">
      ${club.account_hidden ? `<p class="notice">${owner ? ACCOUNT_NOTICE : 'Аккаунт представителя на модерации. Клуб скрыт.'}</p>` : ''}
      ${club.change_status ? `<p class="notice">${club.change_status === 'pending' ? 'Изменения на модерации. Текущая страница опубликована.' : escapeHtml(club.change_comment || 'Изменения рассмотрены.')}</p>` : ''}
      ${club.status !== 'approved' ? `<p class="notice">${escapeHtml(clubStatuses[club.status])}${club.moderation_comment ? ' · ' + escapeHtml(club.moderation_comment) : ''}</p>` : ''}
      <div class="club-banner">${club.banner_url ? `<img src="${escapeHtml(club.banner_url)}" alt="Баннер клуба">` : ''}</div>
      <div class="club-detail-body">
        <div class="club-identity">${clubImage(club)}<div><h1>${escapeHtml(resolveCardEmoji(club))} ${escapeHtml(club.name)}</h1><p class="muted">Представитель: ${escapeHtml(club.representative)}</p></div></div>
        <p class="description">${escapeHtml(club.description)}</p>
        ${clubCreatorMarkup(club.creator_names || club.representative, club.creator_avatar_url, club.organizers)}<div class="chips">${clubTags(club)}</div>
        <section class="form-section"><h2>Регулярный сбор</h2><p>${escapeHtml(clubScheduleText(club.schedule))}</p>
          ${club.schedule.frequency ? `<p>${escapeHtml(club.schedule.place)} · ${escapeHtml(club.schedule.room)}</p>` : ''}
        </section>
        ${owner ? clubOwnerActions(club) : ''}
        ${owner || (club.status === "approved" && !club.account_hidden) ? '<section class="form-section" id="club-membership-panel">Загрузка…</section>' : ''}
        <section class="form-section"><h2>Ближайшие встречи</h2>
          ${club.events.length ? club.events.map(event => `<a class="club-meeting-link" href="#event/${event.id}"><strong>${escapeHtml(event.title)}</strong><span class="small muted">${dateLabel(event.date)} · ${escapeHtml(event.time)} · ${escapeHtml(event.room)}</span><span class="tag">${escapeHtml(event.type)}</span></a>`).join('') : '<p class="muted">Нет предстоящих встреч.</p>'}
        </section>
      </div></article>`;
    await loadClubMembership(host.querySelector("#club-membership-panel"),club);
  } catch (error) { clubError(host, error); }
}

function clubOwnerActions(club) {
  if (club.status === 'approved') return `<div class="actions"><a class="primary" href="#clubs/event/${club.id}">Создать событие от лица клуба</a><a class="secondary" href="#clubs/edit/${club.id}">Редактировать клуб</a></div>`;
  if (['pending', 'revision'].includes(club.status)) return `<div class="actions"><a class="secondary" href="#clubs/edit/${club.id}">Редактировать заявку</a></div>`;
  return '';
}

async function loadMyClubs(host) {
  if (!host) return;
  try {
    const clubs = await clubRequest('/api/me/clubs');
    if (!host.isConnected) return;
    host.innerHTML = clubs.map(club => `<article class="account-event club-account-card"><div><h3><a href="#club/${club.id}">${escapeHtml(club.name)}</a></h3>
      <p class="meta">Статус: ${escapeHtml(clubStatuses[club.status])}</p>
      ${club.change_status ? `<p class="notice">${club.change_status === 'pending' ? 'Изменения на модерации' : escapeHtml(club.change_comment || 'Изменения рассмотрены')}</p>` : ''}
      ${club.moderation_comment ? `<p class="error">${escapeHtml(club.moderation_comment)}</p>` : ''}</div>
      <div class="account-event-actions"><a class="secondary" href="#club/${club.id}">Открыть</a>${clubOwnerActions(club)}</div></article>`).join('') +
      '<a class="secondary" href="#clubs/create">Добавить страницу клуба</a>';
  } catch (error) { clubError(host, error); }
}

async function loadAdminClubs(host) {
  if (!host) return;
  try {
    const clubs = await clubRequest('/api/admin/clubs');
    if (!host.isConnected) return;
    const sections = [['pending','К модерации'], ['changes','Изменения клубов'], ['approved','Опубликованные'], ['revision','На доработке'], ['rejected','Отклонённые']];
    host.innerHTML = sections.map(([status, label]) => {
      const rows = clubs.filter(club => status === 'changes' ? club.status === 'approved' && club.change_status === 'pending' : club.status === status);
      return `<details class="admin-event-module" ${['pending','changes'].includes(status) ? 'open' : ''}><summary>${label} <span class="tag">${rows.length}</span></summary>
      ${rows.map(original => {
        const proposed = status === 'changes';
        const club = proposed ? {...original, ...original.pending_changes, ...original.pending_changes.presentation, schedule: JSON.parse(original.pending_changes.schedule)} : original;
        return `<article class="account-event club-account-card"><div><h3>${escapeHtml(club.name)}</h3><p>Представитель: ${escapeHtml(club.representative)}</p>${clubCreatorMarkup(club.creator_names || club.representative, club.creator_avatar_url, club.organizers)}<div class="chips">${clubTags(club)}</div><p class="description">${escapeHtml(club.description)}</p><p>${escapeHtml(clubScheduleText(club.schedule))}</p>
      ${club.schedule.frequency ? `<p>${escapeHtml(club.schedule.place)} · ${escapeHtml(club.schedule.room)} · ${escapeHtml(club.schedule.contact)}</p>` : ''}
      ${club.moderation_comment ? `<p class="error">${escapeHtml(club.moderation_comment)}</p>` : ''}</div><div class="account-event-actions">
      <a class="secondary" href="#club/${club.id}">Открыть</a>
      ${club.image_url || club.banner_url ? `<div class="club-admin-images">${club.image_url ? `<img src="${escapeHtml(club.image_url)}" alt="Фото клуба">` : ''}${club.banner_url ? `<img src="${escapeHtml(club.banner_url)}" alt="Баннер клуба">` : ''}</div>` : ''}
      ${status === 'pending' || proposed ? `<button class="primary" data-club-id="${club.id}" data-club-change="${proposed}" data-club-status="approved">${proposed ? 'Одобрить изменения' : 'Одобрить'}</button>` : ''}
      ${['pending','approved','changes'].includes(status) ? `<button class="secondary" data-club-id="${club.id}" data-club-change="${proposed}" data-club-status="revision">${status === 'approved' ? 'Снять с публикации' : proposed ? 'Отклонить изменения' : 'Отклонить / на доработку'}</button>` : ''}
      </div></article>`; }).join('') || '<p class="muted">Нет клубов.</p>'}</details>`;
    }).join('') + '<p class="error" data-club-admin-error role="alert"></p>';
    host.onclick = async event => {
      const button = event.target.closest('[data-club-id]');
      if (!button || button.disabled) return;
      const club = clubs.find(item => item.id === Number(button.dataset.clubId));
      const status = button.dataset.clubStatus;
      const decision = status === 'approved' ? '' : await moderationDecision();
      if (status !== 'approved' && !decision) return;
      const destination = status === 'approved' ? status : decision.destination;
      const comment = status === 'approved' ? '' : decision.comment;
      button.disabled = true;
      try {
        await clubRequest('/api/admin/clubs/' + club.id + '/moderate', clubJSON('POST', {status: destination, comment, version: club.version, change: button.dataset.clubChange === "true"}));
        if (host.isConnected) await adminPage();
      } catch (error) {
        if (host.isConnected) host.querySelector('[data-club-admin-error]').textContent = error.message;
      } finally { button.disabled = false; }
    };
  } catch (error) { clubError(host, error); }
}

let clubCreationAccepted = false;

function clubCreationWarning() {
  clubCreationAccepted = false;
  content.innerHTML = `<article class="club-creation-warning" aria-labelledby="club-warning-title">
    <a class="back" href="#clubs">← К клубам</a>
    <h1 id="club-warning-title">! Предупреждение !</h1>
    <p>Стоять! Короче, перед созданием клуба важно понимать, что с этим клубом вы создаёте официальное сообщество в Летово. Очень просим отнестись к этому серьёзно и не создавать клубы по приколу.</p>
    <p>У клуба обязательно должны быть:</p>
    <ul>
      <li>Какая-либо форма постоянства — регулярные сборы или другая деятельность, которая будет продолжаться</li>
      <li>Группа или канал, в котором будет оставляться вся актуальная коммуникация с членами/желающими присоендиниться, информация о деятельности клуба, изменениях и предстоящих встречах</li>
      <li>Организаторы клуба и их актуальные контакты, чтобы любой заинтересовавшийся мог с вами связаться</li>
    </ul>
    <p>Очень важно, чтобы после создания страницы клуб продолжал существовать и чтобы было понятно, кто и где его организовывает, куда и когда можно прийти и с кем можно связаться. Если вы готовы за это ручиться — будем рады видеть ваш клуб на LETOMEET 🫡</p>
    <p>Мы, админы, также будем каким-либо образом подтверждать, что клуб функционирует</p>
    <button class="primary" id="accept-club-warning" type="button">Да, ручаюсь</button>
  </article>`;
  content.querySelector('#accept-club-warning').onclick = () => {
    clubCreationAccepted = true;
    location.hash = 'clubs/create/form';
  };
}

async function clubFormPage(id = null) {
  if (!currentUser) {
    content.innerHTML = '<h1>Добавить страницу клуба</h1><p>Войдите, чтобы подать заявку.</p><a href="#login">Войти</a>';
    return;
  }
  const hash = location.hash;
  let club = {};
  if (id) {
    try { club = await clubRequest('/api/clubs/' + id); }
    catch (error) { if (location.hash === hash) clubError(content, error); return; }
    if (location.hash !== hash) return;
    if (club.owner_id !== currentUser.id || !['pending', 'revision','approved'].includes(club.status)) {
      content.innerHTML = '<p class="notice">Редактирование заявки недоступно.</p><a href="#account">В личный кабинет</a>';
      return;
    }
  }
  if (club.pending_changes) club = {...club, ...club.pending_changes, ...club.pending_changes.presentation, organizers:club.pending_changes.presentation?.organizers, schedule: JSON.parse(club.pending_changes.schedule)};
  const schedule = club.schedule || {};
  const scheduleGroups = filterGroups.filter(group => ['activity', 'duration'].includes(group.key));
  content.innerHTML = `<section class="event-form club-form">
    <a class="back" href="#clubs">← К клубам</a><h1>${id ? 'Редактировать клуб' : 'Добавить страницу клуба'}</h1>
    <p class="muted">${club.status === 'approved' ? 'Изменения будут опубликованы после модерации.' : 'После одобрения вы станете представителем клуба и сможете создавать встречи от его лица.'}</p>
    ${accountModerationNotice()}
    <form id="club-form">
      <div class="form-grid">
        <label class="field full">Название<input name="name" maxlength="150" placeholder="Например, Шахматный клуб" required value="${escapeHtml(club.name || '')}"></label>
        ${cardDesignMarkup(club.card_color || 'cream','Оформление карточки клуба')}
        <label class="field full">Краткое описание<input name="summary" maxlength="300" required value="${escapeHtml(club.summary || '')}" placeholder="Коротко: чем занимается клуб"></label>
        <label class="field full">Описание и детали<textarea name="description" placeholder="Чем занимается клуб, как проходят встречи, где узнавать новости" maxlength="4000" required>${escapeHtml(club.description || '')}</textarea></label>
        ${[['image','Аватарка клуба'],['banner','Баннер клуба']].map(([key,label]) => `<div class="field full club-photo-field"><label for="club-${key}">${label}</label><input type="file" id="club-${key}" accept="image/jpeg,image/png,image/webp" data-club-photo="${key}"><img data-club-preview="${key}" class="club-photo-preview ${key}" alt="" hidden><button type="button" class="secondary" data-club-remove="${key}">Убрать фото</button></div>`).join('')}
      </div>
      <section class="form-section">
        <h2>Регулярный сбор</h2>
        <label class="field">Периодичность<select name="frequency"><option value="">Без регулярного сбора</option>${Object.entries(clubFrequencies).map(([key,label]) => `<option value="${key}">${label}</option>`).join('')}</select></label>
        <div class="form-grid club-schedule" id="club-schedule" hidden>
          <label class="field" id="club-weekday">День недели<select name="weekday">${clubWeekdays.map((label,index) => `<option value="${index}">${label}</option>`).join('')}</select></label>
          <label class="field">Начало<input name="time" type="text" inputmode="numeric" placeholder="ЧЧ:ММ" pattern="([01][0-9]|2[0-3]):[0-5][0-9]" maxlength="5" required></label>
          <label class="field">Окончание<input name="end" type="text" inputmode="numeric" placeholder="ЧЧ:ММ" pattern="([01][0-9]|2[0-3]):[0-5][0-9]" maxlength="5" required></label>
          <label class="field">Где именно<input name="room" placeholder="Кабинет или точное место встречи" list="club-rooms" maxlength="100" required></label><datalist id="club-rooms"></datalist>
          <label class="field full">ЛС представителя<input name="contact" maxlength="200" placeholder="Ник в Telegram или школьная почта" required></label>
          <p class="small muted full">Первая встреча в ближайший выбранный день. Ежемесячная встреча повторяется в ту же по счёту неделю месяца.</p>
        </div>
      </section>
      <section class="form-section"><h2>Теги</h2><div class="form-grid">
        ${scheduleGroups.map(group=>selectField(group.key,group.label,group.options)).join('')}
        ${placeSelectField(filterGroups.find(group => group.key === 'place'))}
      </div></section>
      <section class="form-section"><h2>Организаторы клуба</h2>
        <div id="club-organizer-rows"></div>
        <button type="button" class="secondary" id="add-club-organizer">+ Добавить организатора</button>
      </section>
      <p id="club-form-error" class="error" role="alert"></p><button type="submit" class="primary">Отправить на модерацию</button>
    </form></section>`;
  const form = content.querySelector('#club-form');
  const error = form.querySelector('#club-form-error');
  const fields = form.querySelector('#club-schedule');
  for (const [key, value] of Object.entries({...schedule, activity:club.activity || schedule.activity || '', duration:club.duration || schedule.duration || '', place:club.place || schedule.place || '', card_emoji:club.card_emoji || ''})) {
    if (form.elements[key]) form.elements[key].value = value;
  }
  bindCardDesign(form);
  const updateSchedule = () => {
    fields.hidden = !form.elements.frequency.value;
    for (const input of fields.querySelectorAll('input,select')) input.disabled = fields.hidden;
    const daily = form.elements.frequency.value === 'daily';
    form.querySelector('#club-weekday').hidden = daily;
    form.elements.weekday.disabled = fields.hidden || daily;
    form.elements.duration.required = !fields.hidden;
    form.elements.place.required = !fields.hidden;
  };
  form.elements.place.insertBefore(new Option('Не указано',''),form.elements.place.firstChild);
  form.elements.place.value = club.place || schedule.place || '';
  form.elements.frequency.onchange = updateSchedule;
  updateSchedule();
  loadSchoolRooms().then(rooms => {
    if (form.isConnected) form.querySelector('#club-rooms').innerHTML = rooms.map(room => `<option value="${escapeHtml(room.name)}"></option>`).join('');
  }).catch(() => {});
  const photos = {};
  function bindClubPhoto(input, preview, remove, state, key) {
    function showPhoto() {
      preview.hidden = !state.url;
      if (state.url) preview.src = state.url;
      else preview.removeAttribute('src');
    }
    showPhoto();
    input.onchange = async () => {
      const file = input.files[0];
      if (!file) return;
      const version = ++state.version;
      state.busy = true; state.invalid = false;
      error.textContent = '';
      try {
        if (file.size > 4 * 1024 * 1024) throw new Error('Фото должно быть не больше 4 МБ.');
        const cropped = await cropImageFile(file, {aspect: key === 'banner' ? 3 : 1, width: key === 'banner' ? 1500 : 800});
        if (!cropped || !form.isConnected || state.version !== version) return;
        const body = new FormData(); body.append('image', cropped);
        const uploaded = await clubRequest('/api/upload-image', {method: 'POST', body});
        if (!form.isConnected || state.version !== version) return;
        state.url = uploaded.image_url; showPhoto();
      } catch (failure) { if (state.version === version) {state.invalid = true; error.textContent = failure.message;} }
      finally { if (state.version === version) {state.busy = false; input.value = '';} }
    };
    remove.onclick = () => {
      state.version++; state.busy = false; state.invalid = false; state.url = null; input.value = ''; showPhoto();
    };
  }
  for (const key of ['banner', 'image']) {
    const state = photos[key] = {url: club[key + '_url'] || null, busy:false, invalid:false, version:0};
    bindClubPhoto(form.querySelector(`[data-club-photo="${key}"]`),form.querySelector(`[data-club-preview="${key}"]`),form.querySelector(`[data-club-remove="${key}"]`),state,key);
  }
  const organizers = [];
  const rows = form.querySelector('#club-organizer-rows');
  const add = form.querySelector('#add-club-organizer');
  function addOrganizer(initial = {}) {
    if (organizers.length >= 50) return;
    const row = document.createElement('div');
    row.className = 'club-organizer-row';
    row.innerHTML = `<label class="field">Имя организатора<input data-organizer-name placeholder="Имя и фамилия" required maxlength="100" value="${escapeHtml(initial.name || '')}"></label>
      <div class="field"><label>Аватарка<input type="file" data-organizer-photo accept="image/jpeg,image/png,image/webp"></label>
      <img data-organizer-preview class="club-photo-preview image" alt="" hidden><button type="button" class="plain" data-remove-photo>Убрать фото</button></div>
      <button type="button" class="secondary" data-remove-organizer aria-label="Удалить организатора">×</button>`;
    const state = {url:initial.avatar_url || null,busy:false,invalid:false,version:0,row};
    organizers.push(state);
    rows.append(row);
    bindClubPhoto(row.querySelector('[data-organizer-photo]'),row.querySelector('[data-organizer-preview]'),row.querySelector('[data-remove-photo]'),state,'organizer');
    row.querySelector('[data-remove-organizer]').onclick = () => {
      if (organizers.length === 1) return;
      state.version++;organizers.splice(organizers.indexOf(state),1);row.remove();updateRows();
    };
    updateRows();
  }
  function updateRows() {
    organizers.forEach(item=>item.row.querySelector('[data-remove-organizer]').disabled=organizers.length===1);
    add.disabled=organizers.length>=50;
  }
  const initialOrganizers = club.organizers?.length ? club.organizers : (club.creator_names || currentUser.username || '').split(',').map((name,i)=>({name:name.trim(),avatar_url:i===0?club.creator_avatar_url:null}));
  initialOrganizers.forEach(addOrganizer);
  add.onclick = () => addOrganizer();
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector('[type="submit"]');
    if (button.disabled) return;
    if ([...Object.values(photos),...organizers].some(photo => photo.busy || photo.invalid)) { error.textContent = 'Дождитесь загрузки или исправьте фото.';return; }
    const data = Object.fromEntries(new FormData(form));
    if (data.weekday !== undefined) data.weekday = Number(data.weekday);
    data.image_url = photos.image.url; data.banner_url = photos.banner.url; data.organizers = organizers.map(item=>({name:item.row.querySelector("[data-organizer-name]").value.trim(),avatar_url:item.url}));
    button.disabled = true;
    try {
      const saved = await clubRequest(id ? '/api/clubs/' + id : '/api/clubs', clubJSON(id ? 'PUT' : 'POST', data));
      if (form.isConnected) location.hash = 'club/' + saved.id;
    } catch (failure) { error.textContent = failure.message; }
    finally { button.disabled = false; }
  };
}

async function createClubEventPage(id) {
  const hash = location.hash;
  try {
    const club = await clubRequest('/api/clubs/' + id);
    if (location.hash !== hash) return;
    if (!currentUser || club.owner_id !== currentUser.id || club.status !== 'approved') {
      content.innerHTML = '<p class="notice">Создавать встречи может представитель опубликованного клуба.</p><a href="#account">В личный кабинет</a>';
      return;
    }
    createPage(null, club);
  } catch (error) { if (location.hash === hash) clubError(content, error); }
}
