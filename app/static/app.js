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

// Timetable: details open beside the class, filters apply at once, and the time line keeps moving.
document.querySelectorAll(".tt-card").forEach((card) => {
  card.addEventListener("beforetoggle", (event) => {
    if (event.newState !== "open") return;
    const box = card.previousElementSibling.getBoundingClientRect();
    const below = box.bottom + 330 < window.innerHeight || box.top < 330;
    card.style.margin = "0";
    card.style.left = `${Math.max(16, Math.min(box.left, document.documentElement.clientWidth - 328))}px`;
    card.style.top = below ? `${Math.min(box.bottom + 8, window.innerHeight - 330)}px` : "auto";
    card.style.bottom = below ? "auto" : `${window.innerHeight - box.top + 8}px`;
    card.style.right = "auto";
  });
});

document.querySelectorAll("[data-autosubmit]").forEach((form) => {
  form.querySelector("[type=submit]").hidden = true;
  form.addEventListener("change", () => form.requestSubmit());
});

const printButton = document.querySelector("[data-print]");
if (printButton) {
  printButton.hidden = false;
  printButton.addEventListener("click", () => window.print());
}

const nowLine = document.querySelector(".tt-now");
if (nowLine) {
  const opened = Date.now();
  const { minute, first, last } = nowLine.dataset;
  setInterval(() => {
    const at = Number(minute) + (Date.now() - opened) / 60000;
    nowLine.hidden = at >= last;
    nowLine.style.left = `${(100 * (at - first)) / (last - first)}%`;
  }, 30000);
}

// Ask before an action that removes something.
document.querySelectorAll("[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});
