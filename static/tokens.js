
(function () {
  const form = document.getElementById("token-form");
  const tableBody = document.getElementById("tokens-table-body");
  if (!tableBody) {
    return;
  }

  const spinner = document.getElementById("token-spinner");
  const submitText = document.getElementById("token-submit-text");

  function toggleSubmit(isLoading) {
    if (!form) return;
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = !!isLoading;
    if (spinner) spinner.classList.toggle("d-none", !isLoading);
    if (submitText) submitText.textContent = isLoading ? "Добавление..." : "Добавить";
  }

  function renderEmptyState() {
    tableBody.innerHTML = `
      <tr data-empty-row>
        <td colspan="5" class="text-center">Вы не добавили ни одного токена.</td>
      </tr>
    `;
  }

  function createRow(token, index) {
    const tr = document.createElement("tr");
    tr.dataset.tokenRow = String(token.id);
    tr.innerHTML = `
      <td class="text-center" data-token-index>${index}</td>
      <td class="text-center text-break">
        <a href="https://solscan.io/token/${token.token_pubkey}" target="_blank">${token.token_pubkey}</a>
      </td>
      <td class="text-center text-uppercase">${token.symbol}</td>
      <td class="text-center">${token.token_decimal ?? "-"}</td>
      <td class="text-center">
        <button type="button" class="btn btn-sm btn-danger" data-bs-toggle="tooltip" data-bs-placement="top"
          title="Удалить" data-token-delete="${token.id}" data-token-symbol="${token.symbol}">
          <i class="bi bi-trash"></i>
        </button>
      </td>
    `;
    return tr;
  }

  function attachDeleteHandlers() {
    const buttons = tableBody.querySelectorAll("[data-token-delete]");
    buttons.forEach((button) => {
      if (button.dataset.bound === "1") {
        return;
      }
      button.dataset.bound = "1";
      button.addEventListener("click", () => {
        const tokenId = button.dataset.tokenDelete;
        const symbol = button.dataset.tokenSymbol || "token";
        if (!tokenId) return;
        const message = `Удалить токен ${symbol}?`;
        if (typeof showConfirm === "function") {
          showConfirm({
            message,
            onConfirm: () => deleteToken(tokenId),
          });
        }
      });
    });
    if (window.refreshTooltips) {
      window.refreshTooltips(tableBody);
    }
  }

  function reindexRows() {
    tableBody.querySelectorAll("[data-token-row]").forEach((row, idx) => {
      const cell = row.querySelector("[data-token-index]");
      if (cell) {
        cell.textContent = String(idx + 1);
      }
    });
  }

  async function fetchTokens() {
    const response = await fetch(buildAdminUrl("tokens", "list"), {
      credentials: "include",
    });
    if (!response.ok) {
      throw new Error("Не удалось загрузить список токенов");
    }
    return response.json();
  }

  function showError(error) {
    const key = error instanceof Error ? error.message : String(error);
    const message = window.resolveErrorMessage
      ? window.resolveErrorMessage(key, key)
      : key;
    if (typeof showErrorModal === "function") {
      showErrorModal(message);
    } else {
      console.error(message);
    }
  }

  function showSuccess(key) {
    const message = window.resolveSuccessMessage
      ? window.resolveSuccessMessage(key, key)
      : key;
    if (typeof showSuccessModal === "function") {
      showSuccessModal(message);
    }
  }

  async function refreshTable() {
    try {
      const tokens = await fetchTokens();
      if (!tokens.length) {
        renderEmptyState();
        return;
      }
      tableBody.innerHTML = "";
      tokens.forEach((token, idx) => {
        tableBody.appendChild(createRow(token, idx + 1));
      });
      attachDeleteHandlers();
    } catch (error) {
      showError(error);
    }
  }

  async function deleteToken(tokenId) {
    try {
      if (typeof showGlobalLoader === "function") showGlobalLoader();
      const response = await fetch(buildAdminUrl("tokens", tokenId), {
        method: "DELETE",
        credentials: "include",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "delete_failed");
      }
      await refreshTable();
      showSuccess("token_delited");
    } catch (error) {
      showError(error);
    } finally {
      if (typeof hideGlobalLoader === "function") hideGlobalLoader();
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!form) return;
    const data = new FormData(form);
    const tokenPubkey = (data.get("token_pubkey") || "").toString().trim();
    const symbol = (data.get("symbol") || "").toString().trim();
    const logoUri = (data.get("logo_uri") || "").toString().trim() || null;

    if (!tokenPubkey || !symbol) {
      showError("Заполните поля адреса токена и символа");
      return;
    }

    toggleSubmit(true);
    if (typeof showGlobalLoader === "function") showGlobalLoader();

    try {
      const response = await fetch(buildAdminUrl("tokens"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        credentials: "include",
        body: JSON.stringify({
          token_pubkey: tokenPubkey,
          symbol,
          logo_uri: logoUri,
        }),
      });

      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(payload.detail || "token_create_fail");
      }

      form.reset();
      await refreshTable();
      showSuccess("token_added");
    } catch (error) {
      showError(error);
    } finally {
      toggleSubmit(false);
      if (typeof hideGlobalLoader === "function") hideGlobalLoader();
    }
  }

  attachDeleteHandlers();

  if (form) {
    form.addEventListener("submit", handleSubmit);
  }
})();
