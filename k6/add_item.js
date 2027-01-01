// Load test for POST /orders/order/add_item/{order_id}.
// Each VU owns one order and adds one item per iteration with a unique
// Idempotency-Key, measuring the throughput of the atomic stock reservation.
//
// Run with: k6 run k6/add_item.js  (see "Teste de carga" in README.md)
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const VUS = Number(__ENV.VUS || 10);
const RAMP_UP = __ENV.RAMP_UP || '5s';
const HOLD = __ENV.HOLD || '30s';
const SLEEP = Number(__ENV.SLEEP || 0);
const STOCK = Number(__ENV.STOCK || 1000000);
const ADMIN_EMAIL = __ENV.ADMIN_EMAIL || 'admin@example.com';
const ADMIN_PASSWORD = __ENV.ADMIN_PASSWORD || 'admin-password';
const LOAD_USER_PASSWORD = 'loadtest12345';

const addItemDuration = new Trend('add_item_duration', true);
const addItemSuccess = new Rate('add_item_success');

export const options = {
  scenarios: {
    add_item: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: RAMP_UP, target: VUS },
        { duration: HOLD, target: VUS },
        { duration: '5s', target: 0 },
      ],
      gracefulRampDown: '5s',
    },
  },
  thresholds: {
    add_item_success: ['rate>0.99'],
    add_item_duration: ['p(95)<750'],
  },
};

function jsonHeaders(token) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

function waitForApi() {
  for (let attempt = 0; attempt < 30; attempt++) {
    const res = http.get(`${BASE_URL}/health`);
    if (res.status === 200) {
      return;
    }
    sleep(1);
  }
  throw new Error(`API not ready at ${BASE_URL} (check that the server is running)`);
}

function login(email, password) {
  const res = http.post(
    `${BASE_URL}/auth/login`,
    JSON.stringify({ email, password }),
    { headers: jsonHeaders() },
  );
  return res.status === 200 ? res.json('token') : null;
}

// Returns a token for the user, registering it first when needed.
function ensureUser(name, email, password) {
  const existingToken = login(email, password);
  if (existingToken) {
    return existingToken;
  }

  const register = http.post(
    `${BASE_URL}/auth/register`,
    JSON.stringify({ name, email, password }),
    { headers: jsonHeaders() },
  );
  if (register.status !== 200) {
    throw new Error(`Register failed for ${email}: ${register.status} ${register.body}`);
  }

  const token = login(email, password);
  if (!token) {
    throw new Error(`Login failed for ${email} after register`);
  }
  return token;
}

export function setup() {
  waitForApi();

  // User names are unique in the database, so every run gets its own suffix.
  const runId = Date.now();

  const adminToken = ensureUser(`Admin Load ${runId}`, ADMIN_EMAIL, ADMIN_PASSWORD);
  const productRes = http.post(
    `${BASE_URL}/products/`,
    JSON.stringify({
      name: `k6-product-${runId}`,
      price: 10,
      stock: STOCK,
    }),
    { headers: jsonHeaders(adminToken) },
  );

  if (productRes.status === 403) {
    throw new Error(
      'Admin user cannot create products: ADMIN_EMAIL/ADMIN_PASSWORD must match the values configured in the API environment',
    );
  }
  if (productRes.status !== 200) {
    throw new Error(`Create product failed: ${productRes.status} ${productRes.body}`);
  }

  const userEmail = `k6-user-${runId}@example.com`;
  const userToken = ensureUser(`k6-load-${runId}`, userEmail, LOAD_USER_PASSWORD);

  return {
    productId: productRes.json('product.id'),
    userToken,
  };
}

let orderId = null;

export default function (data) {
  const headers = {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${data.userToken}`,
  };

  // One pending order per VU, created on the VU's first iteration.
  if (orderId === null) {
    const orderRes = http.post(`${BASE_URL}/orders/order`, null, {
      headers: { ...headers, 'Idempotency-Key': `k6-order-${__VU}-${Date.now()}` },
    });
    if (orderRes.status !== 200) {
      throw new Error(`Create order failed: ${orderRes.status} ${orderRes.body}`);
    }
    orderId = orderRes.json('order.id');
  }

  const res = http.post(
    `${BASE_URL}/orders/order/add_item/${orderId}`,
    JSON.stringify({ product_id: data.productId, quantity: 1 }),
    {
      headers: { ...headers, 'Idempotency-Key': `k6-add-${__VU}-${__ITER}` },
      tags: { name: 'add_item' },
    },
  );

  addItemDuration.add(res.timings.duration);

  const ok = check(res, {
    'add_item status is 200': (r) => r.status === 200,
    'add_item returns an order_item': (r) => r.status === 200 && r.json('order_item.id') !== undefined,
  });
  addItemSuccess.add(ok);

  if (SLEEP > 0) {
    sleep(SLEEP);
  }
}
