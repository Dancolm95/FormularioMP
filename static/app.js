document.addEventListener("DOMContentLoaded", () => {
  const container = document.getElementById("dependent-forms");
  const addButton = document.getElementById("add-dependent");
  const total = document.getElementById("id_dep-TOTAL_FORMS");

  function renumber() {
    if (!container) return;
    container.querySelectorAll(".dependent-card:not(.removed) .dependent-number").forEach((node, index) => {
      node.textContent = String(index + 1);
    });
  }

  if (container && addButton && total) {
    addButton.addEventListener("click", () => {
      const template = document.getElementById("dependent-template");
      const index = Number(total.value);
      const html = template.innerHTML.replaceAll("__prefix__", String(index));
      container.insertAdjacentHTML("beforeend", html);
      total.value = String(index + 1);
      renumber();
    });
    container.addEventListener("click", (event) => {
      const button = event.target.closest(".remove-dependent");
      if (!button) return;
      const card = button.closest(".dependent-card");
      const checkbox = card.querySelector('input[name$="-DELETE"]');
      if (checkbox) checkbox.checked = true;
      card.classList.add("removed");
      renumber();
    });
    renumber();
  }

  async function loadLocation(select, params) {
    const url = new URL("/ubicaciones/", window.location.origin);
    Object.entries(params).forEach(([key, value]) => url.searchParams.set(key, value));
    select.innerHTML = '<option value="">Seleccione</option>';
    if (params.department === "" || params.province === "") return;
    try {
      const response = await fetch(url, {
        credentials: "same-origin"
      });
      if (!response.ok) return;
      const payload = await response.json();
      for (const value of payload.values) select.add(new Option(value, value));
    } catch (_) {
      // The server validates the final location even if this request fails.
    }
  }

  document.addEventListener("change", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLSelectElement)) return;
    const name = target.name;
    if (!name.endsWith("-department") && !name.endsWith("-province")) return;
    const prefix = name.replace(/-(department|province)$/, "");
    const province = document.querySelector(`select[name="${prefix}-province"]`);
    const district = document.querySelector(`select[name="${prefix}-district"]`);
    const department = document.querySelector(`select[name="${prefix}-department"]`);
    if (!province || !district || !department) return;
    if (name.endsWith("-department")) {
      district.innerHTML = '<option value="">Seleccione</option>';
      loadLocation(province, {
        department: department.value
      });
    } else {
      loadLocation(district, {
        department: department.value,
        province: province.value
      });
    }
  });
});