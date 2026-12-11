const KEY = "sidebarClosed";

function readSaved() {
  try { return localStorage.getItem(KEY) === "1"; } catch { return false; }
}
function save(closed) {
  try { localStorage.setItem(KEY, closed ? "1" : "0"); } catch { /* 저장 불가 환경은 무시 */ }
}

export function initSidebar() {
  const app = document.querySelector(".app");
  const btn = document.getElementById("btn-side");
  if (!app || !btn) return;

  const apply = closed => {
    app.classList.toggle("side-closed", closed);
    btn.setAttribute("aria-expanded", String(!closed));
    btn.setAttribute("aria-label", closed ? "메뉴 열기" : "메뉴 닫기");
  };

  app.classList.add("no-anim");
  apply(readSaved());
  requestAnimationFrame(() => requestAnimationFrame(() => app.classList.remove("no-anim")));

  btn.addEventListener("click", () => {
    const closed = !app.classList.contains("side-closed");
    apply(closed);
    save(closed);
  });
}
