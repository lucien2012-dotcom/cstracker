'use strict';
// Usage : node resolve.js CSGO-xxxxx-... [CSGO-...]
// Écrit une ligne JSON par code sur stdout : {code, url, matchtime} ou {code, error}.
const SteamUser = require('steam-user');
const GlobalOffensive = require('globaloffensive');
const { ShareCode } = require('globaloffensive-sharecode');
const { DATA_DIR, readToken, saveToken } = require('./common');

const REQUEST_TIMEOUT_MS = 20000;
const PAUSE_MS = 2000;
const CONNECT_TIMEOUT_MS = 60000;

const codes = process.argv.slice(2);
const emit = (obj) => process.stdout.write(`${JSON.stringify(obj)}\n`);
const fail = (message, status) => {
  process.stderr.write(`${message}\n`);
  process.exit(status);
};

const refreshToken = readToken();
if (!refreshToken) fail('Bot non connecté : lance "npm run login" dans le dossier bot/.', 3);
if (codes.length === 0) process.exit(0);

const client = new SteamUser({ dataDirectory: DATA_DIR, renewRefreshTokens: true });
const csgo = new GlobalOffensive(client);

const connectTimer = setTimeout(() => fail('Pas de réponse du coordinateur de jeu CS2.', 4), CONNECT_TIMEOUT_MS);

client.on('refreshToken', saveToken);
client.on('loggedOn', () => client.gamesPlayed([730]));
client.on('error', (err) => fail(`Connexion Steam refusée : ${err.message}`, 5));

function requestOne(code) {
  return new Promise((resolve) => {
    const decoded = new ShareCode(code).decode();
    if (!decoded) {
      resolve({ code, error: 'invalid' });
      return;
    }
    const wanted = decoded.matchId;
    const onList = (matches) => {
      const match = (matches || []).find((m) => String(m.matchid) === wanted);
      if (!match) return;
      cleanup();
      const rounds = match.roundstatsall || [];
      const last = rounds.length ? rounds[rounds.length - 1] : match.roundstats_legacy;
      const url = last && last.map;
      resolve(url ? { code, url, matchtime: match.matchtime || null } : { code, error: 'no_demo' });
    };
    const timer = setTimeout(() => {
      cleanup();
      resolve({ code, error: 'timeout' });
    }, REQUEST_TIMEOUT_MS);
    function cleanup() {
      clearTimeout(timer);
      csgo.removeListener('matchList', onList);
    }
    csgo.on('matchList', onList);
    csgo.requestGame(code);
  });
}

csgo.once('connectedToGC', async () => {
  clearTimeout(connectTimer);
  for (const code of codes) {
    emit(await requestOne(code));
    await new Promise((r) => setTimeout(r, PAUSE_MS));
  }
  client.logOff();
  setTimeout(() => process.exit(0), 500);
});

client.logOn({ refreshToken });
