// Run: node --test tests/device_frontend.test.cjs
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

const assets = path.join(__dirname, "../config/static/assets/js");
const bridgeSource = fs.readFileSync(path.join(assets, "device_bridge.js"), "utf8");
const signatureSource = fs.readFileSync(path.join(assets, "client_signature.js"), "utf8");

function bridgeContext() {
  const stored = new Map();
  const env = vm.createContext({
    AbortController, setTimeout, clearTimeout, TextEncoder,
    isSecureContext: true, PublicKeyCredential: function () {},
    navigator: { credentials: {} }, location: {protocol: "https:", hostname: "wallet.example.test"},
    crypto: {randomUUID: () => "00000000-0000-4000-8000-000000000000"},
    localStorage: {getItem: key => stored.get(key), setItem: (key, value) => stored.set(key, value)}
  });
  vm.runInContext(bridgeSource, env);
  return env;
}
function reply(data, ok = true) {
  return {ok, headers: {get: () => null}, text: async () => JSON.stringify(data)};
}
test("bridge discovery normalizes printer descriptors and keeps workstation ID", async () => {
  const env = bridgeContext();
  const api = env.EasyWalletDeviceBridge;
  const client = api.createClient({
    fetch: async url => {
      assert.match(url, /\/v1\/devices$/);
      return reply({api_version: "1.0", devices: [
        {id: "printer-1", name: "Test Epson", kind: "passbook_printer", transport: "usb", state: "ready"},
        {id: "key-2", name: "Security key", kind: "fido_authenticator", transport: "usb", state: "ready"},
        {name: "No ID"}
      ]});
    }
  });
  const result = await client.devices();
  assert.equal(result.state, "ready");
  assert.equal(result.devices.length, 2);
  assert.equal(result.devices[0].kind, "passbook_printer");
  assert.equal(result.devices[0].id, "printer-1");
  assert.equal(api.installationId(), api.installationId());
  assert.match(api.installationId(), /^[A-Za-z0-9_-]{16,64}$/);
});
test("bridge reports network/origin failures and never fabricates a completed job", async () => {
  const env = bridgeContext();
  const api = env.EasyWalletDeviceBridge;
  assert.equal(api.webauthnCapability().supported, true);
  env.location.protocol = "http:";
  env.location.hostname = "127.0.0.1";
  assert.equal(api.webauthnCapability().state, "insecure_origin");
  env.location.hostname = "localhost";
  assert.equal(api.webauthnCapability().supported, true);
  assert.throws(() => api.createClient({origin: "http://127.0.0.1:8766"}));
  const offline = api.createClient({fetch: async () => {throw new Error("offline");}});
  const result = await offline.jobStatus("job1", "pair");
  assert.equal(result.state, "offline");
  assert.equal(result.bridge_state, undefined);
  const unknown = api.createClient({fetch: async () => reply({api_version: "1.0", state: "unknown", bridge_job_id: "job1"})});
  assert.equal((await unknown.jobStatus("job1", "pair")).bridge_state, "unknown");
});
function signatureFixture() {
  const listeners = {};
  const hidden = {value: ""};
  const file = {value: "previous-file"};
  let captured = null, ink = false;
  const ctx = {
    getImageData: () => ({ink}), putImageData: data => {ink = data.ink;},
    beginPath() {}, moveTo() {}, lineTo() {}, stroke() {ink = true;},
    clearRect() {ink = false;}
  };
  const canvas = {
    width: 520, height: 180, style: {},
    getContext: () => ctx,
    getBoundingClientRect: () => ({left: 0, top: 0, width: 260, height: 90}),
    addEventListener: (type, fn) => {listeners[type] = fn;},
    setPointerCapture: id => {captured = id;},
    hasPointerCapture: id => captured === id,
    releasePointerCapture: () => {captured = null;},
    toDataURL: () => ink ? "data:image/png;base64,TEST_SIGNATURE" : "data:image/png;base64,BLANK"
  };
  let clear;
  const clearButton = {addEventListener: (type, fn) => {clear = fn;}};
  const form = {querySelector: query => query.includes("input[name=") ? file : null};
  const pad = {
    dataset: {}, closest: () => form, hasAttribute: () => false,
    querySelector: selector => selector === "canvas" ? canvas :
      selector.includes("signatory_signature_camera") ? hidden :
      selector.includes("data-signature-clear") ? clearButton : null
  };
  vm.runInNewContext(signatureSource, {document: {readyState: "complete", querySelectorAll: () => [pad]}});
  function event(type, x, y, id = 1) {
    listeners[type]({pointerId: id, clientX: x, clientY: y, isPrimary: true, pointerType: "pen", preventDefault() {}});
  }
  return {hidden, file, canvas, event, clear: () => clear(), captured: () => captured};
}
test("signature pen captures completed strokes, clears competing uploads, ignores cancelled strokes", () => {
  const f = signatureFixture();
  assert.equal(f.canvas.style.touchAction, "none");
  f.event("pointerdown", 10, 10);
  assert.equal(f.captured(), 1);
  f.event("pointermove", 20, 15);
  f.event("pointercancel", 20, 15);
  assert.equal(f.hidden.value, "");
  f.event("pointerdown", 10, 10);
  f.event("pointermove", 20, 15);
  f.event("pointerup", 30, 20);
  assert.equal(f.hidden.value, "data:image/png;base64,TEST_SIGNATURE");
  assert.equal(f.file.value, "");
  assert.equal(f.captured(), null);
  f.clear();
  assert.equal(f.hidden.value, "");
  f.event("pointerdown", 10, 10);
  f.event("pointerup", 10, 10);
  assert.equal(f.hidden.value, "");
});
