import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import vm from "node:vm";

const source = await readFile(new URL("../../config/static/assets/js/device_bridge.js", import.meta.url), "utf8");

function loadBridge(navigatorValue = {}) {
  const events = [];
  const context = {
    console,
    AbortController,
    CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init?.detail; } },
    dispatchEvent: (event) => events.push(event),
    navigator: navigatorValue,
    TextEncoder,
    setTimeout,
    clearTimeout,
  };
  context.globalThis = context;
  vm.runInNewContext(source, context);
  return { api: context.EasyWalletDeviceBridge, events };
}

function response(data, ok = true, status = 200) {
  const body = JSON.stringify(data);
  return { ok, status, headers: { get: () => String(Buffer.byteLength(body)) }, text: async () => body };
}

test("normalizes browser capabilities", () => {
  const { api } = loadBridge({ credentials: {}, hid: {}, usb: {}, bluetooth: {} });
  const client = api.createClient({ fetch: async () => response({}) });
  assert.deepEqual({ ...client.capabilities() }, { webauthn: true, hid: true, usb: true, bluetooth: true });
});

test("rejects a bridge origin that is not HTTPS loopback", () => {
  const { api } = loadBridge();
  assert.throws(() => api.createClient({ origin: "http://example.com:8766" }), /HTTPS loopback/);
});

test("maps malformed and unsupported health responses safely", async () => {
  const { api } = loadBridge();
  const malformed = api.createClient({ fetch: async () => ({ ok: true, headers: { get: () => "8" }, text: async () => "not-json" }) });
  assert.equal((await malformed.health()).state, "error");
  const unsupported = api.createClient({ fetch: async () => response({ api_version: "2.0", ready: true }) });
  assert.equal((await unsupported.health()).error_code, "unsupported_version");
});

test("rejects malformed ready states and propagates terminal bridge states", async () => {
  const { api } = loadBridge();
  const fakeReady = api.createClient({ fetch: async () => response({ api_version: "1.0", state: "ready" }) });
  assert.equal((await fakeReady.health()).state, "error");
  const failed = api.createClient({ fetch: async () => response({ api_version: "1.0", state: "failed", error_code: "print_failed", bridge_job_id: "b-2" }) });
  const result = await failed.jobStatus("b-2", "session");
  assert.equal(result.bridge_state, "failed");
  assert.equal(result.error_code, "print_failed");
});

test("rejects oversized UTF-8 payloads by bytes", async () => {
  const { api } = loadBridge();
  let called = false;
  const client = api.createClient({ maxPayloadBytes: 80, fetch: async () => { called = true; return response({}); } });
  const result = await client.submitPassbook({ rows: [{ label: "é".repeat(100) }], idempotency_key: "utf8" }, "session");
  assert.equal(result.error_code, "invalid_payload");
  assert.equal(called, false);
});

test("maps aborts to offline", async () => {
  const { api } = loadBridge();
  const client = api.createClient({ fetch: async () => { const error = new Error("aborted"); error.name = "AbortError"; throw error; } });
  assert.equal((await client.health()).state, "offline");
});

test("submits bounded passbook payload without cookies and retries with same key", async () => {
  const { api } = loadBridge();
  const calls = [];
  const client = api.createClient({
    fetch: async (url, options) => {
      calls.push({ url, options });
      if (calls.length === 1) throw new TypeError("network");
      return response({ api_version: "1.0", state: "accepted", bridge_job_id: "b-1" });
    },
  });
  const result = await client.submitPassbook(
    { rows: [{ transaction_id: 1, entry_index: 0 }], django_job_id: "job-1", idempotency_key: "same-key" },
    "pair-session",
  );
  assert.equal(result.state, "ready");
  assert.equal(calls.length, 2);
  assert.equal(calls[0].options.headers["Idempotency-Key"], "same-key");
  assert.equal(calls[1].options.headers["Idempotency-Key"], "same-key");
  assert.equal(calls[0].options.credentials, "omit");
  assert.equal(calls[0].options.headers.Authorization, "Pairing pair-session");
});

test("rejects oversized row lists before fetch", async () => {
  const { api } = loadBridge();
  let called = false;
  const client = api.createClient({ fetch: async () => { called = true; return response({}); } });
  const result = await client.submitPassbook({ rows: Array.from({ length: 41 }, () => ({})), idempotency_key: "x" }, "session");
  assert.equal(result.error_code, "invalid_payload");
  assert.equal(called, false);
});

test("WebAuthn diagnostic reports capability without starting a ceremony", () => {
  let createCalls = 0;
  let getCalls = 0;
  const { api } = loadBridge({ credentials: { create() { createCalls++; }, get() { getCalls++; } } });
  assert.deepEqual({ ...api.webauthnCapability() }, { supported: true, state: "ready" });
  assert.equal(createCalls, 0);
  assert.equal(getCalls, 0);
});

test("keypad diagnostic listens only while focused and tears down", () => {
  const { api } = loadBridge();
  const listeners = {};
  const input = {
    value: "",
    addEventListener(name, callback) { listeners[name] = callback; },
    removeEventListener(name) { delete listeners[name]; },
  };
  const status = { textContent: "" };
  const teardown = api.attachKeypadDiagnostic(input, status);
  listeners.focus();
  listeners.keydown({ key: "7", preventDefault() {} });
  listeners.keydown({ key: "A", preventDefault() {} });
  assert.equal(input.value, "7");
  listeners.keydown({ key: "Enter", preventDefault() {} });
  assert.match(status.textContent, /detecte/i);
  listeners.blur();
  assert.equal(status.textContent.includes("inactif"), true);
  teardown();
  assert.deepEqual(Object.keys(listeners), []);
});
