const ACCOUNT_NOTICE = 'Пока изменения в вашем аккаунте не одобрят, они не будут видны.';

function accountModerationNotice(user = currentUser) {
  if (!user || !['pending','rejected'].includes(user.account_status)) return '';
  return `<section class="notice" role="status"><strong>${user.account_status === 'rejected' ? 'Аккаунт отклонён' : 'Аккаунт на модерации'}</strong><p>${ACCOUNT_NOTICE}</p>${user.account_comment ? `<p>Комментарий модератора: ${escapeHtml(user.account_comment)}</p>` : ''}<a href="#account">Личный кабинет</a></section>`;
}

function renderAccountReviews(host, users) {
  const statusLabels = {pending:'К модерации',approved:'Одобрено',rejected:'Отклонено'};
  host.innerHTML = Object.entries(statusLabels).map(([status,label]) => {
    const rows = users.filter(user => (user.account_status || 'approved') === status);
    return `<details class="admin-event-module" ${status==='pending'?'open':''}><summary>${label} <span class="tag">${rows.length}</span></summary>
      ${rows.map(user=>`<article class="account-review"><div class="account-review-identity">${avatarMarkup(user)}<div><strong>${escapeHtml(user.username)}</strong><p class="small muted">${escapeHtml(user.email)}</p><span class="tag">${escapeHtml(user.role)}</span></div></div>
      ${user.banner_url ? `<img class="account-review-banner" src="${escapeHtml(user.banner_url)}" alt="Баннер профиля">` : ''}
      ${user.account_comment ? `<p class="error">${escapeHtml(user.account_comment)}</p>` : ''}
      ${status==='pending' ? `<div class="actions"><button class="primary" data-account-id="${user.id}" data-account-status="approved">Одобрить</button><button class="secondary" data-account-id="${user.id}" data-account-status="rejected">Отклонить</button></div>` : ''}</article>`).join('') || '<p class="muted">Нет аккаунтов.</p>'}</details>`;
  }).join('') + '<p class="error" data-review-error role="alert"></p>';
  host.onclick = async event => {
    const button = event.target.closest('[data-account-id]');
    if(!button || button.disabled) return;
    const user = users.find(item=>item.id===Number(button.dataset.accountId));
    const status = button.dataset.accountStatus;
    const comment = status==='rejected' ? prompt('Причина отклонения аккаунта:') : '';
    if(status==='rejected' && !comment?.trim()) return;
    button.disabled=true;
    try {
      await clubRequest('/api/admin/users/'+user.id+'/moderate',clubJSON('POST',{status,comment,version:user.account_version}));
      if(host.isConnected){await loadUser();await adminPage();}
    } catch(error){if(host.isConnected)host.querySelector('[data-review-error]').textContent=error.message;}
    finally {button.disabled=false;}
  };
}

const membershipLabels = {pending:'Заявка на рассмотрении',approved:'Вы состоите в клубе',rejected:'Заявка отклонена'};

function membershipContactLink(contact) {
  const url = contact.startsWith('@') ? 'https://t.me/'+encodeURIComponent(contact.slice(1)) : 'mailto:'+encodeURIComponent(contact).replace('%40','@');
  return `<a href="${escapeHtml(url)}" ${contact.startsWith('@')?'target="_blank" rel="noopener noreferrer"':''}>${escapeHtml(contact)}</a>`;
}

