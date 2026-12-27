"use strict";

// Login page: fill in a demo account, show or hide the password.
document.querySelectorAll("[data-demo]").forEach((button) => {
  button.addEventListener("click", () => {
    const form = document.querySelector(".login-form");
    form.username.value = button.dataset.demo;
    form.password.value = button.closest("[data-demo-password]").dataset.demoPassword;
    form.querySelector("[type=submit]").focus();
  });
});

const toggle = document.querySelector("[data-toggle-password]");
if (toggle) {
  const field = document.getElementById("password");
  toggle.hidden = false;
  toggle.addEventListener("click", () => {
    const show = field.type === "password";
    field.type = show ? "text" : "password";
    toggle.textContent = show ? "Hide" : "Show";
  });
}

// Account menu: close on Escape or a click elsewhere.
const account = document.querySelector(".account");
if (account) {
  document.addEventListener("click", (event) => {
    if (!account.contains(event.target)) account.open = false;
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && account.open) {
      account.open = false;
      account.querySelector("summary").focus();
    }
  });
}
