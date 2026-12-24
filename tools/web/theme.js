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

// an empty page must say why it is empty. This file runs also when a part of the page is missing
function trouble(text) {
  const p = document.getElementById("trouble");
  p.textContent = text;
  p.hidden = !text;
}
addEventListener("load", () => {
  if (!window.started) trouble("A part of this page did not load. An ad blocker can do that: switch it off for this address, then load the page again.");
});
