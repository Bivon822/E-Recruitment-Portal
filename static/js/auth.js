/* Behaviour shared by the login, register and password reset pages. */
(function () {
  "use strict";

  // Show/hide password: <button data-toggle-password="inputId">
  document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const input = document.getElementById(btn.dataset.togglePassword);
      if (!input) return;
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      btn.setAttribute("aria-pressed", String(show));
      const icon = btn.querySelector("i");
      icon.classList.toggle("bi-eye", show);
      icon.classList.toggle("bi-eye-slash", !show);
    });
  });

  // Loading state on submit. The submit event only fires once the browser's
  // own validation passes, so invalid forms never get stuck in "loading".
  document.querySelectorAll("form[data-auth-form]").forEach(function (form) {
    form.addEventListener("submit", function () {
      const btn = form.querySelector("[type=submit]");
      if (!btn) return;
      btn.disabled = true;
      const text = btn.querySelector(".btn-text");
      const loading = btn.querySelector(".btn-loading");
      if (text) text.classList.add("d-none");
      if (loading) loading.classList.remove("d-none");
    });
  });

  // Strength meter + confirmation match:
  // <form data-password="id_password1" data-password-confirm="id_password2">
  // with optional #strengthBar, #strengthText and #matchError elements.
  const LEVELS = [
    { label: "", cls: "bg-danger" },
    { label: "Weak", cls: "bg-danger" },
    { label: "Fair", cls: "bg-warning" },
    { label: "Good", cls: "bg-info" },
    { label: "Strong", cls: "bg-success" },
  ];

  document.querySelectorAll("form[data-password]").forEach(function (form) {
    const password = document.getElementById(form.dataset.password);
    const confirm = document.getElementById(form.dataset.passwordConfirm);
    const bar = form.querySelector("#strengthBar");
    const text = form.querySelector("#strengthText");
    const matchError = form.querySelector("#matchError");
    if (!password) return;

    function checkMatch() {
      if (!confirm) return;
      const mismatch = confirm.value !== "" && confirm.value !== password.value;
      // Native validity blocks submission and shows the browser's message.
      confirm.setCustomValidity(mismatch ? "Passwords do not match." : "");
      if (matchError) matchError.classList.toggle("d-none", !mismatch);
    }

    password.addEventListener("input", function () {
      const val = password.value;
      let score = 0;
      if (val.length >= 8) score++;
      if (/[A-Z]/.test(val) && /[a-z]/.test(val)) score++;
      if (/[0-9]/.test(val)) score++;
      if (/[^A-Za-z0-9]/.test(val)) score++;
      if (val && score === 0) score = 1;

      if (bar) {
        bar.style.width = score * 25 + "%";
        bar.className = "progress-bar " + LEVELS[score].cls;
      }
      if (text) text.textContent = LEVELS[score].label;
      checkMatch();
    });

    if (confirm) confirm.addEventListener("input", checkMatch);
  });
})();
