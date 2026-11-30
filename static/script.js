// - Тултипы Bootstrap
// - Копирование текста с подсказкой
// - Глобальный лоадер (показ/скрытие)
// - Универсальные модалки: ошибка, успех
// - Показ сообщений по ?error=&?success= из /static/messages.json
// - Универсальная модалка подтверждения (data-confirm на кнопке)
// - Перехват submit формы подтверждения, скрытие модалки → показ лоадера → submit
// -----------------------------------------------------------------------------

const adminRootRaw =
  (document.body && document.body.dataset && document.body.dataset.adminRoot) || "/";
const ADMIN_ROOT =
  adminRootRaw === "/"
    ? "/"
    : `/${adminRootRaw.replace(/^\/+|\/+$/g, "")}` || "/";

function buildAdminUrl(...segments) {
  const cleaned = segments
    .filter((segment) => segment !== undefined && segment !== null && segment !== "")
    .map((segment) => String(segment).replace(/^\/+|\/+$/g, ""));

  if (ADMIN_ROOT === "/") {
    if (cleaned.length === 0) {
      return "/";
    }
    return `/${cleaned.join("/")}`;
  }

  const base = ADMIN_ROOT.replace(/^\/+/, "");
  const parts = [base, ...cleaned];
  return `/${parts.filter(Boolean).join("/")}`;
}

window.ADMIN_ROOT = ADMIN_ROOT;
window.buildAdminUrl = buildAdminUrl;

const csrfToken = document.querySelector("meta[name='csrf-token']")?.content || "";

function addCsrfToken(form) {
  if (!csrfToken || !form || form.method.toLowerCase() === "get") return;
  let input = form.querySelector("input[name='csrf_token']");
  if (!input) {
    input = document.createElement("input");
    input.type = "hidden";
    input.name = "csrf_token";
    form.appendChild(input);
  }
  input.value = csrfToken;
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("form").forEach(addCsrfToken);
});

document.addEventListener("submit", (event) => addCsrfToken(event.target), true);

const nativeFetch = window.fetch.bind(window);
window.fetch = (input, init = {}) => {
  const method = (init.method || "GET").toUpperCase();
  if (csrfToken && !["GET", "HEAD", "OPTIONS"].includes(method)) {
    const headers = new Headers(init.headers || {});
    headers.set("X-CSRF-Token", csrfToken);
    return nativeFetch(input, { ...init, headers });
  }
  return nativeFetch(input, init);
};

let confirmCallback = null;

// Инициализация всех Bootstrap тултипов

function initTooltips(root = document) {
  const target = root && typeof root.querySelectorAll === "function" ? root : document;
  if (!window.bootstrap || !window.bootstrap.Tooltip) {
    return;
  }
  const tooltipTriggerList = target.querySelectorAll('[data-bs-toggle="tooltip"]');
  tooltipTriggerList.forEach((el) => {
    window.bootstrap.Tooltip.getOrCreateInstance(el);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initTooltips();
});

window.refreshTooltips = initTooltips;

document.addEventListener("DOMContentLoaded", () => {
  const forms = document.querySelectorAll("form[data-global-loader]");
  forms.forEach((form) => {
    form.addEventListener("submit", () => {
      showGlobalLoader();
      const submitButtons = form.querySelectorAll("button[type='submit']");
      submitButtons.forEach((btn) => {
        btn.setAttribute("disabled", "disabled");
      });
    });
  });
});

// Копировать текст в буфер обмена (и показать всплывающую подсказку)
function copyLink(el) {
  navigator.clipboard
    .writeText(el.innerText)
    .then(() => {
      // Меняем title
      el.setAttribute("data-bs-original-title", "Скопировано!");

      // Создаём тултип, если его ещё нет
      let tooltip = bootstrap.Tooltip.getInstance(el);
      if (!tooltip) {
        tooltip = new bootstrap.Tooltip(el);
      }

      tooltip.show();

      // Через 1.5 сек — скрываем и восстанавливаем исходный title
      setTimeout(() => {
        const tip = bootstrap.Tooltip.getInstance(el);
        if (tip) tip.hide();
        el.setAttribute("data-bs-original-title", "Скопировать");
      }, 1500);
    })
    .catch((err) => {
      console.error("Ошибка копирования:", err);
    });
}

// Показать глобальный лоадер
function showGlobalLoader() {
  const loader = document.getElementById("global-loader");
  if (loader) loader.classList.remove("d-none");
}
// Скрыть глобальный лоадер
function hideGlobalLoader() {
  const loader = document.getElementById("global-loader");
  if (loader) loader.classList.add("d-none");
}

// Модалка ошибки
function showErrorModal(message) {
  const modalBody = document.getElementById("errorMessages");
  const modalElement = document.getElementById("errorModal");

  if (modalBody && modalElement) {
    modalBody.textContent = message;
    const modal = new bootstrap.Modal(modalElement);
    modal.show();
  }
}

// Модалка успеха
function showSuccessModal(message) {
  const modalBody = document.getElementById("successMessage");
  const modalElement = document.getElementById("successModal");

  if (modalBody && modalElement) {
    modalBody.textContent = message;
    const modal = new bootstrap.Modal(modalElement);
    modal.show();
  }
}

// Получаем параметры из URL
const params = new URLSearchParams(window.location.search);

// Загружаем словарь сообщений и при наличии ключей показываем модалки
fetch("/static/messages.json")
  .then((res) => res.json())
  .then((messages) => {
    const errorMessages = messages.errorMessages || {};
    const successMessages = messages.successMessages || {};

    window.APP_MESSAGES = messages;
    window.resolveErrorMessage = function resolveErrorMessage(key, fallback) {
      if (!key) {
        return fallback || errorMessages.default || "Произошла ошибка";
      }
      return errorMessages[key] || fallback || errorMessages.default || "Произошла ошибка";
    };
    window.resolveSuccessMessage = function resolveSuccessMessage(key, fallback) {
      if (!key) {
        return fallback || successMessages.default || "Выполнено успешно";
      }
      return successMessages[key] || fallback || successMessages.default || "Выполнено успешно";
    };

    if (params.has("error")) {
      const key = decodeURIComponent(params.get("error"));
      const message = window.resolveErrorMessage ? window.resolveErrorMessage(key) : errorMessages[key] || errorMessages["default"];
      showErrorModal(message);
    }

    if (params.has("success")) {
      const key = decodeURIComponent(params.get("success"));
      const message = window.resolveSuccessMessage ? window.resolveSuccessMessage(key) : successMessages[key] || successMessages["default"];
      showSuccessModal(message);
    }
  })
  .catch((err) => {
    console.warn("Не удалось загрузить messages.json:", err);
  });

// Глобальный делегат: ловим клики по любым кнопкам с data-confirm (красивое подтверждение)
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-confirm]");
  if (!btn) return;

  e.preventDefault();

  let spec;
  try {
    spec = JSON.parse(btn.getAttribute("data-confirm"));
  } catch (err) {
    console.warn("data-confirm is not valid JSON", err);
    return;
  }

  showConfirm(spec);
});

