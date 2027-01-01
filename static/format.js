// Mise en forme et liste des stats affichées (sans DOM, testable avec node).
export const SIDES = [['all', 'Total'], ['CT', 'CT'], ['T', 'T']];

const plain = (key) => (s) => s[key] ?? 0;
const pct = (key) => (s) => `${s[key] ?? 0} %`;
const clutch = (n) => (s) => `${s[`clutch${n}_won`]} / ${s[`clutch${n}_try`]}`;
const perRound = (key, digits = 2) => (s) => (s.rounds ? (s[key] / s.rounds).toFixed(digits) : '0');

export const STAT_GROUPS = [
  ['Général', [
    ['Rating (HLTV 1.0)', plain('rating')], ['Manches jouées', plain('rounds')],
    ['Manches gagnées', pct('win_pct')], ['Kills', plain('kills')], ['Morts', plain('deaths')],
    ['Assists', plain('assists')], ['K/D', plain('kd')], ['Kills par manche', plain('kpr')],
    ['Dégâts par manche (ADR)', plain('adr')], ['KAST', pct('kast_pct')],
    ['Survie', pct('survival_pct')], ['MVP', plain('mvps')],
    ['Pistols gagnés', (s) => `${s.pistol_rounds_won} / ${s.pistol_rounds}`],
  ]],
  ['Duels', [
    ["Premiers kills (d'ouverture)", plain('opening_kills')],
    ['Premières morts', plain('opening_deaths')],
    ["Duels d'ouverture gagnés", pct('opening_pct')],
    ['Manches gagnées après ton premier kill', plain('opening_kills_won')],
    ["Kills d'échange", plain('trade_kills')], ['Morts échangées', plain('traded_deaths')],
  ]],
  ['Tir', [
    ['Headshots (part des kills)', pct('hs_pct')], ['Précision', pct('accuracy_pct')],
    ['Balles touchées à la tête', pct('head_hit_pct')], ['Kills à travers un mur', plain('wallbang_kills')],
    ['Kills à travers un fumigène', plain('smoke_kills')], ['Kills sans lunette', plain('noscope_kills')],
    ['Kills en étant aveuglé', plain('blind_kills')],
  ]],
  ['Utilitaire', [
    ['Dégâts utilitaires par manche', perRound('util_damage', 1)],
    ['Ennemis aveuglés', plain('enemies_flashed')], ['Assists par flash', plain('flash_assists')],
    ["Secondes d'aveuglement infligées", (s) => Math.round(s.flash_seconds)],
    ['Flashs lancées', plain('flash_thrown')], ['Grenades HE lancées', plain('he_thrown')],
    ['Fumigènes lancés', plain('smoke_thrown')], ['Molotovs lancés', plain('molotov_thrown')],
  ]],
  ['Objectifs et moments forts', [
    ['Bombes posées', plain('plants')], ['Bombes désamorcées', plain('defuses')],
    ['Doublés (2K)', plain('mk2')], ['Triplés (3K)', plain('mk3')], ['Quadruplés (4K)', plain('mk4')],
    ['Aces (5K)', plain('mk5')], ['Clutchs 1v1', clutch(1)], ['Clutchs 1v2', clutch(2)],
    ['Clutchs 1v3', clutch(3)], ['Clutchs 1v4', clutch(4)], ['Clutchs 1v5', clutch(5)],
    ['Kills sur un coéquipier', plain('team_kills')],
  ]],
];

export const mapName = (map) => (map || '?').replace(/^(de|cs|ar)_/, '').replace(/^./, (c) => c.toUpperCase());

export function formatDate(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleDateString('fr-FR', {
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  });
}

export const RESULTS = { win: 'Victoire', loss: 'Défaite', draw: 'Égalité' };
