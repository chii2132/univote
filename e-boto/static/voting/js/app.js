const sidebarStateKey = "eboto-sidebar-collapsed";
const sidebarScrollKey = "eboto-sidebar-scroll-top";
if (window.innerWidth > 768 && localStorage.getItem(sidebarStateKey) === "true") {
  document.body.classList.add("collapsed");
  document.body.classList.add("sidebar-restoring");
}

document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.getElementById("sidebar");
  const savedSidebarScrollTop = sessionStorage.getItem(sidebarScrollKey);
  sessionStorage.removeItem(sidebarScrollKey);
  if (sidebar && savedSidebarScrollTop !== null) {
    const scrollTop = Number(savedSidebarScrollTop);
    if (Number.isFinite(scrollTop) && scrollTop >= 0) {
      sidebar.scrollTop = scrollTop;
      document.body.classList.remove("sidebar-restoring");
    } else {
      document.body.classList.remove("sidebar-restoring");
    }
  } else {
    document.body.classList.remove("sidebar-restoring");
  }

  const bulkStatusForm = document.getElementById("bulk-status-form");
  if (bulkStatusForm) {
    const voterCheckboxes = [
      ...document.querySelectorAll('input[name="voter_ids"][form="bulk-status-form"]'),
    ];
    const selectedCount = bulkStatusForm.querySelector("[data-bulk-selected-count]");
    const submitButton = bulkStatusForm.querySelector('button[type="submit"]');
    const updateSelection = () => {
      const count = voterCheckboxes.filter((checkbox) => checkbox.checked).length;
      if (selectedCount) {
        selectedCount.textContent = `${count} selected`;
        selectedCount.classList.toggle("has-selection", count > 0);
      }
      if (submitButton) submitButton.disabled = count === 0;
    };
    voterCheckboxes.forEach((checkbox) => checkbox.addEventListener("change", updateSelection));
    updateSelection();
  }

  document.querySelectorAll(".nav").forEach((nav) => {
    const indicator = nav.querySelector(".nav-glass-indicator");
    const links = [...nav.querySelectorAll("a")];
    if (!indicator || !links.length) return;

    const setIndicatorPosition = (item, event) => {
      const navBounds = nav.getBoundingClientRect();
      const itemBounds = item.getBoundingClientRect();
      nav.style.setProperty("--glass-x", `${itemBounds.left - navBounds.left}px`);
      nav.style.setProperty("--glass-y", `${itemBounds.top - navBounds.top}px`);
      nav.style.setProperty("--glass-height", `${itemBounds.height}px`);
      if (event) {
        nav.style.setProperty(
          "--shine-x",
          `${((event.clientX - itemBounds.left) / itemBounds.width) * 100}%`
        );
        nav.style.setProperty(
          "--shine-y",
          `${((event.clientY - itemBounds.top) / itemBounds.height) * 100}%`
        );
      }
    };

    const moveIndicator = (item, event) => {
      setIndicatorPosition(item, event);
      nav.classList.add("has-glass");
    };

    const activeLink = () => links.find((item) => item.classList.contains("active"));
    const active = activeLink();
    if (active) {
      nav.classList.add("nav-initializing");
      moveIndicator(active);
      requestAnimationFrame(() => {
        nav.classList.remove("nav-initializing");
      });
    }

    links.forEach((item) => {
      item.addEventListener("pointerenter", (event) => moveIndicator(item, event));
      item.addEventListener("pointermove", (event) => moveIndicator(item, event));
      item.addEventListener("focus", () => moveIndicator(item));
    });

    nav.addEventListener("pointerleave", () => {
      const currentActive = activeLink();
      if (currentActive) {
        moveIndicator(currentActive);
      } else {
        nav.classList.remove("has-glass");
      }
    });
  });

  sidebar?.addEventListener(
    "click",
    (event) => {
      if (event.target.closest("a") && sidebar) {
        sessionStorage.setItem(sidebarScrollKey, String(sidebar.scrollTop));
      }
    },
    true
  );

  document.querySelectorAll("[data-toggle-password]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.togglePassword);
      if (!input) return;
      const showPassword = input.type === "password";
      input.type = showPassword ? "text" : "password";
      button.setAttribute("aria-label", showPassword ? "Hide password" : "Show password");
      button.setAttribute("aria-pressed", String(showPassword));
      button.classList.toggle("is-visible", showPassword);
    });
  });

  document.querySelectorAll(".login-form").forEach((form) => {
    form.addEventListener("submit", () => {
      const submitButton = form.querySelector(".login-submit");
      if (!submitButton) return;
      submitButton.disabled = true;
      submitButton.setAttribute("aria-busy", "true");
      submitButton.classList.add("is-loading");
      submitButton.querySelector(".login-submit-label").textContent = "Signing in";
    });
  });

  const programSelect = document.getElementById("id_program");
  const otherProgramField = document.querySelector(".other-program-field");
  const otherProgramInput = document.getElementById("id_program_other");
  if (programSelect && otherProgramField && otherProgramInput) {
    const updateOtherProgram = () => {
      const isOther = programSelect.value === "other";
      otherProgramField.hidden = !isOther;
      otherProgramInput.required = isOther;
      if (!isOther) otherProgramInput.value = "";
    };
    programSelect.addEventListener("change", updateOtherProgram);
    updateOtherProgram();
  }

  const positionSelect = document.getElementById("id_position");
  const otherPositionField = document.querySelector(".other-position-field");
  const otherPositionInput = document.getElementById("id_position_other");
  if (positionSelect && otherPositionField && otherPositionInput) {
    const updateOtherPosition = () => {
      const isOther = positionSelect.value === "other";
      otherPositionField.hidden = !isOther;
      otherPositionInput.required = isOther;
      if (!isOther) otherPositionInput.value = "";
    };
    positionSelect.addEventListener("change", updateOtherPosition);
    updateOtherPosition();
  }

  document.querySelectorAll(".ballot-form").forEach((form) => {
    const positions = [...form.querySelectorAll("[data-ballot-position]")];
    const progress = form.querySelector(".ballot-progress");
    const count = form.querySelector(".ballot-progress-count");
    if (!progress || !count) return;

    const updateProgress = () => {
      const selected = positions.filter((position) =>
        position.querySelector('input[type="radio"]:checked')
      ).length;
      progress.value = selected;
      count.textContent = `${selected} of ${positions.length} positions selected`;
    };

    form.addEventListener("change", (event) => {
      if (event.target.matches('input[type="radio"]')) updateProgress();
    });
    updateProgress();
  });

  const desktopMenuToggle = document.getElementById("menuToggle");
  const mobileMenuToggle = document.getElementById("mobileMenuToggle");
  let expandedSidebarScrollTop = sidebar?.scrollTop ?? 0;
  let restoreSidebarScrollTop = null;

  if (desktopMenuToggle && sidebar) {
    desktopMenuToggle.setAttribute(
      "aria-expanded",
      String(!document.body.classList.contains("collapsed"))
    );
    desktopMenuToggle.addEventListener("click", () => {
      const collapsing = !document.body.classList.contains("collapsed");
      if (collapsing) {
        expandedSidebarScrollTop = sidebar.scrollTop;
      } else {
        restoreSidebarScrollTop = expandedSidebarScrollTop;
      }
      const collapsed = document.body.classList.toggle("collapsed");
      localStorage.setItem(sidebarStateKey, String(collapsed));
      desktopMenuToggle.setAttribute("aria-expanded", String(!collapsed));
    });
    sidebar.addEventListener("transitionend", (event) => {
      if (event.target !== sidebar || event.propertyName !== "width") return;
      if (restoreSidebarScrollTop === null || document.body.classList.contains("collapsed")) return;
      sidebar.scrollTop = restoreSidebarScrollTop;
      restoreSidebarScrollTop = null;
    });
  }

  if (mobileMenuToggle && sidebar) {
    mobileMenuToggle.setAttribute(
      "aria-expanded",
      String(document.body.classList.contains("mobile-open"))
    );
    mobileMenuToggle.addEventListener("click", () => {
      const scrollTop = sidebar.scrollTop;
      const isOpen = document.body.classList.toggle("mobile-open");
      mobileMenuToggle.setAttribute("aria-expanded", String(isOpen));
      requestAnimationFrame(() => {
        sidebar.scrollTop = scrollTop;
      });
    });
  }

  if (window.innerWidth <= 768) {
    document.querySelectorAll(".sidebar a, .sidebar-logout").forEach((item) => {
      item.addEventListener("click", () => {
        document.body.classList.remove("mobile-open");
        mobileMenuToggle?.setAttribute("aria-expanded", "false");
      });
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        document.body.classList.remove("mobile-open");
        mobileMenuToggle?.setAttribute("aria-expanded", "false");
      }
    });
  }

  document.querySelectorAll("form[data-confirm], form[data-confirm-submit]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      const message = form.dataset.confirm || form.dataset.confirmSubmit;
      if (!window.confirm(message)) event.preventDefault();
    });
  });
});
