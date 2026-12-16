const accountApi = async (path, method = 'GET', data) => {
  const response = await fetch('/account/' + path, {
    method, cache: 'no-store',
    headers: {'Content-Type': 'application/json', 'X-Chat-UI': '1'},
    body: data === undefined ? undefined : JSON.stringify(data)
  });
  if (response.status === 401 && location.pathname !== '/login.html') {
    location.replace('/login.html');
    throw Error('Please sign in.');
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw Error(body.detail || 'Service unavailable. Please retry.');
  return body;
};

const byId = id => document.getElementById(id);
const fields = form => Object.fromEntries(new FormData(form));
function action(button, fn, error) {
  button.onclick = async () => {
    button.disabled = true;
    error.textContent = '';
    try { await fn(); }
    catch (e) { error.textContent = e.message; }
    finally { button.disabled = false; }
  };
}

if (byId('sign-in')) {
  const form = byId('sign-in');
  let signup = false;
  const toggle = byId('switch-login');
  toggle.disabled = byId("login-submit").disabled = false;
  toggle.onclick = () => {
    signup = !signup;
    byId('registration').disabled = byId('registration').hidden = !signup;
    byId('login-title').textContent = signup ? 'Create account' : 'Sign in';
    byId('login-submit').textContent = signup ? 'Create account' : 'Sign in';
    toggle.textContent = signup ? 'Already registered? Sign in' : 'Have an invite? Create account';
    form.elements.password.autocomplete = signup ? 'new-password' : 'current-password';
    form.elements.password.value = '';
    byId('login-error').textContent = '';
  };
  form.onsubmit = async e => {
    e.preventDefault();
    const error = byId('login-error');
    const data = fields(form);
    error.textContent = '';
    if (signup && data.password !== data.confirm) {
      error.textContent = 'Passwords do not match.';
      return;
    }
    byId('login-submit').disabled = toggle.disabled = true;
    try {
      await accountApi(signup ? 'register' : 'login', 'POST', data);
      try { localStorage.setItem('hypatia-account-change', Date.now()); } catch { /* storage disabled */ }
      location.replace('/');
    } catch (e) { error.textContent = e.message; }
    finally { byId('login-submit').disabled = toggle.disabled = false; }
  };
} else {
  window.addEventListener('storage', e => {
    if (e.key === 'hypatia-account-change') location.reload();
  });
  window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
  startAccount().catch(e => {
    byId('checking').textContent = e.message;
  });
}

async function startAccount() {
  let user = await accountApi('me');
  const panel = byId('account');
  const profile = byId('profile');
  const password = byId('password-form');
  for (const form of [profile, password]) {
    form.parentElement.ontoggle = () => {
      if (!form.parentElement.open) form.reset();
    };
  }
  const error = byId('account-error');
  const notice = byId('account-notice');
  const adminTab = byId('admin-tab');
  const preview = byId('preview');
  let draft;
  function clear() {
    error.textContent = notice.textContent = '';
    byId('issued').hidden = true;
    byId('issued-key').value = '';
    for (const form of [profile, password]) {
      form.parentElement.open = false;
      form.reset();
    }
  }
  function showUser() {
    byId('account-label').textContent = user.name || user.username;
    byId('avatar').textContent = (user.name || user.username)[0].toUpperCase();
    adminTab.hidden = !user.admin;
    byId('profile-summary').textContent = user.name ? user.name + ' · @' + user.username : '@' + user.username;
    profile.elements.username.defaultValue = password.elements.username.defaultValue = user.username;
    profile.elements.name.defaultValue = user.name;
    byId('token-state').textContent = user.token_hint ?
      'hyp_••••' + user.token_hint + ' · ' + (user.token_used ? 'Last used ' + new Date(user.token_used).toLocaleDateString() : 'Unused') :
      'No active token';
    byId('generate-token').textContent = user.token_hint ? 'Rotate token' : 'Generate token';
    byId('revoke').hidden = !user.token_hint;
  }
  function tab(admin) {
    clear();
    showUser();
    byId('personal').hidden = admin;
    byId('administration').hidden = !admin;
    byId('profile-tab').classList.toggle('chosen', !admin);
    adminTab.classList.toggle('chosen', admin);
  }
  byId('checking').hidden = true;
  document.body.classList.remove('checking');
  showUser();
  const script = document.createElement('script');
  script.src = '/chat.js';
  document.head.append(script);
  byId('open-account').onclick = () => {
    document.body.classList.remove('open');
    tab(false);
    panel.showModal();
  };
  byId('account-close').onclick = () => panel.close();
  panel.onclose = clear;
  byId('profile-tab').onclick = () => tab(false);
  action(byId('logout'), async () => {
    await accountApi('logout', 'POST');
    try { localStorage.setItem('hypatia-account-change', Date.now()); } catch { /* storage disabled */ }
    location.replace('/login.html');
  }, error);
  profile.onsubmit = password.onsubmit = async e => {
    e.preventDefault();
    const changingPassword = e.currentTarget === password;
    const data = fields(e.currentTarget);
    if (changingPassword) {
      data.username = user.username;
      data.name = user.name;
    }
    notice.textContent = error.textContent = '';
    try {
      user = await accountApi('me', 'PATCH', data);
      clear();
      showUser();
      notice.textContent = changingPassword ? 'Password changed.' : 'Profile saved.';
    } catch (e) { error.textContent = e.message; }
  };
  action(byId('generate-token'), async () => {
    if (user.token_hint && !confirm('Replace your token? The old token will stop working immediately.')) return;
    const result = await accountApi('token', 'POST');
    byId('issued-key').value = result.token;
    byId('issued').hidden = false;
    user = await accountApi('me');
    showUser();
  }, error);
  action(byId('revoke'), async () => {
    if (!confirm('Revoke access for this API token?')) return;
    await accountApi('token', 'DELETE');
    user = await accountApi('me');
    clear();
    showUser();
  }, error);
  async function copy(value) {
    await navigator.clipboard.writeText(value);
    notice.textContent = 'Copied.';
  }
  action(byId('copy-key'), () => copy(byId('issued-key').value), error);

  function line(parent, title, description) {
    const row = document.createElement('div');
    row.className = 'account-row';
    const label = document.createElement('div');
    label.textContent = title;
    const sub = document.createElement('small');
    sub.textContent = description;
    label.append(sub);
    row.append(label);
    parent.append(row);
    return row;
  }
  function addButton(row, text, fn) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = text;
    if (text === 'Delete') button.className = 'danger';
    row.append(button);
    action(button, fn, error);
  }
  async function loadAdmin() {
    const data = await accountApi('admin');
    const invites = byId('invite-list'), users = byId('user-list');
    invites.replaceChildren();
    users.replaceChildren();
    if (!data.invites.length) invites.textContent = 'No active invitations.';
    for (const invite of data.invites) {
      const row = line(invites, invite.code, new Date(invite.created).toLocaleDateString());
      addButton(row, 'Copy', () => copy(invite.code));
      addButton(row, 'Delete', async () => {
        if (!confirm('Revoke ' + invite.code + '?')) return;
        await accountApi('admin/invites/' + invite.code, 'DELETE');
        await loadAdmin();
      });
    }
    for (const member of data.users) {
      const row = line(users, member.username, member.id === 'owner' ? 'Administrator' : member.name);
      if (member.id !== 'owner') addButton(row, 'Delete', async () => {
        if (!confirm('Permanently delete ' + member.username + ', their API token and all of their conversations? This cannot be undone.')) return;
        await accountApi('admin/users/' + member.id, 'DELETE');
        await loadAdmin();
      });
    }
  }
  async function suggest() {
    draft = await accountApi('admin/preview', 'POST');
    preview.textContent = draft.code;
  }
  action(adminTab, async () => {
    tab(true);
    await Promise.all([loadAdmin(), suggest()]);
  }, error);
  action(byId('randomize'), suggest, error);
  action(byId('save-invite'), async () => {
    if (!draft) return;
    await accountApi('admin/invites', 'POST', draft);
    notice.textContent = 'Invite saved. Copy it from Active invites.';
    await Promise.all([loadAdmin(), suggest()]);
  }, error);
}
