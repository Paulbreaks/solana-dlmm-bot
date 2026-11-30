(function () {
  const pageRoot = document.getElementById("trademodes-page");
  if (!pageRoot) return;

  const canEdit = pageRoot.dataset.canEdit === "true";

  const selectEl = document.getElementById("trademode-select");
  const editForm = document.getElementById("trademode-form-edit");
  const createForm = document.getElementById("trademode-form-create");
  const deleteBtn = document.getElementById("delete-mode-btn");
  const saveBtn = document.getElementById("save-mode-btn");
  const saveSpinner = document.getElementById("mode-save-spinner");
  const saveText = document.getElementById("mode-save-text");
  const createBtn = document.getElementById("create-mode-btn");
  const createSpinner = document.getElementById("mode-create-spinner");
  const createText = document.getElementById("mode-create-text");
  const modeDescription = document.getElementById("mode-description");
  const createModeField = document.getElementById("create-mode-field");

  function safeParse(text, fallback) {
    if (!text) return fallback;
    try {
      return JSON.parse(text);
    } catch (e) {
      return fallback;
    }
  }

  const modesSource = document.getElementById("trademodes-data");
  const metaSource = document.getElementById("trademodes-meta");
  const parsedModes = safeParse(modesSource?.textContent, []);
  let modes = Array.isArray(parsedModes) ? parsedModes : [];
  const meta = safeParse(metaSource?.textContent, {});
  const allowedModes = Array.isArray(meta.allowed_modes)
    ? meta.allowed_modes
    : [];
  let nextModeName = meta.next_mode || null;

  const numericFields = [
    "bin_buffer",
    "post_bin_buffer",
    "priority_mult",
    "bins_start_range",
    "bins_up_rebalance",
    "bins_down_rebalance",
    "up_from_last_binid",
    "down_from_last_binid",
    "cooldown",
    "position_timeout",
    "up_from_cbinid_at",
    "down_from_cbinid_at",
    "max_bins_away_up",
    "max_bins_away_down",
    "step_bins_limit_up",
    "step_bins_limit_down",
  ];

  function apiFetch(url, { method = "GET", body } = {}) {
    const options = {
      method,
      credentials: "include",
      headers: { Accept: "application/json" },
    };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(url, options).then(async (response) => {
      const text = await response.text();
      let payload = null;
      if (text) {
        try {
          payload = JSON.parse(text);
        } catch (err) {
          payload = null;
        }
      }
      if (!response.ok) {
        const detail =
          payload && typeof payload.detail === "string"
            ? payload.detail
            : "server_error";
        const error = new Error(detail);
        error.code = detail;
        throw error;
      }
      return payload;
    });
  }

  function getErrorMessage(error) {
    if (!error)
      return window.resolveErrorMessage
        ? window.resolveErrorMessage("default")
        : "Произошла ошибка";
    const code = error.code || error.message;
    if (code && window.resolveErrorMessage) {
      return window.resolveErrorMessage(code);
    }
    return (
      error.message ||
      (window.resolveErrorMessage
        ? window.resolveErrorMessage("default")
        : "Произошла ошибка")
    );
  }

  function toggleButtonState(
    button,
    spinner,
    textEl,
    isLoading,
    loadingText,
    idleText,
  ) {
    if (!button) return;
    button.disabled = !!isLoading;
    if (spinner) spinner.classList.toggle("d-none", !isLoading);
    if (textEl) textEl.textContent = isLoading ? loadingText : idleText;
  }

  function initTooltips() {
    if (!window.bootstrap || typeof window.bootstrap.Tooltip !== "function")
      return;
    const triggers = Array.from(
      document.querySelectorAll('[data-bs-toggle="tooltip"]'),
    );
    triggers.forEach((el) => window.bootstrap.Tooltip.getOrCreateInstance(el));
  }

  function sortModes(list) {
    const indexOf = (mode) => {
      const idx = allowedModes.indexOf(mode.mode || mode);
      return idx === -1 ? 999 : idx;
    };
    return [...list].sort((a, b) => indexOf(a) - indexOf(b));
  }

  function findModeById(id) {
    const numericId = Number(id);
    return modes.find((item) => Number(item.id) === numericId);
  }

  function findDefaultMode() {
    const base = modes.find((item) => item.mode === "mode1");
    return base || modes[0] || null;
  }

  function findNextAvailableMode() {
    const existing = new Set(modes.map((item) => item.mode));
    for (const name of allowedModes) {
      if (!existing.has(name)) return name;
    }
    return null;
  }

  function rebuildSelect(selectedId) {
    if (!selectEl) return;
    selectEl.innerHTML = "";
    sortModes(modes).forEach((mode) => {
      const option = document.createElement("option");
      option.value = String(mode.id);
      option.dataset.mode = mode.mode;
      option.textContent = `${mode.mode} — ${mode.mode_description}`;
      selectEl.appendChild(option);
    });
    if (selectedId !== undefined && selectedId !== null) {
      selectEl.value = String(selectedId);
    }
    if (!selectEl.value && selectEl.options.length > 0) {
      selectEl.value = selectEl.options[0].value;
    }
  }

  function fillForm(formEl, mode, isNew) {
    if (!formEl || !mode) return;
    if (formEl === editForm) {
      formEl.dataset.modeId = isNew ? "" : String(mode.id);
    }
    const modeInput = formEl.querySelector('input[name="mode"]');
    if (modeInput) modeInput.value = mode.mode || "";
    const descriptionInput = formEl.querySelector(
      'input[name="mode_description"]',
    );
    if (descriptionInput) descriptionInput.value = mode.mode_description || "";
    numericFields.forEach((field) => {
      const input = formEl.elements[field];
      if (input) {
        input.value = mode[field] ?? "";
      }
    });
  }

  function getPayload(formEl, includeMode) {
    const payload = {};
    const descriptionInput = formEl.querySelector(
      'input[name="mode_description"]',
    );
    const description = descriptionInput ? descriptionInput.value.trim() : "";
    if (!description) throw new Error("invalid_input");
    payload.mode_description = description;
    numericFields.forEach((field) => {
      const input = formEl.elements[field];
      const value = input ? input.value.trim() : "";
      const num = Number(value);
      if (!Number.isFinite(num) || !Number.isInteger(num)) {
        throw new Error("invalid_input");
      }
      payload[field] = num;
    });
    if (includeMode) {
      const modeInput = formEl.querySelector('input[name="mode"]');
      if (modeInput && modeInput.value.trim()) {
        payload.mode = modeInput.value.trim();
      }
    }
    return payload;
  }

  function setPermissions() {
    if (!canEdit) {
      const inputs = pageRoot.querySelectorAll("input, select, button");
      inputs.forEach((el) => {
        if (el.tagName === "BUTTON") {
          el.disabled = true;
        } else {
          el.readOnly = true;
          el.disabled = true;
        }
      });
    }
  }

  function getCurrentMode() {
    const currentId = editForm?.dataset.modeId;
    return currentId ? findModeById(currentId) : null;
  }

  function handleSelectChange() {
    const mode = findModeById(selectEl.value);
    if (mode) {
      fillForm(editForm, mode, false);
      if (deleteBtn) {
        const locked = !canEdit || mode.mode === "mode1";
        deleteBtn.disabled = locked;
      }
      if (saveBtn) saveBtn.disabled = !canEdit;
    }
  }

  function resetCreateForm() {
    if (!createForm) return;
    const base = getCurrentMode() || findDefaultMode();
    const nextName =
      findNextAvailableMode() || nextModeName || (base ? base.mode : "");
    if (base) {
      fillForm(createForm, { ...base, mode: nextName }, true);
    } else {
      createForm.reset();
      const modeInput = createForm.querySelector('input[name="mode"]');
      if (modeInput) modeInput.value = nextName || "";
    }
    if (createModeField) createModeField.value = nextName || "";
  }

  async function handleEditSubmit(event) {
    event.preventDefault();
    if (!canEdit) return;
    const payload = getPayload(editForm, false);
    const modeId = editForm.dataset.modeId;
    if (!modeId) return;

    toggleButtonState(
      saveBtn,
      saveSpinner,
      saveText,
      true,
      "Сохраняем...",
      "Сохранить",
    );
    if (typeof showGlobalLoader === "function") showGlobalLoader();

    try {
      const saved = await apiFetch(buildAdminUrl("trademodes", modeId), {
        method: "PUT",
        body: payload,
      });
      const idx = modes.findIndex(
        (item) => Number(item.id) === Number(saved.id),
      );
      if (idx !== -1) modes[idx] = saved;
      rebuildSelect(saved.id);
      fillForm(editForm, saved, false);
      const msg = window.resolveSuccessMessage
        ? window.resolveSuccessMessage("trademode_updated")
        : "Режим обновлён";
      showSuccessModal(msg);
    } catch (error) {
      showErrorModal(getErrorMessage(error));
    } finally {
      if (typeof hideGlobalLoader === "function") hideGlobalLoader();
      toggleButtonState(
        saveBtn,
        saveSpinner,
        saveText,
        false,
        "Сохраняем...",
        "Сохранить",
      );
    }
  }

  async function handleCreateSubmit(event) {
    event.preventDefault();
    if (!canEdit) return;
    const payload = getPayload(createForm, true);
    if (!payload.mode && createModeField)
      payload.mode = createModeField.value.trim();

    toggleButtonState(
      createBtn,
      createSpinner,
      createText,
      true,
      "Создаём...",
      "Создать",
    );
    if (typeof showGlobalLoader === "function") showGlobalLoader();

    try {
      const saved = await apiFetch(buildAdminUrl("trademodes"), {
        method: "POST",
        body: payload,
      });
      modes.push(saved);
      rebuildSelect(saved.id);
      fillForm(editForm, saved, false);
      editForm.dataset.modeId = String(saved.id);
      selectEl.value = String(saved.id);
      const msg = window.resolveSuccessMessage
        ? window.resolveSuccessMessage("trademode_created")
        : "Режим создан";
      showSuccessModal(msg);
      nextModeName = findNextAvailableMode();
      resetCreateForm();
    } catch (error) {
      showErrorModal(getErrorMessage(error));
    } finally {
      if (typeof hideGlobalLoader === "function") hideGlobalLoader();
      toggleButtonState(
        createBtn,
        createSpinner,
        createText,
        false,
        "Создаём...",
        "Создать",
      );
    }
  }

  async function deleteMode() {
    const mode = getCurrentMode();
    if (!mode) return;
    if (mode.mode === "mode1") {
      showErrorModal(getErrorMessage({ code: "mode_delete_forbidden" }));
      return;
    }
    await apiFetch(buildAdminUrl("trademodes", mode.id), { method: "DELETE" });
    modes = modes.filter((item) => Number(item.id) !== Number(mode.id));
    const msg = window.resolveSuccessMessage
      ? window.resolveSuccessMessage("trademode_deleted")
      : "Режим удалён";
    showSuccessModal(msg);
    rebuildSelect();
    if (modes.length) {
      handleSelectChange();
    } else if (createModeField) {
      createModeField.value = findNextAvailableMode() || "";
    }
    nextModeName = findNextAvailableMode();
    resetCreateForm();
  }

  function confirmDelete() {
    const mode = getCurrentMode();
    if (!mode || !canEdit) return;
    const message = `Удалить режим ${mode.mode}?`;
    if (typeof showConfirm === "function") {
      showConfirm({
        message,
        onConfirm: () =>
          deleteMode().catch((error) => showErrorModal(getErrorMessage(error))),
      });
    } else if (window.confirm(message)) {
      deleteMode().catch((error) => showErrorModal(getErrorMessage(error)));
    }
  }

  function init() {
    rebuildSelect();
    if (selectEl && selectEl.value) {
      if (editForm) {
        editForm.dataset.modeId = selectEl.value;
      }
      handleSelectChange();
    } else if (modes.length) {
      fillForm(editForm, modes[0], false);
      if (editForm) {
        editForm.dataset.modeId = modes[0].id;
      }
    }
    resetCreateForm();
    initTooltips();
    setPermissions();

    if (selectEl) selectEl.addEventListener("change", handleSelectChange);
    if (editForm) editForm.addEventListener("submit", handleEditSubmit);
    if (createForm) createForm.addEventListener("submit", handleCreateSubmit);
    if (deleteBtn) deleteBtn.addEventListener("click", confirmDelete);

    const createTabBtn = document.getElementById("tab-create-new");
    if (createTabBtn) {
      createTabBtn.addEventListener("shown.bs.tab", resetCreateForm);
    }
  }

  init();
})();
