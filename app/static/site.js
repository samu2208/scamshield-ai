const root = document.documentElement;
const theme = document.querySelector(".theme-button");

function applyTheme(value) {
  root.dataset.theme = value;
  if (theme) {
    theme.setAttribute("aria-label", value === "dark" ? "Switch to light theme" : "Switch to dark theme");
    theme.querySelector("span").textContent = value === "dark" ? "☼" : "☾";
  }
  window.dispatchEvent(new Event("scamshield:theme"));
}

if (theme) {
  let savedTheme;
  try { savedTheme = localStorage.getItem("scamshield-theme"); } catch {}
  applyTheme(savedTheme === "light" ? "light" : "dark");
  theme.hidden = false;
  theme.addEventListener("click", () => {
    const value = root.dataset.theme === "dark" ? "light" : "dark";
    applyTheme(value);
    try { localStorage.setItem("scamshield-theme", value); } catch {}
  });
}

const menu = document.querySelector(".nav-toggle");
const navigation = document.getElementById("main-nav");
if (menu && navigation) {
  menu.addEventListener("click", () => {
    const open = menu.getAttribute("aria-expanded") !== "true";
    menu.setAttribute("aria-expanded", String(open));
    navigation.classList.toggle("open", open);
  });
  menu.parentElement.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && navigation.classList.contains("open")) {
      menu.setAttribute("aria-expanded", "false");
      navigation.classList.remove("open");
      menu.focus();
    }
  });
}

for (const form of document.querySelectorAll("[data-scan-form]")) {
  const button = form.querySelector("[data-scan-button]");
  const loading = form.querySelector("[data-loading]");
  form.addEventListener("submit", () => {
    button.disabled = true;
    loading.hidden = false;
  });
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    loading.hidden = true;
  });
}
