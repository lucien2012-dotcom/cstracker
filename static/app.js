import { SIDES, STAT_GROUPS, RESULTS, mapName, formatDate } from './format.js';

const root = document.getElementById('app');
const nav = document.getElementById('nav');
let mapFilter = '';
let weaponSide = 'all';
let pollTimer;

// Tout le texte passe par des nœuds texte : rien n'est interprété comme du HTML.
function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { 'X-Requested-With': 'cstracker', ...(options.headers || {}) },
  });
  if (response.status === 401) {
    showLogin();
    throw new Error('Connexion requise.');
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Erreur ${response.status}`);
  return body;
}

function showLogin() {
  nav.hidden = true;
  root.replaceChildren(h('div', { className: 'card' },
    h('p', {}, 'Tracker privé : connecte-toi avec ton compte Steam.'),
    h('a', { className: 'button', href: 'auth/login' }, 'Se connecter avec Steam')));
}

function table(headers, rows) {
  return h('div', { className: 'scroll' }, h('table', {},
    h('thead', {}, h('tr', {}, headers.map((label) => {
      const side = label === 'CT' ? 'ct' : label === 'T' ? 't' : '';
      return h('th', { className: side }, label);
    }))),
    h('tbody', {}, rows)));
}

const row = (cells, props = {}) => h('tr', props, cells.map((c) => h('td', {}, c)));

function statsTable(sides) {
  const rows = STAT_GROUPS.flatMap(([group, stats]) => [
    h('tr', { className: 'group' }, h('td', { colSpan: 4 }, group)),
    ...stats.map(([label, value]) =>
      row([label, ...SIDES.map(([key]) => (sides[key].rounds ? String(value(sides[key])) : '–'))])),
  ]);
  return table(['Stat', ...SIDES.map(([, label]) => label)], rows);
}

function sideCards(sides) {
  return h('div', { className: 'cards' }, SIDES.map(([key, label]) => {
    const s = sides[key];
    return h('div', { className: `card side-${key.toLowerCase()}` },
      h('span', { className: 'muted' }, `Rating ${label}`),
      h('span', { className: 'big' }, s.rounds ? s.rating.toFixed(2) : '–'),
      h('span', { className: 'muted' }, `ADR ${s.adr} · K/D ${s.kd} · ${s.win_pct} % de manches`));
  }));
}

function weaponsTable(sides) {
  const holder = h('div');
  const draw = () => {
    const weapons = Object.entries(sides[weaponSide].weapons)
      .filter(([, w]) => w.kills || w.damage || w.shots)
      .sort((a, b) => b[1].kills - a[1].kills || b[1].damage - a[1].damage);
    holder.replaceChildren(
      h('div', { className: 'toolbar' }, SIDES.map(([key, label]) => h('button', {
        type: 'button',
        'aria-pressed': String(key === weaponSide),
        onclick: () => { weaponSide = key; draw(); },
      }, label))),
      h('p', {}),
      table(['Arme', 'Kills', 'Headshots', 'Dégâts', 'Précision'], weapons.map(([name, w]) => row([
        name, String(w.kills), String(w.headshots), String(w.damage),
        w.shots ? `${Math.round((100 * w.hits) / w.shots)} %` : '–',
      ]))));
  };
  draw();
  return holder;
}

function matchesTable(matches) {
  return table(['Date', 'Map', 'Score', 'K / M / A', 'ADR', 'Rating', 'CT', 'T'], matches.map((m) => {
    const open = () => { location.hash = `#/partie/${m.id}`; };
    return row([
      h('a', { href: `#/partie/${m.id}` }, formatDate(m.played_at)),
      mapName(m.map),
      h('span', { className: m.result }, `${m.rounds_won} – ${m.rounds_lost}`),
      `${m.kills} / ${m.deaths} / ${m.assists}`,
      String(m.adr), m.rating.toFixed(2),
      m.rating_ct?.toFixed(2) ?? '–', m.rating_t?.toFixed(2) ?? '–',
    ], { className: 'link', onclick: open });
  }));
}