// Универсальный открыватель модалки подтверждения (удаление/включение/выключение и т.п.)
// Пример spec:
// {
//   "action": buildAdminUrl("sessions", "close"),
//   "method": "POST",
//   "fields": { "session_id": "123456789" },
//   "message": "Остановить сессию 123456789?"
// }
function showConfirm({ action, method = "POST", fields = {}, message, onConfirm }) {
  const form = document.getElementById("deleteForm");
  const msg = document.getElementById("deleteModalMessage");
  const box = form ? form.querySelector("[data-hidden-fields]") : null;

  if (!form || !msg || !box) {
    console.warn("Confirm modal elements missing");
    return;
  }

  const hasCallback = typeof onConfirm === "function";
  confirmCallback = hasCallback ? onConfirm : null;
  form.dataset.confirmMode = hasCallback ? "callback" : "form";

  if (hasCallback) {
    form.action = "#";
    form.method = "POST";
  } else {
    form.action = action || "#";
    form.method = String(method || "POST").toUpperCase();
  }

  box.innerHTML = "";
  Object.entries(fields || {}).forEach(([name, value]) => {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value == null ? "" : String(value);
    box.appendChild(input);
  });

  msg.textContent = message || "Подтвердить действие?";
  bootstrap.Modal.getOrCreateInstance(document.getElementById("deleteModal")).show();
}

// -----------------------------------------------------------------------------
// ВАЖНО: Перехват сабмита формы подтверждения в модалке.
// Цель: сначала закрыть модалку (убрать backdrop), затем показать прелоадер,
//       и только после этого отправить форму (браузер выполнит 303 → редирект).
// -----------------------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
  const deleteFormEl = document.getElementById("deleteForm");
  const deleteModalEl = document.getElementById("deleteModal");
  const deleteModal = deleteModalEl
    ? bootstrap.Modal.getOrCreateInstance(deleteModalEl)
    : null;

  if (deleteFormEl && deleteModalEl && deleteModal) {
    deleteFormEl.addEventListener("submit", (e) => {
      e.preventDefault();

      const useCallback =
        deleteFormEl.dataset.confirmMode === "callback" &&
        typeof confirmCallback === "function";
      const callback = useCallback ? confirmCallback : null;

      const once = () => {
        deleteModalEl.removeEventListener("hidden.bs.modal", once);
        if (typeof showGlobalLoader === "function") showGlobalLoader();

        if (useCallback && callback) {
          Promise.resolve()
            .then(() => callback())
            .catch((err) => {
              console.error("Confirm callback error", err);
              if (typeof showErrorModal === "function") {
                const message =
                  err instanceof Error && err.message ? err.message : "Произошла ошибка";
                showErrorModal(message);
              }
            })
            .finally(() => {
              confirmCallback = null;
              deleteFormEl.dataset.confirmMode = "";
              if (typeof hideGlobalLoader === "function") hideGlobalLoader();
            });
        } else {
          confirmCallback = null;
          deleteFormEl.dataset.confirmMode = "";
          deleteFormEl.submit();
        }
      };

      deleteModalEl.addEventListener("hidden.bs.modal", once);
      deleteModal.hide();
    });
  }
});

// Универсальное удаление (админ / пул)
function showDeleteModal(kind, id, message) {
  if (kind === "session") {
    showConfirm({
      action: buildAdminUrl("sessions", "close"),
      method: "POST",
      fields: { session_id: id },
      message,
    });
    return;
  }

  const routes = {
    admin: buildAdminUrl("settings", "admins", id, "delete"),
    pool: buildAdminUrl("pools", id, "delete"),
  };

  const action = routes[kind];
  if (!action) {
    console.warn("Unknown delete kind:", kind);
    return showErrorModal("Неверное действие");
  }
  showConfirm({ action, method: "POST", fields: {}, message });
}

// -----------------------------------------------------------------------------
// Примечание по UI:
// - Убедитесь, что лоадер (элемент с id="global-loader") находится вне .modal,
//   и имеет достаточно большой z-index (выше 1055) — например, 2000.
// - Скрипт должен быть подключён ПОСЛЕ Bootstrap JS, чтобы события работали корректно.
// -----------------------------------------------------------------------------
