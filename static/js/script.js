/* EVERLOOM Interactive UI Helpers */

document.addEventListener("DOMContentLoaded", () => {
  // Auto-dismiss flash alerts gently after 6 seconds
  const alerts = document.querySelectorAll(".alert.auto-dismiss");
  alerts.forEach((alertEl) => {
    setTimeout(() => {
      if (window.bootstrap && window.bootstrap.Alert) {
        const bsAlert = window.bootstrap.Alert.getOrCreateInstance(alertEl);
        bsAlert.close();
      } else {
        alertEl.remove();
      }
    }, 6000);
  });

  // Registration role switcher (Customer vs Artisan)
  const roleButtons = document.querySelectorAll("[data-role-choice]");
  const roleInput = document.getElementById("registerRoleInput");
  const customerFields = document.getElementById("customerFields");
  const artisanFields = document.getElementById("artisanFields");

  function setRegistrationRole(role) {
    if (!roleInput || !customerFields || !artisanFields) return;
    roleInput.value = role;

    roleButtons.forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-role-choice") === role);
    });

    const isArtisan = role === "artisan";
    customerFields.classList.toggle("d-none", isArtisan);
    artisanFields.classList.toggle("d-none", !isArtisan);

    customerFields.querySelectorAll("[data-req-customer]").forEach((el) => {
      el.required = !isArtisan;
    });
    artisanFields.querySelectorAll("[data-req-artisan]").forEach((el) => {
      el.required = isArtisan;
    });
  }

  if (roleButtons.length > 0 && roleInput) {
    setRegistrationRole(roleInput.value || "customer");
    roleButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        setRegistrationRole(btn.getAttribute("data-role-choice"));
      });
    });
  }

  // Client-side password match validation on registration
  const registerForm = document.getElementById("registerForm");
  if (registerForm) {
    registerForm.addEventListener("submit", (e) => {
      const pw = document.getElementById("regPassword");
      const confirmPw = document.getElementById("regConfirmPassword");
      if (pw && confirmPw && pw.value !== confirmPw.value) {
        e.preventDefault();
        confirmPw.setCustomValidity("Passwords do not match.");
        confirmPw.reportValidity();
      } else if (confirmPw) {
        confirmPw.setCustomValidity("");
      }
    });
  }

  // Product detail quantity stepper buttons
  document.querySelectorAll(".qty-stepper").forEach((wrapper) => {
    const input = wrapper.querySelector("input[type='number']");
    const decBtn = wrapper.querySelector("[data-qty-dec]");
    const incBtn = wrapper.querySelector("[data-qty-inc]");
    if (!input) return;

    const min = parseInt(input.min || "1", 10);
    const max = parseInt(input.max || "99", 10);

    if (decBtn) {
      decBtn.addEventListener("click", () => {
        const val = parseInt(input.value || "1", 10);
        if (val > min) input.value = val - 1;
      });
    }
    if (incBtn) {
      incBtn.addEventListener("click", () => {
        const val = parseInt(input.value || "1", 10);
        if (val < max) input.value = val + 1;
      });
    }
  });

  // Live image upload preview helper
  document.querySelectorAll("input[type='file'][data-preview-target]").forEach((fileInput) => {
    fileInput.addEventListener("change", () => {
      const targetId = fileInput.getAttribute("data-preview-target");
      const previewEl = document.getElementById(targetId);
      const file = fileInput.files && fileInput.files[0];
      if (!previewEl || !file) return;
      if (file.size > 4 * 1024 * 1024) {
        alert("Please select an image smaller than 4 MB.");
        fileInput.value = "";
        return;
      }
      const reader = new FileReader();
      reader.onload = (ev) => {
        previewEl.src = ev.target.result;
        previewEl.classList.remove("d-none");
      };
      reader.readAsDataURL(file);
    });
  });

  // Populate Artisan Edit Product Modal
  const editProductModal = document.getElementById("editProductModal");
  if (editProductModal) {
    editProductModal.addEventListener("show.bs.modal", (event) => {
      const trigger = event.relatedTarget;
      if (!trigger) return;

      const form = document.getElementById("editProductForm");
      form.action = trigger.getAttribute("data-action");
      document.getElementById("editProductName").value = trigger.getAttribute("data-name") || "";
      document.getElementById("editProductCategory").value = trigger.getAttribute("data-category") || "";
      document.getElementById("editProductPrice").value = trigger.getAttribute("data-price") || "";
      document.getElementById("editProductStock").value = trigger.getAttribute("data-stock") || "";
      document.getElementById("editProductDescription").value = trigger.getAttribute("data-description") || "";
    });
  }
});
