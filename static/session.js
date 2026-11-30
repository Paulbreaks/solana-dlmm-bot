// Helper для страницы запуска: обновляет блок с параметрами режима.
document.addEventListener("DOMContentLoaded", () => {
  const summary = document.querySelector("[data-mode-summary]");
  const select = document.querySelector("[data-mode-select]");
  if (!summary || !select) {
    return;
  }

  const lowerEl = summary.querySelector("[data-mode-lower]");
  const upperEl = summary.querySelector("[data-mode-upper]");
  const corridorEl = summary.querySelector("[data-mode-corridor]");
  const bufferEl = summary.querySelector("[data-mode-buffer]");
  const upEl = summary.querySelector("[data-mode-up]");
  const downEl = summary.querySelector("[data-mode-down]");
  const cooldownEl = summary.querySelector("[data-mode-cooldown]");
  const timeoutEl = summary.querySelector("[data-mode-timeout]");
  const descEl = summary.querySelector("[data-mode-desc]");

  const getText = (value) => {
    if (value === undefined || value === null || value === "") return "-";
    return value;
  };

  const updateSummary = (option) => {
    if (!option) return;
    if (lowerEl) lowerEl.textContent = getText(option.dataset.modeLower);
    if (upperEl) upperEl.textContent = getText(option.dataset.modeUpper);
    if (corridorEl) corridorEl.textContent = getText(option.dataset.modeCorridor);
    if (bufferEl) bufferEl.textContent = getText(option.dataset.modeBuffer);
    if (upEl) upEl.textContent = getText(option.dataset.modeBinsUp);
    if (downEl) downEl.textContent = getText(option.dataset.modeBinsDown);
    if (cooldownEl) cooldownEl.textContent = getText(option.dataset.modeCooldown);
    if (timeoutEl) timeoutEl.textContent = getText(option.dataset.modeTimeout);
    if (descEl) descEl.textContent = getText(option.dataset.modeDesc);
  };

  select.addEventListener("change", () => {
    const option = select.options[select.selectedIndex];
    updateSummary(option);
  });

  const initialOption = (() => {
    if (select.selectedIndex >= 0) {
      return select.options[select.selectedIndex];
    }
    return Array.from(select.options).find((opt) => !opt.disabled) || null;
  })();

  if (initialOption) {
    updateSummary(initialOption);
  }
});
