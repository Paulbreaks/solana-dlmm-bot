// для автообновления таблицы пулов (BinId и Price)
setInterval(() => {
  const poolTable = document.querySelector("#pools-table-body");
  if (!poolTable) return;
  fetch(buildAdminUrl("pools", "fragment"))
    .then((r) => r.text())
    .then((html) => {
      poolTable.innerHTML = html;
      initTooltips();
    })
    .catch((err) => console.warn("Ошибка обновления таблицы пулов:", err));
}, 5000);

document.addEventListener("DOMContentLoaded", initTooltips);

// Предупреждение об удалении пула
function showDeletePoolModal(poolId, message) {
  const form = document.getElementById("deleteForm");
  const modalMessage = document.getElementById("deleteModalMessage");

  form.action = buildAdminUrl("pools", poolId, "delete");
  modalMessage.textContent = message;

  const deleteModal = new bootstrap.Modal(
    document.getElementById("deleteModal")
  );
  deleteModal.show();
}

// для показа спиннера при нажатии кнопки "Добавить Пул"
document.addEventListener("DOMContentLoaded", function () {
  const form = document.getElementById("pool-form");
  const button = document.getElementById("submit-btn");
  const spinner = document.getElementById("form-spinner");
  const text = document.getElementById("submit-text");

  if (form) {
    form.addEventListener("submit", function () {
      // Быстрая проверка: не отправлять, если поле пустое или невалидное
      if (!form.checkValidity()) {
        form.classList.add("was-validated");
        return;
      }

      // Показать спиннер и заблокировать кнопку
      spinner.classList.remove("d-none");
      text.textContent = "Добавление...";
      button.disabled = true;
    });
  }
});
