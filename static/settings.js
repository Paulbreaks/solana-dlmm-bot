
// Управление настройками админов: смена пароля, создание и удаление через JSON API.
(function () {
    const MIN_PASSWORD_LEN = 8;

    const pageRoot = document.getElementById("settings-page");
    if (!pageRoot) {
        return;
    }

    const currentAdminId = pageRoot.dataset.currentAdminId;
    const passwordForm = document.getElementById("password-form");
    const createForm = document.getElementById("admin-create-form");
    const adminsTableBody = document.getElementById("admins-table-body");

    function formatDateTime(value) {
        if (!value) {
            return "—";
        }
        const dt = new Date(value);
        if (Number.isNaN(dt.getTime())) {
            return "—";
        }
        const pad = (n) => String(n).padStart(2, "0");
        return `${pad(dt.getDate())}.${pad(dt.getMonth() + 1)}.${String(dt.getFullYear()).slice(-2)} ${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
    }

    function toggleButtonState(button, spinner, textEl, isLoading, loadingText, idleText) {
        if (!button) return;
        const spinnerEl = spinner || button.querySelector(".spinner-border");
        const textSpan = textEl || button.querySelector("span");
        button.disabled = !!isLoading;
        if (spinnerEl) {
            spinnerEl.classList.toggle("d-none", !isLoading);
        }
        if (textSpan) {
            textSpan.textContent = isLoading ? loadingText : idleText;
        }
    }

    async function apiFetch(url, { method = "GET", body } = {}) {
        const options = {
            method,
            credentials: "include",
            headers: {
                Accept: "application/json",
            },
        };

        if (body !== undefined) {
            options.headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(body);
        }

        const response = await fetch(url, options);
        let payload = null;
        if (response.status !== 204) {
            const text = await response.text();
            if (text) {
                try {
                    payload = JSON.parse(text);
                } catch (err) {
                    console.warn("Невозможно распарсить ответ", err);
                }
            }
        }

        if (!response.ok) {
            const detail = payload && typeof payload.detail === "string" ? payload.detail : "server_error";
            const error = new Error(detail);
            error.code = detail;
            throw error;
        }

        return payload;
    }

    function getErrorMessage(error) {
        if (!error) return window.resolveErrorMessage ? window.resolveErrorMessage("default") : "Произошла ошибка";
        const code = typeof error === "string" ? error : error.code || error.message;
        if (code && window.resolveErrorMessage) {
            return window.resolveErrorMessage(code);
        }
        if (typeof error === "string") return error;
        if (error instanceof Error) return error.message || "Произошла ошибка";
        return window.resolveErrorMessage ? window.resolveErrorMessage("default") : "Произошла ошибка";
    }

    function reindexAdminRows() {
        if (!adminsTableBody) return;
        const rows = adminsTableBody.querySelectorAll("tr");
        rows.forEach((row, idx) => {
            const firstCell = row.querySelector("td");
            if (firstCell) {
                firstCell.textContent = String(idx + 1);
            }
        });
    }

    function attachDeleteHandler(button) {
        if (!button) return;
        button.addEventListener("click", () => {
            const adminId = button.dataset.adminDelete;
            const adminEmail = button.dataset.adminEmail;
            confirmAdminDeletion(adminId, adminEmail);
        });
    }

    function initDeleteButtons() {
        if (!adminsTableBody) return;
        const buttons = adminsTableBody.querySelectorAll("[data-admin-delete]");
        buttons.forEach(attachDeleteHandler);
    }

    function buildBadge(power) {
        const span = document.createElement("span");
        span.classList.add("badge");
        if (power === "boss") {
            span.classList.add("bg-danger");
        } else if (power === "manager") {
            span.classList.add("bg-primary");
        } else {
            span.classList.add("bg-secondary");
        }
        span.textContent = power;
        return span;
    }

    function createDeleteButton(adminId, email) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "btn btn-sm btn-danger";
        button.dataset.adminDelete = adminId;
        button.dataset.adminEmail = email;
        button.setAttribute("data-bs-toggle", "tooltip");
        button.setAttribute("data-bs-placement", "top");
        button.title = "Удалить";
        button.innerHTML = '<i class="bi bi-trash"></i>';

        if (window.bootstrap && typeof window.bootstrap.Tooltip === "function") {
            window.bootstrap.Tooltip.getOrCreateInstance(button);
        }

        attachDeleteHandler(button);
        return button;
    }

    function appendAdminRow(admin) {
        if (!adminsTableBody) return;
        const row = document.createElement("tr");
        row.dataset.adminRow = String(admin.id);

        const indexCell = document.createElement("td");
        const nameCell = document.createElement("td");
        nameCell.textContent = admin.name || "—";

        const emailCell = document.createElement("td");
        emailCell.classList.add("text-break");
        emailCell.textContent = admin.email;

        const powerCell = document.createElement("td");
        powerCell.appendChild(buildBadge(admin.power));

        const createdCell = document.createElement("td");
        createdCell.textContent = formatDateTime(admin.created_at);

        const loginCell = document.createElement("td");
        loginCell.textContent = formatDateTime(admin.updated_at);

        row.append(indexCell, nameCell, emailCell, powerCell, createdCell, loginCell);

        const actionCell = document.createElement("td");
        if (admin.power !== "boss") {
            actionCell.appendChild(createDeleteButton(admin.id, admin.email));
        } else {
            actionCell.textContent = "—";
        }
        row.appendChild(actionCell);

        adminsTableBody.prepend(row);
        reindexAdminRows();
    }

    function removeAdminRow(adminId) {
        if (!adminsTableBody) return;
        const row = adminsTableBody.querySelector(`[data-admin-row="${adminId}"]`);
        if (row) {
            row.remove();
            reindexAdminRows();
        }
    }

    async function handlePasswordSubmit(event) {
        event.preventDefault();
        if (!currentAdminId) {
            showErrorModal("Не удалось определить пользователя");
            return;
        }

        const form = event.currentTarget;
        const currentPassword = form.current_password.value.trim();
        const newPassword = form.new_password.value.trim();
        const confirmPassword = form.new_password2.value.trim();

        if (!currentPassword) {
            showErrorModal("Введите текущий пароль");
            return;
        }
        if (newPassword.length < MIN_PASSWORD_LEN) {
            showErrorModal("Пароль слишком короткий (мин. 8)");
            return;
        }
        if (newPassword !== confirmPassword) {
            showErrorModal("Новые пароли не совпадают");
            return;
        }

        const submitBtn = form.querySelector('button[type="submit"]');
        const spinner = document.getElementById("pwd-spinner");
        const textSpan = document.getElementById("pwd-submit-text");

        toggleButtonState(submitBtn, spinner, textSpan, true, "Обновляем...", "Обновить");
        if (typeof showGlobalLoader === "function") showGlobalLoader();

        try {
            await apiFetch(buildAdminUrl("admins", currentAdminId, "password"), {
                method: "POST",
                body: {
                    password: newPassword,
                    current_password: currentPassword,
                },
            });
            form.reset();
            const msg = window.resolveSuccessMessage ? window.resolveSuccessMessage("password_changed") : "Пароль успешно изменён";
            showSuccessModal(msg);
        } catch (error) {
            showErrorModal(getErrorMessage(error));
        } finally {
            if (typeof hideGlobalLoader === "function") hideGlobalLoader();
            toggleButtonState(submitBtn, spinner, textSpan, false, "Обновляем...", "Обновить");
        }
    }

    async function handleCreateSubmit(event) {
        event.preventDefault();
        const form = event.currentTarget;
        const name = form.name.value.trim();
        const email = form.email.value.trim();
        const password = form.password.value.trim();
        const power = form.power.value;

        if (!email) {
            showErrorModal("Введите email");
            return;
        }
        if (password.length < MIN_PASSWORD_LEN) {
            showErrorModal("Пароль слишком короткий (мин. 8)");
            return;
        }

        const submitBtn = form.querySelector('button[type="submit"]');
        const spinner = document.getElementById("admin-spinner");
        const textSpan = document.getElementById("admin-submit-text");

        toggleButtonState(submitBtn, spinner, textSpan, true, "Добавляем...", "Добавить");
        if (typeof showGlobalLoader === "function") showGlobalLoader();

        try {
            const admin = await apiFetch(buildAdminUrl("admins"), {
                method: "POST",
                body: {
                    name: name || null,
                    email,
                    password,
                    power,
                },
            });
            form.reset();
            appendAdminRow(admin);
            const msg = window.resolveSuccessMessage ? window.resolveSuccessMessage("admin_created") : "Администратор создан";
            showSuccessModal(msg);
        } catch (error) {
            showErrorModal(getErrorMessage(error));
        } finally {
            if (typeof hideGlobalLoader === "function") hideGlobalLoader();
            toggleButtonState(submitBtn, spinner, textSpan, false, "Добавляем...", "Добавить");
        }
    }

    async function deleteAdmin(adminId) {
        await apiFetch(buildAdminUrl("admins", adminId), { method: "DELETE" });
        removeAdminRow(adminId);
        const msg = window.resolveSuccessMessage ? window.resolveSuccessMessage("admin_deleted") : "Администратор удалён";
        showSuccessModal(msg);
    }

    function confirmAdminDeletion(adminId, email) {
        if (!adminId) return;
        const message = email ? `Удалить администратора ${email}?` : "Удалить администратора?";
        if (typeof showConfirm === "function") {
            showConfirm({
                message,
                onConfirm: () => deleteAdmin(adminId),
            });
        } else if (window.confirm(message)) {
            deleteAdmin(adminId).catch((error) => {
                showErrorModal(getErrorMessage(error));
            });
        }
    }

    if (passwordForm) {
        passwordForm.addEventListener("submit", handlePasswordSubmit);
    }

    if (createForm) {
        createForm.addEventListener("submit", handleCreateSubmit);
    }

    initDeleteButtons();
})();
