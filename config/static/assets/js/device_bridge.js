(function (root) {
  "use strict";

  var DEFAULT_ORIGIN = "https://127.0.0.1:8766";
  var VALID_ERRORS = [
    "unauthorized", "unsupported_version", "invalid_payload", "device_unavailable",
    "device_busy", "permission_denied", "print_failed", "timeout"
  ];
  var VALID_JOB_STATES = ["accepted", "printing", "completed", "failed", "unknown"];

  function isHttpsLoopback(origin) {
    return /^https:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(origin || "");
  }

  function createClient(options) {
    options = options || {};
    var origin = options.origin || DEFAULT_ORIGIN;
    if (!isHttpsLoopback(origin)) throw new Error("Device Bridge requires an HTTPS loopback origin.");
    var fetcher = options.fetch || root.fetch;
    var maxRows = options.maxRows || 40;
    var maxBytes = options.maxPayloadBytes || 262144;

    function capabilities() {
      var nav = root.navigator || {};
      return {
        webauthn: !!nav.credentials,
        hid: !!nav.hid,
        usb: !!nav.usb,
        bluetooth: !!nav.bluetooth
      };
    }

    function emit(name, detail) {
      if (typeof root.dispatchEvent === "function" && typeof root.CustomEvent === "function") {
        root.dispatchEvent(new root.CustomEvent(name, { detail: detail }));
      }
    }

    function normalize(data, response) {
      if (!data || typeof data !== "object") return { state: "error", error_code: "invalid_payload" };
      if (!/^1\./.test(String(data.api_version || ""))) {
        return { state: "error", error_code: "unsupported_version" };
      }
      if (response && !response.ok) {
        var code = VALID_ERRORS.indexOf(data.error_code) >= 0 ? data.error_code : "device_unavailable";
        return { state: code === "device_busy" ? "busy" : "error", error_code: code };
      }
      if (data.ready === true && !data.state) {
        return {
          state: "ready", bridge_state: "ready", api_version: data.api_version,
          pairing_session: typeof data.pairing_session === "string" ? data.pairing_session.slice(0, 512) : ""
        };
      }
      if (VALID_JOB_STATES.indexOf(data.state) >= 0) {
        var safe = {
          api_version: data.api_version,
          bridge_state: data.state,
          state: ["accepted", "printing", "completed"].indexOf(data.state) >= 0 ? "ready" : "error",
          bridge_job_id: String(data.bridge_job_id || "").slice(0, 128),
          error_code: VALID_ERRORS.indexOf(data.error_code) >= 0 ? data.error_code : ""
        };
        if (safe.state === "error" && !safe.error_code) safe.error_code = "device_unavailable";
        return safe;
      }
      return {
        state: "error",
        error_code: VALID_ERRORS.indexOf(data.error_code) >= 0 ? data.error_code : "device_unavailable"
      };
    }

    async function request(path, requestOptions, timeoutMs, retry) {
      var controller = new AbortController();
      var timer = setTimeout(function () { controller.abort(); }, timeoutMs);
      var opts = Object.assign({ method: "GET", credentials: "omit" }, requestOptions || {}, { signal: controller.signal });
      try {
        var response = await fetcher(origin + path, opts);
        var declaredSize = Number(response.headers && response.headers.get("Content-Length"));
        if (declaredSize > maxBytes) return { state: "error", error_code: "invalid_payload" };
        var raw = await response.text();
        if (new TextEncoder().encode(raw).length > maxBytes) return { state: "error", error_code: "invalid_payload" };
        var data;
        try { data = JSON.parse(raw); } catch (_) { return { state: "error", error_code: "invalid_payload" }; }
        return normalize(data, response);
      } catch (error) {
        if (error && error.name === "AbortError") return { state: "offline", error_code: "timeout" };
        if (retry) return request(path, requestOptions, timeoutMs, false);
        return { state: "offline", error_code: "device_unavailable" };
      } finally {
        clearTimeout(timer);
      }
    }

    async function health() {
      var result = await request("/v1/health", null, options.healthTimeoutMs || 2000, false);
      emit("easywallet:bridge-status", result);
      return result;
    }

    function devices() {
      return request("/v1/devices", null, options.healthTimeoutMs || 2000, false);
    }

    function pair() {
      return request("/v1/pair", { method: "POST", credentials: "omit" }, options.submitTimeoutMs || 15000, false);
    }

    async function submitPassbook(job, pairingSession) {
      var rows = job && Array.isArray(job.rows) ? job.rows : [];
      var body = JSON.stringify(job || {});
      if (!pairingSession || rows.length < 1 || rows.length > maxRows || new TextEncoder().encode(body).length > maxBytes) {
        return { state: "error", error_code: "invalid_payload" };
      }
      var result = await request("/v1/print/passbook", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Pairing " + pairingSession,
          "Idempotency-Key": String(job.idempotency_key || "")
        },
        body: body,
        credentials: "omit"
      }, options.submitTimeoutMs || 15000, true);
      emit("easywallet:bridge-job", result);
      return result;
    }

    function jobStatus(id, pairingSession) {
      return request("/v1/jobs/" + encodeURIComponent(id), {
        headers: { "Authorization": "Pairing " + pairingSession },
        credentials: "omit"
      }, options.healthTimeoutMs || 2000, false);
    }

    return { capabilities: capabilities, health: health, devices: devices, pair: pair, submitPassbook: submitPassbook, jobStatus: jobStatus };
  }

  function webauthnCapability() {
    var supported = !!(root.navigator && root.navigator.credentials);
    return { supported: supported, state: supported ? "ready" : "unsupported" };
  }

  function attachKeypadDiagnostic(input, statusNode) {
    var active = false;
    function onFocus() { active = true; statusNode.textContent = "Test clavier actif"; }
    function onBlur() { active = false; statusNode.textContent = "Test clavier inactif"; }
    function onKeydown(event) {
      if (!active) return;
      if (/^[0-9]$/.test(event.key)) {
        event.preventDefault();
        input.value += event.key;
      } else if (event.key === "Enter") {
        event.preventDefault();
        statusNode.textContent = input.value ? "Clavier numerique detecte" : "Aucun chiffre detecte";
      }
    }
    input.addEventListener("focus", onFocus);
    input.addEventListener("blur", onBlur);
    input.addEventListener("keydown", onKeydown);
    return function () {
      input.removeEventListener("focus", onFocus);
      input.removeEventListener("blur", onBlur);
      input.removeEventListener("keydown", onKeydown);
    };
  }

  root.EasyWalletDeviceBridge = {
    createClient: createClient,
    isHttpsLoopback: isHttpsLoopback,
    webauthnCapability: webauthnCapability,
    attachKeypadDiagnostic: attachKeypadDiagnostic
  };
})(typeof globalThis !== "undefined" ? globalThis : window);