async function showDashboard() {
  const data = await api(`api/stats${mapFilter ? `?map=${encodeURIComponent(mapFilter)}` : ''}`);
  if (!data.matches.length && !mapFilter) {
    root.replaceChildren(h('div', { className: 'card' },
      h('p', {}, "Aucune partie analysée pour l'instant."),
      h('a', { className: 'button', href: '#/reglages' }, 'Configurer la synchro ou envoyer une démo')));
    return;
  }
  const { total } = data;
  const select = h('select', {
    onchange: (event) => { mapFilter = event.target.value; render(); },
  }, h('option', { value: '' }, 'Toutes les maps'),
  data.maps.map((m) => h('option', { value: m.map, selected: m.map === mapFilter }, mapName(m.map))));

  root.replaceChildren(
    h('div', { className: 'toolbar' }, select,
      h('span', { className: 'muted' },
        `${total.matches} partie(s) : ${total.wins} V · ${total.losses} D · ${total.draws} N`)),
    sideCards(total.sides),
    h('h2', {}, 'Détail CT / T'),
    statsTable(total.sides),
    h('h2', {}, 'Par map'),
    table(['Map', 'Parties', 'V – D', 'Rating', 'CT', 'T', 'Manches CT', 'Manches T'], data.maps.map((m) => row([
      mapName(m.map), String(m.matches), `${m.wins} – ${m.losses}`,
      m.sides.all.rating.toFixed(2), m.sides.CT.rating.toFixed(2), m.sides.T.rating.toFixed(2),
      `${m.sides.CT.win_pct} %`, `${m.sides.T.win_pct} %`,
    ]))),
    h('h2', {}, 'Armes'),
    weaponsTable(total.sides),
    h('h2', {}, 'Parties'),
    matchesTable(data.matches));
}

async function showMatch(id) {
  const m = await api(`api/matches/${id}`);
  root.replaceChildren(
    h('a', { href: '#/' }, '← Retour'),
    h('h2', {}, `${mapName(m.map)} · ${RESULTS[m.result]} ${m.rounds_won} – ${m.rounds_lost}`),
    h('p', { className: 'muted' }, formatDate(m.played_at)),
    sideCards(m.sides),
    h('h2', {}, 'Manches (couleur : ton côté, pleine : gagnée)'),
    h('div', { className: 'rounds' }, m.rounds.map((r) => h('div', {
      className: `round ${r.side}${r.won ? ' won' : ''}`,
      title: `Manche ${r.number} (${r.side}) : ${r.kills ?? '–'} kill(s), ${r.damage ?? '–'} dégâts`,
    }, String(r.number)))),
    h('h2', {}, 'Tableau des scores'),
    table(['Joueur', 'Équipe', 'K', 'M', 'A', 'ADR', 'HS', 'Rating'], m.scoreboard.map((p) => row([
      p.name, p.team === 'us' ? 'Ton équipe' : 'Adversaires', String(p.kills), String(p.deaths),
      String(p.assists), String(p.adr), `${p.hs_pct} %`, p.rating.toFixed(2),
    ], { className: p.me ? 'me' : '' }))),
    h('h2', {}, 'Tes stats sur la partie'),
    statsTable(m.sides));
}

const STATUS_LABELS = { pending: 'en attente', done: 'analysées', error: 'en erreur', expired: 'expirées' };

