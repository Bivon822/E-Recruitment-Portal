/* Applicant app behaviour: mobile sidebar, confirmation dialog, small form helpers. */
(function () {
  "use strict";

  // ---------- Mobile sidebar ----------
  const sidebar = document.getElementById("appSidebar");
  const toggles = document.querySelectorAll("[data-sidebar-toggle]");

  function setSidebar(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("open", open);
    toggles.forEach((t) => t.setAttribute("aria-expanded", String(open)));
  }

  toggles.forEach((t) =>
    t.addEventListener("click", () => setSidebar(!sidebar.classList.contains("open")))
  );
  document.querySelectorAll("[data-sidebar-close]").forEach((el) =>
    el.addEventListener("click", () => setSidebar(false))
  );
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setSidebar(false);
  });

  // ---------- Confirmation dialog ----------
  // <form data-confirm="Delete this record?" data-confirm-title="..." data-confirm-button="Delete">
  const modalEl = document.getElementById("confirmModal");
  let pendingForm = null;

  if (modalEl && window.bootstrap) {
    const modal = new bootstrap.Modal(modalEl);
    const title = modalEl.querySelector("[data-confirm-title]");
    const body = modalEl.querySelector("[data-confirm-body]");
    const okBtn = modalEl.querySelector("[data-confirm-ok]");

    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (e) => {
        if (form.dataset.confirmed === "1") return;
        e.preventDefault();
        pendingForm = form;
        title.textContent = form.dataset.confirmTitle || "Are you sure?";
        body.textContent = form.dataset.confirm;
        okBtn.textContent = form.dataset.confirmButton || "Confirm";
        okBtn.className = "btn " + (form.dataset.confirmTone === "brand" ? "btn-brand" : "btn-danger");
        modal.show();
      });
    });

    let confirmedForm = null;

    okBtn.addEventListener("click", () => {
      if (!pendingForm) return;
      confirmedForm = pendingForm;
      confirmedForm.dataset.confirmed = "1";
      modal.hide();
    });

    modalEl.addEventListener("hidden.bs.modal", () => {
      const form = confirmedForm;
      confirmedForm = null;
      pendingForm = null;
      if (form) form.requestSubmit ? form.requestSubmit() : form.submit();
    });
  }

  // ---------- "I currently work here" disables the end date ----------
  const current = document.getElementById("id_currently_working");
  const endDate = document.getElementById("id_end_date");
  if (current && endDate) {
    const sync = () => {
      endDate.disabled = current.checked;
      if (current.checked) endDate.value = "";
    };
    current.addEventListener("change", sync);
    sync();
  }

  // ---------- Prevent double submits ----------
  document.querySelectorAll("form[data-once]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (e.defaultPrevented) return;
      const btn = e.submitter || form.querySelector("[type=submit]");
      // A disabled button's name/value isn't submitted, so keep which button was
      // pressed (e.g. action=publish vs action=draft) in a hidden field.
      if (btn && btn.name) {
        const keep = document.createElement("input");
        keep.type = "hidden";
        keep.name = btn.name;
        keep.value = btn.value;
        form.appendChild(keep);
      }
      if (btn) {
        btn.disabled = true;
        btn.dataset.originalText = btn.innerHTML;
        btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>Please wait...';
      }
    });
  });

  // ---------- Submission progress dialog ----------
  // <form data-progress-submit data-progress-steps="Step one|Step two|Step three">
  // Posts the form in the background, walks through the steps as the request
  // progresses, then follows the server's {"redirect": url, "ok": bool} reply.
  // Without JavaScript (or if anything fails) the form submits normally.
  const progressEl = document.getElementById("progressModal");

  if (progressEl && window.bootstrap && window.fetch) {
    const progressModal = new bootstrap.Modal(progressEl);
    const fill = progressEl.querySelector("[data-progress-fill]");
    const track = progressEl.querySelector("[data-progress-track]");
    const titleEl = progressEl.querySelector("[data-progress-title]");
    const textEl = progressEl.querySelector("[data-progress-text]");
    const iconEl = progressEl.querySelector("[data-progress-icon]");
    const stepsEl = progressEl.querySelector("[data-progress-steps]");
    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

    function setPercent(pct) {
      fill.style.width = pct + "%";
      track.setAttribute("aria-valuenow", String(Math.round(pct)));
    }

    function setStep(index) {
      stepsEl.querySelectorAll("li").forEach((li, i) => {
        li.classList.toggle("done", i < index);
        li.classList.toggle("active", i === index);
        li.querySelector(".ps-icon").innerHTML = i < index ? '<i class="bi bi-check-lg"></i>' : "";
      });
    }

    async function runProgress(form) {
      const steps = (form.dataset.progressSteps || "Preparing|Sending|Finishing").split("|");
      stepsEl.innerHTML = steps
        .map((label) => '<li><span class="ps-icon" aria-hidden="true"></span><span></span></li>')
        .join("");
      stepsEl.querySelectorAll("li > span:last-child").forEach((span, i) => (span.textContent = steps[i]));

      titleEl.textContent = form.dataset.progressTitle || "Submitting...";
      textEl.textContent = "Please keep this page open.";
      iconEl.className = "bi bi-send";
      track.classList.remove("is-done");
      setPercent(5);
      setStep(0);
      progressModal.show();

      const request = fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" },
        credentials: "same-origin",
      });

      // Step 1 while the request starts; step 2 creeps forward until the server answers.
      await wait(500);
      setStep(1);
      setPercent(35);
      let pct = 35;
      const creep = setInterval(() => {
        pct = Math.min(88, pct + (88 - pct) * 0.12);
        setPercent(pct);
      }, 200);

      let data;
      try {
        const [response] = await Promise.all([request, wait(700)]);
        if (!response.ok) throw new Error("HTTP " + response.status);
        data = await response.json();
      } finally {
        clearInterval(creep);
      }

      if (!data.ok) {
        // Not accepted (e.g. closed job): go where the server says; it shows why.
        window.location.assign(data.redirect);
        return;
      }

      const last = steps.length - 1;
      setStep(last);
      setPercent(94);
      await wait(450);

      setStep(steps.length);
      setPercent(100);
      track.classList.add("is-done");
      iconEl.className = "bi bi-check-lg";
      titleEl.textContent = form.dataset.progressDone || "Done!";
      textEl.textContent = "Taking you to your confirmation...";
      await wait(700);
      window.location.assign(data.redirect);
    }

    document.querySelectorAll("form[data-progress-submit]").forEach((form) => {
      form.addEventListener("submit", (e) => {
        if (e.defaultPrevented) return; // e.g. waiting for the confirm dialog
        e.preventDefault();
        runProgress(form).catch(() => {
          // Fall back to a normal submit (doesn't re-trigger these handlers).
          progressModal.hide();
          form.submit();
        });
      });
    });
  }
})();
