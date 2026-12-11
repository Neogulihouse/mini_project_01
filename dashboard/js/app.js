import { startRouter, go } from "./router.js";
import { confirmModal, toast } from "./ui.js";
import { startNotify } from "./notify.js";
import { initSidebar } from "./sidebar.js";
import { initSidebarTooltips } from "./tooltip.js";

document.getElementById("search-form").addEventListener("submit", e => {
  e.preventDefault();
  const v = document.getElementById("search-input").value.trim();
  go("#/alerts" + (v ? "?q=" + encodeURIComponent(v) : ""));
});
document.getElementById("btn-msg").addEventListener("click", () => toast("새 메시지가 없어요"));
document.getElementById("logout").addEventListener("click", async e => {
  e.preventDefault();
  const ok = await confirmModal("로그아웃", "예시 화면이라 실제 로그인 세션은 없어요. 그래도 로그아웃할까요?", "로그아웃", false);
  if (ok) toast("로그아웃했어요 (예시)");
});
initSidebar();
initSidebarTooltips();
startRouter();
startNotify();
