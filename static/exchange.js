const exchangeDataElement = document.getElementById("exchange-data");
let exchangeData = {};

if (exchangeDataElement) {
  try {
    exchangeData = JSON.parse(exchangeDataElement.textContent || "{}") || {};
  } catch (err) {
    console.error("[EXCHANGE] Не удалось разобрать exchange-data", err);
  }
}

const walletData = exchangeData.wallet || {};
const solData = exchangeData.sol || {};
const tokens = Array.isArray(exchangeData.tokens) ? exchangeData.tokens : [];

const SOL_DISPLAY_DECIMALS = 4;
const SOL_RAW_DECIMALS = 9;
const DEFAULT_MIN_SOL = 0.01;
const parsedMinSol = Number(exchangeData.min_sol_left);
const SOL_MIN_RESERVE =
  Number.isFinite(parsedMinSol) && parsedMinSol > 0
    ? parsedMinSol
    : DEFAULT_MIN_SOL;
window.exchangeData = exchangeData;
const MIN_SOL_LABEL = (() => {
  const value = SOL_MIN_RESERVE;
  if (!Number.isFinite(value)) return DEFAULT_MIN_SOL.toFixed(3);
  const text = value.toFixed(3);
  return text.replace(/0+$/u, "").replace(/\.$/u, "");
})();
document.querySelectorAll(".min-sol-left").forEach((node) => {
  if (node) {
    node.textContent = MIN_SOL_LABEL || DEFAULT_MIN_SOL.toFixed(3);
  }
});

function truncateAmount(value, decimals) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric) || numeric <= 0) {
    return 0;
  }
  const factor = 10 ** Math.max(decimals, 0);
  return Math.floor(numeric * factor) / factor;
}

function formatNumber(value, digits = 6) {
  const num = Number.isFinite(value) ? Number(value) : 0;
  return num.toFixed(digits);
}

function fillInputValue(input, value, decimals = 6) {
  if (!input) return;
  const truncated = truncateAmount(value, decimals);
  input.value = truncated > 0 ? truncated.toFixed(decimals) : "";
}

function closeActiveElement() {
  if (document.activeElement instanceof HTMLElement) {
    document.activeElement.blur();
  }
}

function handleOperationResponse(promise, modalInstance) {
  showGlobalLoader();
  promise
    .then((response) => {
      hideGlobalLoader();
      if (!response.success) {
        showErrorModal(response.error || "Операция не выполнена");
        return;
      }
      showSuccessModal("Операция успешно выполнена, обновляем данные...");
      setTimeout(() => window.location.reload(), 5000);
    })
    .catch((error) => {
      hideGlobalLoader();
      console.error("[EXCHANGE] Ошибка операции:", error);
      showErrorModal("Ошибка выполнения операции");
    })
    .finally(() => {
      if (modalInstance) {
        modalInstance.hide();
      }
    });
}

function performSwap(payload, modalInstance) {
  const url = buildAdminUrl("exchange", "swap");
  closeActiveElement();
  const request = fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      wallet_pubkey: walletData.pubkey,
      token_mint_give: payload.token_mint_give,
      token_mint_get: payload.token_mint_get,
      amount: String(payload.amount),
      decimals: payload.decimals,
      slippage_prc: payload.slippage_prc,
      priority_fee_lamports: payload.priority_fee_lamports,
    }),
  }).then((res) => {
    if (!res.ok) {
      return res
        .json()
        .catch(() => ({ success: false, error: res.statusText }));
    }
    return res.json();
  });

  handleOperationResponse(request, modalInstance);
}