async function showSettings() {
  const first = await api('api/status');
  const message = h('p', { className: 'error', role: 'alert' });
  const statusBox = h('div', { className: 'card' });
  const problemsBox = h('div');
  const authInput = h('input', { name: 'auth', autocomplete: 'off' });
  const codeInput = h('input', { name: 'code', autocomplete: 'off', value: first.share_code, placeholder: 'CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx' });
  const fileInput = h('input', { type: 'file', accept: '.dem,.bz2,.gz,.zst', required: true });

  const guard = (action) => async (event) => {
    event.preventDefault();
    message.textContent = '';
    try {
      await action();
      // La synchro démarre dans un autre processus : on la suit quelques secondes au moins.
      follow(Date.now() + 10000);
    } catch (error) {
      message.textContent = error.message;
    }
  };

  // Seuls l'état et les problèmes sont redessinés, pour ne pas effacer la saisie en cours.
  function draw(s) {
    const busy = s.running || s.queued_uploads > 0;
    const counts = Object.entries(s.counts).map(([k, v]) => `${v} ${STATUS_LABELS[k] || k}`).join(' · ');
    const check = (ok, label) => h('li', { className: ok ? 'win' : 'loss' }, `${ok ? '✓' : '✗'} ${label}`);
    authInput.placeholder = s.auth_code_set ? 'Déjà enregistré' : 'XXXX-XXXXX-XXXX';
    statusBox.replaceChildren(
      h('h2', {}, 'Bot de synchro'),
      h('ul', {},
        check(s.api_key_set, 'Clé API Steam (fichier .env)'),
        check(s.auth_code_set, "Code d'authentification"),
        check(Boolean(s.share_code), 'Code de partage de départ'),
        check(s.bot_logged_in, 'Compte Steam du bot connecté (npm run login)')),
      h('p', {}, busy ? 'Synchro en cours…' : s.last_sync_message || 'Jamais synchronisé.'),
      h('p', { className: 'muted' },
        `Dernière synchro : ${formatDate(s.last_sync_at) || 'aucune'} · toutes les ${s.interval} min${counts ? ` · ${counts}` : ''}`),
      h('button', {
        type: 'button', disabled: s.running,
        onclick: guard(() => api('api/sync', { method: 'POST' })),
      }, 'Synchroniser maintenant'));
    problemsBox.replaceChildren(...(s.problems.length ? [
      h('h2', {}, 'Derniers problèmes'),
      table(['Ajoutée le', 'Origine', 'Message'], s.problems.map((p) =>
        row([formatDate(p.added_at), p.source === 'steam' ? 'Steam' : 'Envoi', p.error || '']))),
    ] : []));
    return busy;
  }

  function follow(until) {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(async () => {
      if (!statusBox.isConnected) return; // on a changé de page
      try {
        if (draw(await api('api/status')) || Date.now() < until) follow(until);
      } catch (error) {
        message.textContent = error.message;
      }
    }, 2000);
  }

  root.replaceChildren(
    message,
    statusBox,
    h('form', {
      className: 'card',
      onsubmit: guard(() => api('api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ auth_code: authInput.value, share_code: codeInput.value }),
      })),
    },
    h('h2', {}, 'Accès à ton historique'),
    h('p', {}, h('a', {
      href: 'https://help.steampowered.com/fr/wizard/HelpWithGameIssue/?appid=730&issueid=128',
      target: '_blank', rel: 'noreferrer',
    }, "Page Steam où trouver le code d'authentification et ton dernier code de partage")),
    h('label', {}, "Code d'authentification", authInput),
    h('label', {}, 'Code de partage de départ', codeInput),
    h('button', {}, 'Enregistrer')),
    h('form', {
      className: 'card',
      onsubmit: guard(async () => {
        const file = fileInput.files[0];
        const form = new FormData();
        form.append('demo', file);
        form.append('modified', String(file.lastModified));
        message.textContent = 'Envoi en cours…';
        await api('api/upload', { method: 'POST', body: form });
        message.textContent = '';
        fileInput.value = '';
      }),
    },
    h('h2', {}, 'Envoyer une démo à la main'),
    h('p', { className: 'muted' }, 'Fichiers .dem, .dem.bz2, .dem.gz ou .dem.zst (FACEIT compris).'),
    fileInput, h('p', {}), h('button', {}, 'Envoyer et analyser')),
    problemsBox);
  if (draw(first)) follow(0);
}

async function render() {
  const match = location.hash.match(/^#\/partie\/(\d+)$/);
  try {
    if (match) await showMatch(match[1]);
    else if (location.hash === '#/reglages') await showSettings();
    else await showDashboard();
  } catch (error) {
    if (!nav.hidden) root.replaceChildren(h('p', { className: 'error' }, error.message));
  }
}

document.getElementById('logout').addEventListener('click', async () => {
  await api('auth/logout', { method: 'POST' });
  showLogin();
});

const me = await fetch('api/me').then((r) => r.json()).catch(() => null);
if (!me) {
  root.textContent = 'Serveur injoignable.';
} else if (!me.logged_in) {
  showLogin();
} else {
  nav.hidden = false;
  window.addEventListener('hashchange', render);
  render();
}
