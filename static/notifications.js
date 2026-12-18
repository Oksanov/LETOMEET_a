function pushSupported() {
  return window.isSecureContext && 'Notification' in window && 'PushManager' in window && 'serviceWorker' in navigator;
}

function requestPushPermission() {
  if (pushSupported() && Notification.permission === 'default') return Notification.requestPermission();
  return Promise.resolve(pushSupported() ? Notification.permission : 'unsupported');
}

function applicationServerKey(value) {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(value.length / 4) * 4, '=');
  return Uint8Array.from(atob(base64), char => char.charCodeAt(0));
}

async function enablePushDevice(permission) {
  if (permission === 'unsupported') throw new Error('В этом браузере уведомления недоступны.');
  if (permission === 'denied') throw new Error('Разрешите уведомления для LETOMEET в настройках браузера.');
  if (permission !== 'granted') throw new Error('Разрешите уведомления, чтобы получать их.');
  const settings = await clubRequest('/api/me/notifications');
  if (!settings.public_key) throw new Error('Отправка уведомлений пока не настроена.');
  await navigator.serviceWorker.register('/push-worker.js');
  const registration = await navigator.serviceWorker.ready;
  let subscription = await registration.pushManager.getSubscription();
  if (!subscription) {
    subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true, applicationServerKey: applicationServerKey(settings.public_key)
    });
  }
  await clubRequest('/api/me/notifications/device', clubJSON('POST', subscription.toJSON()));
}

async function disconnectPushDevice() {
  if (!pushSupported()) return;
  const registration = await navigator.serviceWorker.getRegistration('/push-worker.js');
  const subscription = await registration?.pushManager.getSubscription();
  if (!subscription) return;
  await clubRequest('/api/me/notifications/device', clubJSON('DELETE', {endpoint: subscription.endpoint}));
  await subscription.unsubscribe();
}

function notificationsMarkup() {
  return `<details class="form-section notification-settings" id="notification-settings">
    <summary><h2>Уведомления</h2></summary>
    <p class="muted">Выберите теги, чтобы получать уведомления о новых одобренных событиях.</p>
    <div id="notification-preferences">Загрузка…</div>
    <p id="notification-device-status" class="small" role="status"></p>
    <button class="secondary" type="button" id="enable-notification-device">Включить уведомления в этом браузере</button>
  </details>`;
}

function bindNotificationSettings(host) {
  const button = host.querySelector('#enable-notification-device');
  const status = host.querySelector('#notification-device-status');
  const prefs = host.querySelector('#notification-preferences');
  const activate = async () => {
    button.disabled = true;
    try {
      await enablePushDevice(await requestPushPermission());
      status.textContent = 'Уведомления в этом браузере включены.';
    } catch (error) {
      status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };
  button.onclick = activate;
  host.querySelector('summary').onclick = () => {
    if (!host.open && pushSupported() && Notification.permission === 'default') activate();
  };
  let loaded = false;
  host.ontoggle = async () => {
    if (!host.open || loaded) return;
    loaded = true;
    try {
      const [settings, groups] = await Promise.all([
        clubRequest('/api/me/notifications'),
        clubRequest('/api/filter-groups')
      ]);
      if (!host.isConnected) return;
      prefs.innerHTML = `<form>
        ${groups.filter(group => ['activity', 'type', 'duration'].includes(group.key)).map(group =>
          `<fieldset class="filter-group"><legend>${escapeHtml(group.label)}</legend><div class="chips">
            ${group.options.map(tag => {
              const value = group.key + ':' + tag;
              return `<label class="chip"><input type="checkbox" name="tag" value="${escapeHtml(value)}" ${settings.tags.includes(value) ? 'checked' : ''}>${escapeHtml(tag)}</label>`;
            }).join('')}
          </div></fieldset>`).join('')}
        <div class="actions"><button type="submit" class="primary">Сохранить</button><span class="small" role="status"></span></div>
      </form>
      ${settings.flashmobs.length ? `<p class="small">Вы следите за флешмобами · ${settings.flashmobs.map(item => `<a href="#flashmob/${item.id}">${escapeHtml(item.name)}</a>`).join(', ')}</p>` : ''}`;
      const form = prefs.querySelector('form');
      form.onsubmit = async event => {
        event.preventDefault();
        const submit = form.querySelector('button');
        const feedback = form.querySelector('[role="status"]');
        submit.disabled = true;
        try {
          await clubRequest('/api/me/notifications/tags',
            clubJSON('PUT', {tags: new FormData(form).getAll('tag')}));
          feedback.textContent = 'Теги сохранены.';
          if (pushSupported() && Notification.permission === 'granted') await activate();
        } catch (error) {
          feedback.textContent = error.message;
        } finally {
          submit.disabled = false;
        }
      };
    } catch (error) {
      loaded = false;
      prefs.textContent = error.message;
    }
  };
}

function bindNoticeFollow(button, status, kind, id, following) {
  const update = () => {
    button.textContent = kind === 'flashmob'
      ? following ? 'Перестать следить' : 'Следить'
      : following ? 'Выключить уведомления для этого мероприятия' : 'Включить уведомления для этого мероприятия';
    button.setAttribute('aria-pressed', String(following));
  };
  update();
  button.onclick = async () => {
    button.disabled = true;
    if (!following) {
      // Start the permission prompt in the click gesture.
      const permission = requestPushPermission().catch(() => 'default');
      try {
        await clubRequest(`/api/me/notifications/${kind}/${id}`, {method: 'PUT'});
        following = true;
        await enablePushDevice(await permission);
        status.textContent = 'Уведомления включены.';
      } catch (error) {
        status.textContent = following ? 'Подписка сохранена. ' + error.message : error.message;
      }
    } else {
      try {
        await clubRequest(`/api/me/notifications/${kind}/${id}`, {method: 'DELETE'});
        following = false;
        status.textContent = 'Подписка отключена.';
      } catch (error) {
        status.textContent = error.message;
      }
    }
    update();
    button.disabled = false;
  };
}

function openEventContacts(event) {
  const links = document.querySelector('#dialog-links');
  links.innerHTML = `${contactLinks(event)}<div class="event-notifications">
    <button type="button" class="secondary" id="event-notify">Включить уведомления для этого мероприятия</button>
    <p class="small" id="event-notify-status" role="status"></p>
  </div>`;
  const button = links.querySelector('#event-notify');
  const status = links.querySelector('#event-notify-status');
  bindNoticeFollow(button, status, 'event', event.id, false);
  clubRequest('/api/me/notifications').then(settings => {
    if (button.isConnected && !button.disabled && !status.textContent) {
      bindNoticeFollow(button, status, 'event', event.id, settings.events.includes(event.id));
    }
  }).catch(() => {});
  dialog.showModal();
}