function openSolSwapModal(button) {
  const modalEl = document.getElementById("swapSolModal");
  if (!modalEl) return;

  const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
  const availableEl = document.getElementById("swapSolAvailable");
  const amountInput = document.getElementById("swapSolAmount");
  const amountError = document.getElementById("swapSolAmountError");
  const tokenSelect = document.getElementById("swapSolToken");
  const tokenError = document.getElementById("swapSolTokenError");

  const solBalance = Number(button?.dataset.amount || solData.balance || 0);
  const availableRaw = Math.max(solBalance - SOL_MIN_RESERVE, 0);
  const available = truncateAmount(availableRaw, SOL_DISPLAY_DECIMALS);

  if (availableEl) {
    availableEl.textContent = formatNumber(available, SOL_DISPLAY_DECIMALS);
    availableEl.dataset.value = String(available);
    availableEl.onclick = () =>
      fillInputValue(amountInput, available, SOL_DISPLAY_DECIMALS);
  }

  if (amountInput) {
    amountInput.value = "";
    amountInput.dataset.max = String(available);
  }

  amountError.classList.add("d-none");
  tokenError.classList.add("d-none");

  while (tokenSelect.firstChild) {
    tokenSelect.removeChild(tokenSelect.firstChild);
  }

  const optionPlaceholder = document.createElement("option");
  optionPlaceholder.value = "";
  optionPlaceholder.textContent = "Выберите токен";
  optionPlaceholder.disabled = true;
  optionPlaceholder.selected = true;
  tokenSelect.appendChild(optionPlaceholder);

  let optionsCount = 0;
  tokens.forEach((token) => {
    if (!token || !token.mint) return;
    const option = document.createElement("option");
    option.value = token.mint;
    option.textContent = `${token.symbol} (${formatNumber(token.amount, Math.max(token.decimals || 0, 2))})`;
    option.dataset.decimals = token.decimals ?? 0;
    tokenSelect.appendChild(option);
    optionsCount += 1;
  });

  tokenSelect.disabled = optionsCount === 0;
  if (optionsCount === 0) {
    optionPlaceholder.textContent = "Нет доступных токенов";
  }

  const swapSolForm = document.getElementById("swap-sol-form");
  if (!swapSolForm) return;

  swapSolForm.onsubmit = (event) => {
    event.preventDefault();
    const rawValue = amountInput.value.replace(",", ".").trim();
    const amount = Number(rawValue);

    if (!rawValue || Number.isNaN(amount) || amount <= 0) {
      amountError.textContent = "Введите корректную сумму";
      amountError.classList.remove("d-none");
      return;
    }

    const maxAllowed = Number(
      amountInput.dataset.max || availableEl?.dataset.value || 0,
    );
    if (amount > maxAllowed) {
      amountError.textContent = `Доступно для обмена: ${formatNumber(maxAllowed, SOL_DISPLAY_DECIMALS)} SOL`;
      amountError.classList.remove("d-none");
      return;
    }

    if (tokenSelect.disabled || !tokenSelect.value) {
      tokenError.textContent = "Выберите токен";
      tokenError.classList.remove("d-none");
      return;
    }

    amountError.classList.add("d-none");
    tokenError.classList.add("d-none");

    const truncated = truncateAmount(amount, SOL_DISPLAY_DECIMALS);
    amountInput.value = truncated.toFixed(SOL_DISPLAY_DECIMALS);

    performSwap(
      {
        token_mint_give: solData.mint,
        token_mint_get: tokenSelect.value,
        amount: truncated,
        decimals: SOL_RAW_DECIMALS,
      },
      modal,
    );
  };

  modal.show();
}

function openTokenSwapModal(button) {
  const modalEl = document.getElementById("swapTokenModal");
  if (!modalEl || !button) return;

  const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
  const symbol = button.dataset.symbol || "";
  const mint = button.dataset.mint || "";
  const amount = Number(button.dataset.amount || 0);
  const decimalsRaw = Number(button.dataset.decimals || 0);
  const tokenDecimals =
    Number.isFinite(decimalsRaw) && decimalsRaw >= 0 ? decimalsRaw : 0;
  const displayDecimals = Math.max(tokenDecimals, 2);

  if (!mint) {
    showErrorModal("Не удалось определить токен для обмена");
    return;
  }

  const totalEl = document.getElementById("swapTokenTotal");
  const inlineSymbolEl = document.getElementById("swapTokenInline");
  const symbolEl = document.getElementById("swapTokenSymbol");
  const amountInput = document.getElementById("swapTokenAmount");
  const amountError = document.getElementById("swapTokenAmountError");
  const hintEl = document.getElementById("swapTokenHint");

  symbolEl.textContent = symbol;
  inlineSymbolEl.textContent = symbol;
  totalEl.textContent = formatNumber(amount, displayDecimals);
  totalEl.dataset.value = String(amount);
  amountError.classList.add("d-none");

  amountInput.readOnly = false;
  amountInput.value = "";

  totalEl.onclick = () =>
    fillInputValue(amountInput, amount, Math.max(tokenDecimals, 2));

  if (hintEl) {
    hintEl.textContent = "Вся сумма будет обменена на SOL.";
  }

  const swapTokenForm = document.getElementById("swap-token-form");
  if (!swapTokenForm) return;

  swapTokenForm.onsubmit = (event) => {
    event.preventDefault();
    const rawValue = amountInput.value.replace(",", ".").trim();
    const value = Number(rawValue);

    if (!rawValue || Number.isNaN(value) || value <= 0) {
      amountError.textContent = "Введите корректную сумму";
      amountError.classList.remove("d-none");
      return;
    }

    if (value > amount) {
      amountError.textContent = `Максимум для обмена: ${formatNumber(amount, displayDecimals)} ${symbol}`;
      amountError.classList.remove("d-none");
      return;
    }

    amountError.classList.add("d-none");

    const truncated = truncateAmount(value, tokenDecimals);
    amountInput.value = truncated.toFixed(Math.max(tokenDecimals, 2));

    performSwap(
      {
        token_mint_give: mint,
        token_mint_get: solData.mint,
        amount: truncated,
        decimals: tokenDecimals,
      },
      modal,
    );
  };

  modal.show();
}

window.openSolSwapModal = openSolSwapModal;
window.openTokenSwapModal = openTokenSwapModal;
