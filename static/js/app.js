/* Barangay e-Services - small, dependency-free helpers */
(function () {
  "use strict";
  var root = document.documentElement;

  /* ---------- text size + high contrast (remembered on this device) ---------- */
  function store(key, value) { try { localStorage.setItem(key, value); } catch (e) {} }
  function applyTextSize(level) {
    root.classList.remove("ts-1", "ts-2");
    if (level > 0) root.classList.add("ts-" + level);
    store("ts", String(level));
  }
  function currentLevel() {
    return root.classList.contains("ts-2") ? 2 : root.classList.contains("ts-1") ? 1 : 0;
  }
  document.querySelectorAll("[data-textsize]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var step = parseInt(btn.getAttribute("data-textsize"), 10);
      applyTextSize(step === 0 ? 0 : Math.max(0, Math.min(2, currentLevel() + step)));
    });
  });
  var hcBtn = document.querySelector("[data-contrast]");
  if (hcBtn) {
    hcBtn.setAttribute("aria-pressed", root.classList.contains("hc") ? "true" : "false");
    hcBtn.addEventListener("click", function () {
      var on = root.classList.toggle("hc");
      hcBtn.setAttribute("aria-pressed", on ? "true" : "false");
      store("hc", on ? "1" : "0");
    });
  }

  /* ---------- mobile menu ---------- */
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  /* ---------- dismissible messages ---------- */
  document.querySelectorAll("[data-dismiss]").forEach(function (btn) {
    btn.addEventListener("click", function () { btn.closest(".alert").remove(); });
  });

  /* ---------- confirm before risky actions ---------- */
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.confirm(form.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  /* ---------- print ---------- */
  document.querySelectorAll("[data-print]").forEach(function (btn) {
    btn.addEventListener("click", function () { window.print(); });
  });

  /* ---------- code input: digits only ---------- */
  var otp = document.querySelector(".otp-input");
  if (otp) {
    otp.addEventListener("input", function () { otp.value = otp.value.replace(/\D/g, "").slice(0, 6); });
  }

  /* ---------- resend countdown ---------- */
  var cd = document.querySelector("[data-countdown]");
  if (cd) {
    var left = parseInt(cd.getAttribute("data-countdown"), 10) || 0;
    var btn = document.querySelector("[data-resend-btn]");
    var label = document.querySelector("[data-countdown-label]");
    var tick = function () {
      if (left > 0) {
        if (btn) btn.disabled = true;
        if (label) label.textContent = "You can ask for a new code in " + left + " second" + (left === 1 ? "" : "s") + ".";
        left -= 1;
        setTimeout(tick, 1000);
      } else {
        if (btn) btn.disabled = false;
        if (label) label.textContent = "Did not get the code? You can ask for a new one.";
      }
    };
    tick();
  }

  /* ---------- 3-step request wizard ---------- */
  var wizard = document.querySelector("[data-wizard]");
  if (wizard) initWizard(wizard);

  function initWizard(form) {
    var steps = Array.prototype.slice.call(form.querySelectorAll(".wizard-step"));
    var dots = Array.prototype.slice.call(document.querySelectorAll(".wizard-steps li"));
    var current = parseInt(form.getAttribute("data-start-step"), 10) || 1;

    function show(n, focus) {
      current = n;
      steps.forEach(function (el, i) { el.hidden = i !== n - 1; });
      dots.forEach(function (el, i) {
        el.classList.toggle("done", i < n - 1);
        el.classList.toggle("active", i === n - 1);
        if (i === n - 1) el.setAttribute("aria-current", "step"); else el.removeAttribute("aria-current");
      });
      if (n === 3) buildSummary();
      if (focus) {
        var h = steps[n - 1].querySelector("h2");
        if (h) { h.setAttribute("tabindex", "-1"); h.focus(); }
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    }

    function stepValid(n) {
      var fields = steps[n - 1].querySelectorAll("input, select, textarea");
      for (var i = 0; i < fields.length; i++) {
        var f = fields[i];
        if (f.disabled || f.closest("[hidden]")) continue;
        if (!f.checkValidity()) { f.reportValidity(); return false; }
      }
      return true;
    }

    form.querySelectorAll("[data-next]").forEach(function (b) {
      b.addEventListener("click", function () { if (stepValid(current)) show(current + 1, true); });
    });
    form.querySelectorAll("[data-back]").forEach(function (b) {
      b.addEventListener("click", function () { show(current - 1, true); });
    });

    /* "Other" reason */
    var purpose = form.querySelector("#id_purpose_choice");
    var otherWrap = form.querySelector("[data-other-wrap]");
    var other = form.querySelector("#id_purpose_other");
    function syncOther() {
      var isOther = purpose && purpose.value === "other";
      if (otherWrap) otherWrap.hidden = !isOther;
      if (other) other.required = !!isOther;
    }
    if (purpose) { purpose.addEventListener("change", syncOther); syncOther(); }

    /* Pickup days that are too early for the chosen document are switched off */
    function syncDates() {
      var doc = form.querySelector('input[name="document_type"]:checked');
      var need = doc ? parseInt(doc.getAttribute("data-days"), 10) || 1 : 1;
      form.querySelectorAll('input[name="pickup_date"]').forEach(function (r) {
        var tooEarly = parseInt(r.getAttribute("data-n"), 10) < need;
        r.disabled = tooEarly;
        if (tooEarly && r.checked) r.checked = false;
      });
      var note = form.querySelector("[data-date-note]");
      if (note) note.textContent = need > 1 ? "This document needs about " + need + " working days, so the earliest days are not available." : "";
    }
    form.querySelectorAll('input[name="document_type"]').forEach(function (r) { r.addEventListener("change", syncDates); });
    syncDates();

    /* Show the chosen file name */
    var file = form.querySelector('input[type="file"]');
    var fileNote = form.querySelector("[data-file-note]");
    if (file && fileNote) {
      file.addEventListener("change", function () {
        if (file.files && file.files[0]) {
          fileNote.querySelector("span").textContent = "Attached: " + file.files[0].name;
          fileNote.classList.add("show");
        } else { fileNote.classList.remove("show"); }
      });
    }

    function text(sel) { var el = form.querySelector(sel); return el ? el.value.trim() : ""; }
    function checkedLabel(name, attr) {
      var el = form.querySelector('input[name="' + name + '"]:checked');
      return el ? (el.getAttribute(attr) || "") : "";
    }
    function buildSummary() {
      var set = function (key, val) {
        var el = form.querySelector('[data-sum="' + key + '"]');
        if (el) el.textContent = val || "-";
      };
      var purposeText = purpose && purpose.value === "other" ? text("#id_purpose_other") : (purpose ? purpose.value : "");
      set("doc", checkedLabel("document_type", "data-name"));
      set("applicant", text("#id_full_name"));
      set("purpose", purposeText);
      set("date", checkedLabel("pickup_date", "data-label"));
      set("slot", checkedLabel("pickup_slot", "data-label"));
      set("fee", checkedLabel("document_type", "data-fee"));
    }
    form.addEventListener("change", function () { if (current === 3) buildSummary(); });

    /* Do not let Enter jump ahead in the middle of the form */
    form.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && e.target.tagName === "INPUT" && e.target.type !== "submit") {
        e.preventDefault();
        if (current < 3 && stepValid(current)) show(current + 1, true);
      }
    });

    show(current, false);
  }
})();
