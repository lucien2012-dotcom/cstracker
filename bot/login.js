'use strict';
// Connexion unique du compte bot : demande mot de passe + code Steam Guard,
// puis ne garde que le jeton de connexion (data/bot_refresh_token).
const readline = require('readline');
const SteamUser = require('steam-user');
const { DATA_DIR, TOKEN_FILE, saveToken } = require('./common');

function ask(question, hidden = false) {
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout, terminal: true });
  return new Promise((resolve) => {
    rl.question(question, (answer) => {
      rl.close();
      if (hidden) process.stdout.write('\n');
      resolve(answer.trim());
    });
    if (hidden) rl._writeToOutput = () => {};
  });
}

(async () => {
  console.log('Connexion du compte Steam du BOT (un second compte, pas ton compte principal).');
  const accountName = await ask('Identifiant : ');
  const password = await ask('Mot de passe (invisible) : ', true);

  const client = new SteamUser({ dataDirectory: DATA_DIR });
  client.on('steamGuard', async (domain, callback) => {
    callback(await ask(domain ? `Code reçu par e-mail (${domain}) : ` : 'Code Steam Guard (application) : '));
  });
  client.on('refreshToken', (token) => {
    saveToken(token);
    console.log(`Jeton enregistré dans ${TOKEN_FILE}. Le mot de passe n'est pas conservé.`);
  });
  client.on('loggedOn', () => {
    // Ajoute CS2 (gratuit) à la bibliothèque du bot s'il ne l'a pas.
    client.requestFreeLicense([730], (err) => {
      if (err) console.log(`Ajout de CS2 au compte : ${err.message}`);
      setTimeout(() => { client.logOff(); process.exit(0); }, 2000);
    });
  });
  client.on('error', (err) => {
    console.error(`Échec de connexion : ${err.message}`);
    process.exit(1);
  });
  client.logOn({ accountName, password });
})();
