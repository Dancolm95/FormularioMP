document.addEventListener("DOMContentLoaded", () => {
  const registrationForm = document.querySelector(".main-form");
  const errorSummary = document.getElementById("registration-errors");
  const namePattern = /^[\p{L}\p{M} '\u2019-]+$/u;
  const phonePattern = /^(?:\+51[ -]*)?9(?:[ -]*[0-9]){8}$/;
  function validateField(field) {
    if (!field.setCustomValidity) return;
    field.setCustomValidity("");
    let message = "";
    const value = field.value.trim();
    if (field.disabled || field.closest(".removed")) return;
    if (field.type === "checkbox" && (field.dataset.minSelection || field.dataset.conditionallyRequired)) {
      const group = Array.from(registrationForm.elements).filter(input => input.name === field.name && !input.disabled);
      if (!group.some(input => input.checked)) message = "Seleccione al menos una opción.";
    }
    if (value && field.dataset.validateName && (!namePattern.test(value.normalize("NFC")) || !/\p{L}/u.test(value))) message = field.dataset.ruleMessage;
    else if (value && field.dataset.validatePhone && !phonePattern.test(value)) message = field.dataset.ruleMessage;
    else if (value && field.dataset.validateText && /[\p{Cc}\p{Cf}\p{Cs}]/u.test(value.replace(/[\n\r\t]/g, ""))) message = "El texto contiene caracteres de control no permitidos.";
    else if (value && field.name.endsWith("-document_number")) {
      const type = registrationForm.elements.namedItem(field.name.replace(/document_number$/, "document_type"));
      const normalized = value.replace(/\s/g, "").toUpperCase();
      if (!(type?.value === "DNI" ? /^[0-9]{8}$/ : /^[A-Z0-9-]{4,24}$/).test(normalized)) message = type?.value === "DNI" ? "El DNI debe tener 8 dígitos." : "Ingrese un número de documento válido.";
    } else if (value && field.dataset.graduationYear) {
      const birth = registrationForm.elements.namedItem("emp-birth_date")?.value;
      const year = Number(value);
      if (!/^[0-9]{4}$/.test(value) || (birth && year < Number(birth.slice(0, 4)))) message = "Ingrese cuatro dígitos, entre su año de nacimiento y el año actual.";
    }
    if (field.name === "supp-variable_expenses") {
      const fixed = registrationForm.elements.namedItem("supp-fixed_expenses");
      if (value && fixed?.value && Math.round(Number(value) * 100) + Math.round(Number(fixed.value) * 100) !== 10000) message = "Los gastos fijos y variables deben sumar 100 %.";
    }
    if (["emp-career", "emp-institution", "emp-training_center_type", "emp-education_level"].includes(field.name)) {
      const level = registrationForm.elements.namedItem("emp-education_level")?.value || "";
      if (field.name === "emp-education_level") {
        if (!value && ["career", "institution", "training_center_type", "graduation_year"].some(name => registrationForm.elements.namedItem(`emp-${name}`)?.value)) message = "Seleccione la situación educativa si completa estudios.";
      } else if (!value && /técnica|superior|universit|bachiller|titulado|maestría|doctorado/i.test(level)) message = "Este dato corresponde a los estudios indicados.";
    }
    field.setCustomValidity(message);
    if (!message && !field.validity.valid) {
      message = field.validity.valueMissing ? "Complete este campo obligatorio."
        : field.validity.patternMismatch ? field.dataset.ruleMessage
        : field.validity.typeMismatch ? "Ingrese un correo válido."
        : field.validity.rangeUnderflow || field.validity.rangeOverflow ? `Ingrese un valor entre ${field.min || "el mínimo permitido"} y ${field.max || "el máximo permitido"}.`
        : field.validity.stepMismatch ? "Use hasta dos decimales."
        : "Revise el valor ingresado.";
    }
    const wrapper = field.closest(".field");
    if (wrapper) {
      let feedback = wrapper.querySelector(".client-error");
      if (!feedback) {
        feedback = document.createElement("small");
        feedback.className = "error-text client-error";
        feedback.setAttribute("aria-live", "polite");
        wrapper.appendChild(feedback);
      }
      feedback.textContent = message;
      field.setAttribute("aria-invalid", String(Boolean(message)));
    }
  }
  if (registrationForm) {
    if (errorSummary && !errorSummary.hidden) errorSummary.focus();
    errorSummary?.addEventListener("click", event => {
      const link = event.target.closest('a[href^="#"]');
      const field = link && document.getElementById(link.hash.slice(1));
      if (field) { event.preventDefault(); field.focus(); field.scrollIntoView({block: "center"}); }
    });
    registrationForm.addEventListener("focusout", event => validateField(event.target));
    registrationForm.addEventListener("input", event => {
      if (event.target.getAttribute("aria-invalid") === "true") validateField(event.target);
    });
    registrationForm.addEventListener("change", () => {
      for (const field of registrationForm.elements) if (field.getAttribute("aria-invalid") === "true") validateField(field);
    });
    registrationForm.addEventListener("submit", event => {
      for (const field of registrationForm.elements) validateField(field);
      const invalidFields = Array.from(registrationForm.elements).filter(field => field.willValidate && !field.validity.valid && !field.closest(".removed"))
        .filter((field, index, fields) => field.type !== "checkbox" || fields.findIndex(other => other.name === field.name) === index);
      if (!invalidFields.length) return;
      event.preventDefault();
      if (!errorSummary) { invalidFields[0].focus(); invalidFields[0].scrollIntoView({block: "center"}); return; }
      const list = errorSummary.querySelector("ul");
      list.replaceChildren();
      for (const field of invalidFields) {
        const label = field.closest(".field")?.querySelector("label")?.textContent.replace(/\s+/g, " ").trim() || field.name;
        const item = document.createElement("li");
        const link = document.createElement("a");
        link.href = `#${field.id}`;
        link.textContent = `${label}: ${field.closest(".field")?.querySelector(".client-error")?.textContent || field.validationMessage}`;
        item.appendChild(link); list.appendChild(item);
      }
      errorSummary.hidden = false; errorSummary.focus(); errorSummary.scrollIntoView({block: "start"});
    });
  }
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
// Supplemental fields share the same behavior in public registration and HR editing.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector(".main-form");
  if (!form) return;
  const familyContainer = document.getElementById("family-forms");
  const familyTotal = document.getElementById("id_family-TOTAL_FORMS");
  const familyBlock = document.getElementById("family-block");
  const inputsNamed = name => Array.from(form.elements).filter(input => input.name === name);
  function parentInputs(input) {
    const parent = input.dataset.dependsOn;
    const prefix = input.name.slice(0, input.name.lastIndexOf("-"));
    return inputsNamed(`${parent === "disability" ? "emp" : prefix}-${parent}`);
  }
  function enabled(input) {
    return parentInputs(input).some(parent =>
      (parent.type === "checkbox" ? parent.checked : true) && parent.value === input.dataset.dependsValue && !parent.disabled);
  }
  function refreshDependencies() {
    // Fields are declared with their controlling fields first.
    form.querySelectorAll("input[data-depends-on], select[data-depends-on], textarea[data-depends-on]").forEach(input => {
      const active = enabled(input);
      input.disabled = !active;
      if (!active) {
        if (input.type === "checkbox") input.checked = false;
        else input.value = "";
      }
      const wrapper = input.closest(".field");
      if (wrapper) {
        wrapper.hidden = !active;
        if (input.dataset.conditionallyRequired === "true") {
          const label = wrapper.querySelector(":scope > label");
          if (label && !label.querySelector(".conditional-required")) {
            const marker = document.createElement("span");
            marker.className = "conditional-required";
            marker.setAttribute("aria-label", "obligatorio");
            marker.textContent = " *";
            label.appendChild(marker);
          }
          const marker = label?.querySelector(".conditional-required");
          if (marker) marker.hidden = !active;
          input.setAttribute("aria-required", String(active));
          if (input.type !== "checkbox") input.required = active;
        }
      }
    });
    const registration = inputsNamed("supp-register_family")[0];
    if (familyBlock && registration) {
      const hasRows = familyContainer.querySelector(".family-card:not(.removed)");
      familyBlock.hidden = registration.value !== "true" && !hasRows && !familyBlock.querySelector(".notice.error");
    }
  }
  function totalExpenses() {
    const fixed = inputsNamed("supp-fixed_expenses")[0];
    const variable = inputsNamed("supp-variable_expenses")[0];
    const status = document.getElementById("expense-total");
    if (!fixed || !variable || !status) return;
    const total = Math.round((Number(fixed.value) + Number(variable.value)) * 100) / 100;
    status.textContent = fixed.value === "" || variable.value === ""
      ? "Ambos porcentajes deben sumar 100 %."
      : `Total: ${total.toLocaleString("es-PE")} %. Ambos porcentajes deben sumar 100 %.`;
    status.classList.toggle("error-text", fixed.value !== "" && variable.value !== "" && total !== 100);
  }
  function familyAges() {
    if (!familyContainer) return;
    const parts = new Intl.DateTimeFormat("en-US", {timeZone: "America/Lima", year: "numeric", month: "numeric", day: "numeric"}).formatToParts(new Date());
    const today = Object.fromEntries(parts.map(p => [p.type, Number(p.value)]));
    familyContainer.querySelectorAll(".family-card").forEach(card => {
      const input = card.querySelector('[name$="-birth_date"]');
      const output = card.querySelector(".family-age");
      const match = input?.value.match(/^(\d{4})-(\d{2})-(\d{2})$/);
      if (!output) return;
      if (!match) { output.textContent = "Edad: —"; return; }
      const [, year, month, day] = match.map(Number);
      const age = today.year - year - (today.month < month || (today.month === month && today.day < day) ? 1 : 0);
      output.textContent = age >= 0 ? `Edad: ${age} años` : "Edad: —";
    });
  }
  function renumberFamilies() {
    familyContainer?.querySelectorAll(".family-card:not(.removed) .family-number").forEach((el, index) => { el.textContent = String(index + 1); });
  }
  document.getElementById("add-family")?.addEventListener("click", () => {
    const template = document.getElementById("family-template");
    familyContainer.insertAdjacentHTML("beforeend", template.innerHTML.replaceAll("__prefix__", familyTotal.value));
    familyTotal.value = String(Number(familyTotal.value) + 1);
    renumberFamilies(); refreshDependencies(); familyAges();
  });
  familyContainer?.addEventListener("click", event => {
    const button = event.target.closest(".remove-family");
    if (!button) return;
    const card = button.closest(".family-card");
    card.querySelector('[name$="-DELETE"]').checked = true;
    card.classList.add("removed");
    renumberFamilies(); refreshDependencies();
  });
  form.addEventListener("change", event => {
    const input = event.target;
    if (input.type === "checkbox" && ["supp-housing_services", "supp-community_problems"].includes(input.name) && input.checked) {
      const exclusive = ["Ninguno", "No lo sé", "Prefiero no responder"];
      inputsNamed(input.name).forEach(other => {
        if (other !== input && (exclusive.includes(input.value) || exclusive.includes(other.value))) other.checked = false;
      });
    }
    refreshDependencies(); totalExpenses(); familyAges();
  });
  form.addEventListener("input", totalExpenses);
  refreshDependencies(); totalExpenses(); familyAges(); renumberFamilies();
});
