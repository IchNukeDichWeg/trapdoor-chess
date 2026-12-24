// theme.js -- light or dark, set before the styles load (so not a module)
// before the styles, so the page never shows the wrong colours first. app.js calls it after a change
let theme = "auto";
const system = matchMedia("(prefers-color-scheme: dark)");
function applyTheme(want = theme) {
  theme = want;
  document.documentElement.dataset.theme = want === "light" || want === "dark" ? want : system.matches ? "dark" : "light";
}
try { theme = JSON.parse(localStorage.getItem("prefs")).theme; } catch { /* a new browser */ }
applyTheme();
system.addEventListener("change", () => applyTheme());
