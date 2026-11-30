
(function () {
  const form = document.getElementById("wallet-form");
  const tableBody = document.getElementById("wallets-table-body");
  if (!tableBody) {
    return;
  }

  const spinner = document.getElementById("wallet-spinner");
  const submitText = document.getElementById("wallet-submit-text");

  function toggleSubmit(isLoading) {
    if (!form) return;
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = !!isLoading;
    if (spinner) spinner.classList.toggle("d-none", !isLoading);
    if (submitText) submitText.textContent = isLoading ? "Создаём..." : "Создать";
  }

  function showError(error) {
    const message = error instanceof Error ? error.message : String(error);
    if (typeof showErrorModal === "function") {
      showErrorModal(message);
    } else {
      console.error(message);
    }
  }

  function showSuccess(message) {
    if (typeof showSuccessModal === "function") {
      showSuccessModal(message);
    }
  }

  function attachDeleteHandlers() {
    const buttons = tableBody.querySelectorAll("[data-wallet-delete]");
    buttons.forEach((button) => {
      if (button.dataset.bound === "1") {
        return;
      }
      button.dataset.bound = "1";
      button.addEventListener("click", () => {
        const walletId = button.dataset.walletDelete;
        if (!walletId) return;
        const message = "Удалить кошелёк?";
        if (typeof showConfirm === "function") {
          showConfirm({
            message,
            onConfirm: () => deleteWallet(walletId),
          });
        }
      });
    });
    if (window.refreshTooltips) {
      window.refreshTooltips(tableBody);
    }
  }

  async function refreshTable() {
    try {
      const response = await fetch(buildAdminUrl("wallets", "fragment"), {
        credentials: "include",
        headers: { Accept: "text/html" },
      });
      if (!response.ok) {
        throw new Error("Не удалось обновить список кошельков");
      }
      const html = await response.text();
      tableBody.innerHTML = html;
      attachDeleteHandlers();
      loadWalletBalances();
    } catch (error) {
      showError(error);
    }
  }

  async function createWallet(event) {
    event.preventDefault();
    if (!form) return;
    const formData = new FormData(form);
    const walletType = (formData.get("wallet_type") || "").toString();
    if (!walletType) {
      showError("Выберите тип кошелька");
      return;
    }

    toggleSubmit(true);
    if (typeof showGlobalLoader === "function") showGlobalLoader();

    try {
      const response = await fetch(buildAdminUrl("wallets"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        credentials: "include",
        body: JSON.stringify({ wallet_type: walletType }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(payload.detail || "Не удалось создать кошелёк");
      }

      form.reset();
      await refreshTable();
      showSuccess("Кошелёк создан");
    } catch (error) {
      showError(error);
    } finally {
      toggleSubmit(false);
      if (typeof hideGlobalLoader === "function") hideGlobalLoader();
    }
  }

  async function deleteWallet(walletId) {
    try {
      if (typeof showGlobalLoader === "function") showGlobalLoader();
      const response = await fetch(buildAdminUrl("wallets", walletId), {
        method: "DELETE",
        credentials: "include",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail || "Не удалось удалить кошелёк");
      }
      await refreshTable();
      showSuccess("Кошелёк удалён");
    } catch (error) {
      showError(error);
    } finally {
      if (typeof hideGlobalLoader === "function") hideGlobalLoader();
    }
  }

  function loadWalletBalances() {
    const walletRows = tableBody.querySelectorAll("tr[data-wallet-id]");

    walletRows.forEach((row) => {
      const pubkey = row.dataset.walletPubkey;
      const walletId = row.dataset.walletId;
      if (!pubkey || !walletId) return;

      fetch(buildAdminUrl("wallets", "balance", pubkey))
        .then((res) => res.json())
        .then((data) => {
          const solCell = document.getElementById(`sol-balance-${walletId}`);
          if (solCell) {
            const solValue =
              typeof data.sol === "string" ? data.sol : Number(data.sol ?? 0).toFixed(6);
            solCell.textContent = solValue;
          }

          const balances = {};
          if (Array.isArray(data.tokens)) {
            data.tokens.forEach((token) => {
              balances[token.symbol] = token.amount;
            });
          }

          const tokenSpans = document.querySelectorAll(
            `#token-balances-${walletId} [data-symbol]`
          );
          tokenSpans.forEach((span) => {
            const symbol = span.dataset.symbol;
            const amount = balances[symbol];
            span.textContent = typeof amount === "string" ? amount : "0";
          });
        })
        .catch((err) => {
          console.error(err);
          const solCell = document.getElementById(`sol-balance-${walletId}`);
          if (solCell) {
            solCell.textContent = "Ошибка";
          }
        });
    });
  }

  attachDeleteHandlers();
  loadWalletBalances();

  if (form) {
    form.addEventListener("submit", createWallet);
  }
})();
