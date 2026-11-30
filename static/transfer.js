document.addEventListener("DOMContentLoaded", () => {
  let currentToken = {};
  let parsedReserve = Number(window.exchangeData?.min_sol_left);
  if (!Number.isFinite(parsedReserve) || parsedReserve <= 0) {
    const exchangeDataElement = document.getElementById("exchange-data");
    if (exchangeDataElement) {
      try {
        const parsed = JSON.parse(exchangeDataElement.textContent || "{}");
        parsedReserve = Number(parsed?.min_sol_left);
      } catch (err) {
        console.warn("[transfer.js] Не удалось прочитать min_sol_left", err);
      }
    }
  }
  const GAS_RESERVE_SOL =
    Number.isFinite(parsedReserve) && parsedReserve > 0 ? parsedReserve : 0.01;

  // Открытие модалки
  window.openTransferModal = function (btn) {
    if (!btn) return;

    const symbol = btn.dataset.symbol;
    const amount = parseFloat(btn.dataset.amount);
    const mint = btn.dataset.mint;
    const native = btn.dataset.native === "true";
    const walletPubkey = document.getElementById("wallet-pubkey")?.value;

    currentToken = { symbol, amount, mint, native, walletPubkey };

    document.getElementById("modal-symbol").textContent = symbol;
    document.getElementById("modal-symbol-inline").textContent = symbol;
    const balanceEl = document.getElementById("modal-balance");
    balanceEl.textContent = amount.toFixed(6);
    balanceEl.dataset.value = amount.toString();
    document.getElementById("transfer-amount").value = "";
    const adminWalletSelect = document.getElementById("admin-wallets-select");
    if (adminWalletSelect && adminWalletSelect.options.length > 0) {
      adminWalletSelect.selectedIndex = 0;
    }

    const modal = new bootstrap.Modal(document.getElementById("transferModal"));
    modal.show();
  };

  const balanceEl = document.getElementById("modal-balance");
  if (balanceEl) {
    balanceEl.addEventListener("click", () => {
      if (!currentToken || typeof currentToken.amount !== "number") {
        return;
      }
      let amount = currentToken.amount;
      if (currentToken.native) {
        amount = Math.max(amount - GAS_RESERVE_SOL, 0);
      }
      const amountInput = document.getElementById("transfer-amount");
      if (amountInput) {
        amountInput.value = amount.toFixed(6);
      }
    });
  }

  // Обработчик нажатия на кнопку "Подтвердить"
  const submitBtn = document.getElementById("transfer-submit");
  if (!submitBtn) {
    console.warn("[transfer.js] Кнопка #transfer-submit не найдена в DOM.");
    return;
  }

  submitBtn.addEventListener("click", () => {
    const modalEl = document.getElementById("transferModal");
    const modal = bootstrap.Modal.getInstance(modalEl);

    const amountEl = document.getElementById("transfer-amount");
    const recipientEl = document.getElementById("admin-wallets-select");
    const amountErrorEl = document.getElementById("amount-error");
    const recipientErrorEl = document.getElementById("recipient-error");

    if (!amountEl || !recipientEl || !amountErrorEl || !recipientErrorEl) {
      showErrorModal("Ошибка: элементы формы отсутствуют.");
      return;
    }

    // Очистка ошибок
    amountErrorEl.classList.add("d-none");
    recipientErrorEl.classList.add("d-none");
    amountEl.classList.remove("is-invalid");
    recipientEl.classList.remove("is-invalid");

    const amountRaw = amountEl.value.replace(",", ".").trim();
    const amount = parseFloat(amountRaw);
    const adminWalletSelect = document.getElementById("admin-wallets-select");
    const recipient = adminWalletSelect
      ? adminWalletSelect.value.trim()
      : recipientEl.value.trim();

    // Проверка суммы и адреса
    const isAmountValid = !isNaN(amount) && amount > 0;
    const isRecipientValid = /^([1-9A-HJ-NP-Za-km-z]{32,44})$/.test(recipient);

    // Показываем ошибки
    if (!isAmountValid) {
      amountErrorEl.classList.remove("d-none");
      amountEl.classList.add("is-invalid");
    }

    if (!isRecipientValid) {
      recipientErrorEl.classList.remove("d-none");
      recipientEl.classList.add("is-invalid");
    }

    // Если есть ошибки — прерываем
    if (!isAmountValid || !isRecipientValid) {
      return;
    }

    const formData = new FormData();
    formData.append("wallet_pubkey", currentToken.walletPubkey);
    formData.append("token_mint", currentToken.mint);
    formData.append("amount", amount);
    formData.append("recipient_pubkey", recipient);
    formData.append("native_sol", currentToken.native);

    if (modal) modal.hide();
    showGlobalLoader("Отправка транзакции...");

    fetch(buildAdminUrl("wallets", "transfer"), {
      method: "POST",
      body: formData,
    })
      .then((res) => res.json())
      .then((data) => {
        hideGlobalLoader();
        if (data.success) {
          showSuccessModal(`Токены успешно переведены!`);
          setTimeout(() => location.reload(), 3000);
        } else {
          showErrorModal(data.error || "Неизвестная ошибка");
        }
      })
      .catch((err) => {
        hideGlobalLoader();
        showErrorModal("Ошибка: " + err.message);
      });
  });
});
