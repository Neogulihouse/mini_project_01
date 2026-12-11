// 사이드바 아이콘 말풍선. 글자(.nav-label)가 숨은 아이콘 모드에서만 보인다.
const GAP = 10;      // 항목과 말풍선 사이 간격 (화살표 포함)
const MARGIN = 8;    // 화면 가장자리 여백

export function initSidebarTooltips() {
  const sidebar = document.getElementById("sidebar");
  if (!sidebar) return;

  const items = sidebar.querySelectorAll(".nav-item");
  items.forEach(item => {
    const label = item.querySelector(".nav-label");
    // 알림 항목은 배지 개수용 aria-label이 따로 있어 덮어쓰지 않는다.
    if (label && !item.hasAttribute("aria-label") && !item.querySelector(".nav-badge")) {
      item.setAttribute("aria-label", label.textContent.trim());
    }
  });

  const tip = document.createElement("div");
  tip.id = "side-tip";
  tip.className = "side-tip";
  tip.setAttribute("role", "tooltip");
  tip.setAttribute("aria-hidden", "true");
  document.body.appendChild(tip);

  let current = null;

  const hide = () => {
    current = null;
    tip.classList.remove("show");
  };

  const show = item => {
    const label = item.querySelector(".nav-label");
    if (!label || getComputedStyle(label).display !== "none") return hide();
    if (item.closest(".app")?.classList.contains("side-closed")) return hide();
    const text = label.textContent.trim();
    if (!text) return hide();

    current = item;
    tip.textContent = text;

    const below = window.matchMedia("(max-width: 639px)").matches;
    tip.classList.toggle("below", below);
    tip.classList.remove("show");
    tip.style.left = "0px";
    tip.style.top = "0px";

    const r = item.getBoundingClientRect();
    const t = tip.getBoundingClientRect();
    let left, top;
    if (below) {
      left = r.left + r.width / 2 - t.width / 2;
      top = r.bottom + GAP;
    } else {
      left = r.right + GAP;
      top = r.top + r.height / 2 - t.height / 2;
    }
    const maxL = window.innerWidth - t.width - MARGIN;
    const maxT = window.innerHeight - t.height - MARGIN;
    const cl = Math.max(MARGIN, Math.min(left, maxL));
    const ct = Math.max(MARGIN, Math.min(top, maxT));
    tip.style.left = Math.round(cl) + "px";
    tip.style.top = Math.round(ct) + "px";
    // 화살표는 항목 중심을 가리키도록 (가장자리로 밀렸을 때도 맞춘다)
    if (below) tip.style.setProperty("--arrow", Math.round(r.left + r.width / 2 - cl) + "px");
    else tip.style.setProperty("--arrow", Math.round(r.top + r.height / 2 - ct) + "px");
    tip.classList.add("show");
  };

  const itemOf = e => (e.target instanceof Element ? e.target.closest(".nav-item") : null);

  sidebar.addEventListener("mouseover", e => {
    const item = itemOf(e);
    if (item && item !== current && sidebar.contains(item)) show(item);
  });
  sidebar.addEventListener("focusin", e => {
    const item = itemOf(e);
    if (item) show(item);
  });
  sidebar.addEventListener("mouseout", e => {
    const item = itemOf(e);
    if (!item) return;
    const to = e.relatedTarget instanceof Element ? e.relatedTarget.closest(".nav-item") : null;
    if (to !== item) hide();   // 다른 항목으로 가면 mouseover가 새로 띄운다
  });
  sidebar.addEventListener("focusout", hide);
  sidebar.addEventListener("click", hide);
  sidebar.addEventListener("scroll", hide, { passive: true });
  window.addEventListener("scroll", hide, { passive: true, capture: true });
  window.addEventListener("resize", hide);
  document.addEventListener("keydown", e => { if (e.key === "Escape") hide(); });
}
