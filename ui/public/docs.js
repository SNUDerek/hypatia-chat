async function example(id, base, path) {
  const section = document.getElementById(id);
  section.querySelector('.endpoint code').textContent = base + path;
  const response = await fetch('/examples/' + id + '.py');
  if (!response.ok) throw Error('Could not load the Python examples.');
  const script = (await response.text()).replace(/^base = .*$/m, 'base = ' + JSON.stringify(base));
  const bar = document.createElement('div');
  bar.className = 'code-bar';
  const name = document.createElement('span');
  name.textContent = id + '.py';
  const download = document.createElement('a');
  download.textContent = 'Download';
  download.download = name.textContent;
  download.href = URL.createObjectURL(new Blob([script], {type: 'text/plain'}));
  const button = document.createElement('button');
  button.textContent = 'Copy';
  button.setAttribute('aria-live', 'polite');
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(script);
      button.textContent = 'Copied';
    } catch {
      button.textContent = 'Select text to copy';
    }
    setTimeout(() => { button.textContent = 'Copy'; }, 1800);
  };
  bar.append(name, download, button);
  const pre = document.createElement('pre');
  const code = document.createElement('code');
  code.textContent = script;
  pre.append(code);
  section.append(bar, pre);
}

async function showDocs() {
  const session = await fetch('/account/me', {headers: {'X-Chat-UI': '1'}});
  if (session.status === 401) {
    location.replace('/login.html');
    return;
  }
  if (!session.ok) throw Error('Could not check your session. Refresh to try again.');
  const local = ['localhost', '127.0.0.1'].includes(location.hostname);
  const domain = location.hostname.replace(/^(chat|ui)\./, '');
  const gateway = 'http://127.0.0.1:8091';
  await Promise.all([
    example('llm', (local ? gateway : 'https://llm.' + domain) + '/v1', '/chat/completions'),
    example('chat', local ? gateway : 'https://chat-api.' + domain, '/threads/{id}/runs/wait')
  ]);
  document.getElementById('loading').remove();
  document.querySelector('main').hidden = false;
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
}
showDocs().catch(e => { document.getElementById('loading').textContent = e.message; });
