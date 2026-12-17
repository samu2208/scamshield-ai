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

for (const form of document.querySelectorAll("[data-feedback]")) {
  const button = form.querySelector("button");
  const status = form.querySelector("[data-feedback-status]");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const fields = new FormData(form);
    button.disabled = true;
    status.hidden = false;
    status.classList.remove("error");
    status.textContent = "Saving feedback…";
    try {
      const response = await fetch("/api/v1/feedback", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": fields.get("csrf_token"),
        },
        body: JSON.stringify({
          scan_id: form.dataset.feedback,
          feedback_type: fields.get("feedback_type"),
          comments: fields.get("comments"),
        }),
      });
      if (!response.headers.get("Content-Type")?.includes("application/json")) {
        throw new Error("Feedback could not be saved. Try again.");
      }
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error(result.error || "Feedback could not be saved.");
      status.textContent = "Feedback saved.";
    } catch (error) {
      status.classList.add("error");
      status.textContent = error.message === "Failed to fetch"
        ? "Feedback could not be sent. Try again."
        : error.message;
    } finally {
      button.disabled = false;
    }
  });
}