async function loadClubMembership(host, club) {
  if (!host) return;
  const owner=currentUser?.id===club.owner_id;
  if (!currentUser) {
    host.innerHTML='<a class="primary" href="#login">Войти, чтобы присоединиться</a>';return;
  }
  try {
    if (owner) {
      const data=await clubRequest('/api/clubs/'+club.id+'/applications');
      if (!host.isConnected) return;
      host.innerHTML=`<h2>Заявки и участники клуба</h2>${['pending','approved','rejected'].map(status=>{
        const rows=data.applications.filter(item=>item.status===status);
        return `<details class="admin-event-module" ${status==='pending'?'open':''}><summary>${{pending:'Новые заявки',approved:'Участники',rejected:'Отклонённые'}[status]} (${rows.length})</summary>${rows.map(item=>`<article class="membership-row"><strong>${escapeHtml(item.username)}</strong><p>Контакт: ${membershipContactLink(item.contact)}</p>${item.comment?`<p>${escapeHtml(item.comment)}</p>`:''}${status==='pending'?`<div class="actions"><button class="primary" data-applicant="${item.user_id}" data-membership-status="approved">Одобрить</button><button class="secondary" data-applicant="${item.user_id}" data-membership-status="rejected">Отклонить</button></div>`:''}</article>`).join('')||'<p class="muted">Пока нет.</p>'}</details>`;
      }).join('')}<p class="error" role="alert" data-membership-error></p>`;
      host.onclick=async event=>{
        const button=event.target.closest('[data-applicant]');
        if (!button||button.disabled)return;
        const item=data.applications.find(item=>item.user_id===Number(button.dataset.applicant));
        const status=button.dataset.membershipStatus;
        const comment=status==='rejected'?prompt('Причина отклонения заявки:'):'';
        if(status==='rejected'&&!comment?.trim())return;
        button.disabled=true;
        try{await clubRequest('/api/clubs/'+club.id+'/applications/'+item.user_id,clubJSON('POST',{status,comment,version:item.version}));if(host.isConnected)await loadClubMembership(host,club);}
        catch(error){if(host.isConnected)host.querySelector('[data-membership-error]').textContent=error.message;}
        finally{button.disabled=false;}
      };
      return;
    }
    const {membership}=await clubRequest('/api/clubs/'+club.id+'/membership');
    if(!host.isConnected)return;
    host.innerHTML=`<h2>Присоединиться к клубу</h2>${accountModerationNotice()}${membership?`<p class="notice">${membershipLabels[membership.status]}${membership.comment?' · Комментарий: '+escapeHtml(membership.comment):''}</p>`:''}
      ${!membership||membership.status!=='approved'?`<form id="club-membership-form"><label class="field">Ваш Telegram или школьная почта<input name="contact" required maxlength="150" placeholder="@nickname или школьная почта" value="${escapeHtml(membership?.contact||'')}"></label><p class="small muted">Контакт увидит представитель клуба.</p><button class="primary" type="submit">${membership?'Обновить заявку':'Присоединиться'}</button></form>`:''}
      ${membership?`<button type="button" class="secondary" data-leave-club>${membership.status==='approved'?'Выйти из клуба':'Отозвать заявку'}</button>`:''}<p class="error" data-membership-error role="alert"></p>`;
    const form=host.querySelector('form');
    if(form)form.onsubmit=async event=>{
      event.preventDefault();
      const button=form.querySelector('button');button.disabled=true;
      try{await clubRequest('/api/clubs/'+club.id+'/membership',clubJSON('POST',{contact:form.elements.contact.value}));if(host.isConnected)await loadClubMembership(host,club);}
      catch(error){if(host.isConnected)host.querySelector('[data-membership-error]').textContent=error.message;}
      finally{button.disabled=false;}
    };
    const leave=host.querySelector('[data-leave-club]');
    if(leave)leave.onclick=async()=>{
      leave.disabled=true;
      try{await clubRequest('/api/clubs/'+club.id+'/membership',{method:'DELETE'});if(host.isConnected)await loadClubMembership(host,club);}
      catch(error){if(host.isConnected)host.querySelector('[data-membership-error]').textContent=error.message;}
      finally{leave.disabled=false;}
    };
  }catch(error){clubError(host,error);}
}

async function loadMembershipAccount(host) {
  if(!host)return;
  try {
    const data=await clubRequest('/api/me/club-memberships');
    if(!host.isConnected)return;
    host.innerHTML=data.memberships.map(item=>`<article class="membership-row"><strong>${item.club_visible?`<a href="#club/${item.club_id}">${escapeHtml(item.club_name)}</a>`:escapeHtml(item.club_name)}</strong><p>${membershipLabels[item.status]}</p>${item.comment?`<p>Комментарий: ${escapeHtml(item.comment)}</p>`:''}</article>`).join('')||'<p class="muted">Пока нет заявок в клубы.</p>';
  }catch(error){clubError(host,error);}
}
