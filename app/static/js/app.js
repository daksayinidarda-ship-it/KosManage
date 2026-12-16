document.querySelectorAll("[data-width]").forEach((node) => {
  const width = Number(node.dataset.width);
  if (!Number.isNaN(width)) {
    node.style.width = `${Math.max(0, Math.min(width, 100))}%`;
  }
});

const shell = document.querySelector(".app-shell");
const toggle = document.querySelector("[data-nav-toggle]");
const backdrop = document.querySelector(".nav-backdrop");

if (toggle && shell) {
  toggle.addEventListener("click", () => shell.classList.toggle("nav-open"));
}
if (backdrop && shell) {
  backdrop.addEventListener("click", () => shell.classList.remove("nav-open"));
}

window.setTimeout(() => {
  document.querySelectorAll(".alert-success").forEach((node) => node.remove());
}, 5000);

const modal = document.getElementById("confirm-modal");
const confirmText = document.getElementById("confirm-text");
const confirmOk = document.getElementById("confirm-ok");
const confirmCancel = document.getElementById("confirm-cancel");
let pendingForm = null;

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (form.dataset.confirmed === "1") {
      return;
    }
    event.preventDefault();
    pendingForm = form;
    confirmText.textContent = form.dataset.confirm;
    modal.hidden = false;
  });
});

if (confirmCancel && modal) {
  confirmCancel.addEventListener("click", () => {
    modal.hidden = true;
    pendingForm = null;
  });
}

if (confirmOk) {
  confirmOk.addEventListener("click", () => {
    if (!pendingForm) {
      return;
    }
    pendingForm.dataset.confirmed = "1";
    modal.hidden = true;
    pendingForm.submit();
  });
}

const rentNode = document.getElementById("rent-map");
const tenantSelect = document.getElementById("tenant_id");
const amountInput = document.getElementById("payment-amount");

if (rentNode && tenantSelect && amountInput) {
  const rentMap = JSON.parse(rentNode.textContent || "{}");
  const applyRent = () => {
    const rent = rentMap[tenantSelect.value];
    if (rent) {
      amountInput.value = rent;
    }
  };
  tenantSelect.addEventListener("change", applyRent);
  if (!amountInput.value) {
    applyRent();
  }
}
