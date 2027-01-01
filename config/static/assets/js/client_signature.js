(function (root) {
  "use strict";
  function attachSignature(pad) {
    if (pad.dataset.signatureReady) return;
    var canvas = pad.querySelector("canvas");
    var form = pad.closest("form");
    var holder = pad.hasAttribute("data-account-signature-pad");
    var input = holder ? pad.querySelector("[data-account-signature-input]") :
      (pad.querySelector('input[name="signatory_signature_camera"]') ||
        (form && form.querySelector('input[name="signature_specimen_camera"]')));
    var clear = pad.querySelector("[data-signature-clear], [data-signature-pad-clear], [data-account-signature-clear]");
    var open = form && form.querySelector("[data-signature-pad-open]");
    if (!canvas || !input || !canvas.getContext) return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    pad.dataset.signatureReady = "1";
    canvas.style.touchAction = "none";
    ctx.lineWidth = 2.5;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#102a43";
    var active = null, previous = null, last = null, moved = false;

    function point(event) {
      var rect = canvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return null;
      return {
        x: Math.max(0, Math.min(canvas.width, (event.clientX - rect.left) * canvas.width / rect.width)),
        y: Math.max(0, Math.min(canvas.height, (event.clientY - rect.top) * canvas.height / rect.height))
      };
    }
    function release(id) {
      if (canvas.hasPointerCapture && canvas.hasPointerCapture(id)) {
        try { canvas.releasePointerCapture(id); } catch (_) {}
      }
    }
    function cancel(event) {
      if (active === null || (event && event.pointerId !== active)) return;
      var id = active;
      active = null;
      if (previous) ctx.putImageData(previous, 0, 0);
      previous = null;
      last = null;
      moved = false;
      release(id);
    }
    function start(event) {
      if (active !== null || event.isPrimary === false || (event.pointerType === "mouse" && event.button !== 0)) return;
      last = point(event);
      if (!last) return;
      previous = ctx.getImageData(0, 0, canvas.width, canvas.height);
      active = event.pointerId;
      moved = false;
      if (canvas.setPointerCapture) {
        try { canvas.setPointerCapture(active); } catch (_) {}
      }
      event.preventDefault();
    }
    function move(event) {
      if (active !== event.pointerId) return;
      var current = point(event);
      if (!current || !last) return;
      if (Math.hypot(current.x - last.x, current.y - last.y) > 0.5) {
        ctx.beginPath();
        ctx.moveTo(last.x, last.y);
        ctx.lineTo(current.x, current.y);
        ctx.stroke();
        last = current;
        moved = true;
      }
      event.preventDefault();
    }
    function finish(event) {
      if (active !== event.pointerId) return;
      move(event);
      if (!moved) { cancel(event); return; }
      var id = active;
      active = null;
      previous = null;
      last = null;
      moved = false;
      release(id);
      // Only completed strokes are written. Never save a blank/cancelled canvas.
      input.value = canvas.toDataURL("image/png");
      if (form) {
        var file = form.querySelector(holder ? 'input[name="account_signature"]' :
          'input[name="signature_specimen"], input[name="signatory_signature"]');
        if (file) file.value = "";
      }
    }
    if (open) open.addEventListener("click", function () { pad.hidden = false; });
    if (clear) clear.addEventListener("click", function () {
      cancel();
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      input.value = "";
    });
    canvas.addEventListener("pointerdown", start);
    canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", finish);
    canvas.addEventListener("pointercancel", cancel);
    canvas.addEventListener("lostpointercapture", cancel);
    canvas.addEventListener("pointerleave", function (event) {
      if (!canvas.hasPointerCapture || !canvas.hasPointerCapture(event.pointerId)) cancel(event);
    });
  }
  function initialize() {
    root.document.querySelectorAll("[data-client-signature], [data-signature-pad], [data-account-signature-pad]").forEach(attachSignature);
  }
  if (root.document.readyState === "loading") root.document.addEventListener("DOMContentLoaded", initialize);
  else initialize();
})(typeof globalThis !== "undefined" ? globalThis : window);
