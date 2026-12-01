// Simulador de carga do backend pgbench.
//
// Modelo de carga ABERTO (taxa de chegada constante): ambos os bancos recebem
// exatamente a mesma quantidade de requisições por segundo, independentemente
// de quão rápido respondem. Isso torna os histogramas de latência e o consumo
// de recursos diretamente comparáveis entre pgrust e postgres.
//
// Perfil (TOTAL_MINUTES, padrão 120 min):
//   aquecimento -> carga base -> pico -> base -> pico -> base -> desaceleração
import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://backend:8080';
const TOTAL_MINUTES = parseFloat(__ENV.TOTAL_MINUTES || '120');
const BASE_RPS = parseInt(__ENV.BASE_RPS || '200', 10);
const PEAK_RPS = parseInt(__ENV.PEAK_RPS || '400', 10);
const SCALE = parseInt(__ENV.PGBENCH_SCALE || '10', 10);

const ACCOUNTS = SCALE * 100000;
const TELLERS = SCALE * 10;
const BRANCHES = SCALE;

// Frações do tempo total para cada estágio (somam 1.0)
const PLAN = [
  [0.05, BASE_RPS], // aquecimento
  [0.20, BASE_RPS],
  [0.025, PEAK_RPS], // pico 1
  [0.05, PEAK_RPS],
  [0.025, BASE_RPS],
  [0.25, BASE_RPS],
  [0.025, PEAK_RPS], // pico 2
  [0.05, PEAK_RPS],
  [0.025, BASE_RPS],
  [0.25, BASE_RPS],
  [0.05, 0], // desaceleração
];

function seconds(fraction) {
  return `${Math.max(1, Math.round(fraction * TOTAL_MINUTES * 60))}s`;
}

export const options = {
  scenarios: {
    bank: {
      executor: 'ramping-arrival-rate',
      startRate: 0,
      timeUnit: '1s',
      preAllocatedVUs: 100,
      maxVUs: 1000,
      stages: PLAN.map(([f, target]) => ({ duration: seconds(f), target })),
      gracefulStop: '30s',
    },
  },
  discardResponseBodies: true,
  thresholds: {
    http_req_failed: ['rate<0.05'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

// Mix de operações (soma 100)
const MIX = [
  [45, getAccount],
  [30, tpcbTransaction],
  [8, transfer],
  [8, branchSummary],
  [5, accountHistory],
  [2, topAccounts],
  [2, branchStats],
];
const TOTAL_WEIGHT = MIX.reduce((s, [w]) => s + w, 0);

const rnd = (n) => 1 + Math.floor(Math.random() * n);
const JSON_HEADERS = { 'Content-Type': 'application/json' };

export function setup() {
  const res = http.get(`${BASE_URL}/api/info`, { responseType: 'text' });
  if (res.status !== 200) {
    throw new Error(`backend indisponível: ${res.status} ${res.body}`);
  }
  const info = res.json();
  console.log(`alvo=${info.dbTarget} versão="${info.version}" scale=${info.scale}`);
  console.log(`perfil: ${TOTAL_MINUTES} min, base=${BASE_RPS} rps, pico=${PEAK_RPS} rps`);
  return { dbTarget: info.dbTarget };
}

function params(data, name, extra = {}) {
  return { ...extra, tags: { name, db_target: data.dbTarget } };
}

function getAccount(data) {
  const res = http.get(`${BASE_URL}/api/accounts/${rnd(ACCOUNTS)}`, params(data, 'GET /accounts/{aid}'));
  check(res, { 'account 200': (r) => r.status === 200 });
}

function tpcbTransaction(data) {
  const tid = rnd(TELLERS);
  const body = JSON.stringify({
    aid: rnd(ACCOUNTS),
    tid,
    bid: rnd(BRANCHES),
    delta: Math.floor(Math.random() * 10001) - 5000,
  });
  const res = http.post(`${BASE_URL}/api/transactions`, body,
    params(data, 'POST /transactions', { headers: JSON_HEADERS }));
  check(res, { 'tpcb 200': (r) => r.status === 200 });
}

function transfer(data) {
  const fromAid = rnd(ACCOUNTS);
  let toAid = rnd(ACCOUNTS);
  if (toAid === fromAid) toAid = (fromAid % ACCOUNTS) + 1;
  const body = JSON.stringify({ fromAid, toAid, amount: rnd(1000) });
  const res = http.post(`${BASE_URL}/api/transfers`, body,
    params(data, 'POST /transfers', { headers: JSON_HEADERS }));
  check(res, { 'transfer 200': (r) => r.status === 200 });
}

function branchSummary(data) {
  const res = http.get(`${BASE_URL}/api/branches/${rnd(BRANCHES)}`, params(data, 'GET /branches/{bid}'));
  check(res, { 'branch 200': (r) => r.status === 200 });
}

function accountHistory(data) {
  const res = http.get(`${BASE_URL}/api/accounts/${rnd(ACCOUNTS)}/history?limit=20`,
    params(data, 'GET /accounts/{aid}/history'));
  check(res, { 'history 200': (r) => r.status === 200 });
}

function topAccounts(data) {
  const res = http.get(`${BASE_URL}/api/branches/${rnd(BRANCHES)}/top-accounts?limit=10`,
    params(data, 'GET /branches/{bid}/top-accounts'));
  check(res, { 'top 200': (r) => r.status === 200 });
}

function branchStats(data) {
  const res = http.get(`${BASE_URL}/api/branches/${rnd(BRANCHES)}/stats`,
    params(data, 'GET /branches/{bid}/stats'));
  check(res, { 'stats 200': (r) => r.status === 200 });
}

export default function (data) {
  let r = Math.random() * TOTAL_WEIGHT;
  for (const [w, fn] of MIX) {
    if ((r -= w) < 0) return fn(data);
  }
  return MIX[0][1](data);
}
