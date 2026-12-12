/**
 * Accessible genre tabs (WAI-ARIA tabs pattern, automatic activation).
 * ← → / Home / End move focus and select; the shelf is the shared tabpanel.
 */

export function renderTabs(container, { items, active, panelId, onSelect }) {
  container.replaceChildren();
  const buttons = items.map((item) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "tab";
    button.id = `tab-${item.slug || "all"}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-controls", panelId);
    button.dataset.slug = item.slug;
    button.textContent = item.name;
    if (typeof item.count === "number") {
      const count = document.createElement("span");
      count.className = "tab__count";
      count.textContent = String(item.count);
      count.setAttribute("aria-hidden", "true");
      button.append(count);
    }
    container.append(button);
    return button;
  });

  const select = (slug, { focus = false, notify = true } = {}) => {
    for (const button of buttons) {
      const on = button.dataset.slug === slug;
      button.setAttribute("aria-selected", String(on));
      button.tabIndex = on ? 0 : -1;
      if (on && focus) button.focus();
      if (on) button.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    }
    if (notify) onSelect(slug);
  };

  container.addEventListener("click", (e) => {
    const button = e.target.closest('[role="tab"]');
    if (button && button.getAttribute("aria-selected") !== "true") select(button.dataset.slug);
  });

  container.addEventListener("keydown", (e) => {
    const index = buttons.indexOf(document.activeElement);
    if (index < 0) return;
    let next = -1;
    if (e.key === "ArrowRight") next = (index + 1) % buttons.length;
    else if (e.key === "ArrowLeft") next = (index - 1 + buttons.length) % buttons.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = buttons.length - 1;
    if (next < 0) return;
    e.preventDefault();
    select(buttons[next].dataset.slug, { focus: true });
  });

  select(active, { notify: false });
  container.hidden = false;
  return { select };
}
