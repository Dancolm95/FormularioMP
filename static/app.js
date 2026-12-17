document.addEventListener("DOMContentLoaded", () => {
  const registrationForm = document.querySelector(".main-form");
  const errorSummary = document.getElementById("registration-errors");
  const asyncRegistration = registrationForm?.hasAttribute("data-async-registration") && typeof fetch === "function";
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
      if (type?.value === "DNI" && !/^[0-9]{8}$/.test(normalized)) message = "El DNI debe tener 8 dígitos.";
      else if (type?.value === "Carnet de Extranjería" && !/^[0-9]{8,9}$/.test(normalized)) message = "El Carnet de Extranjería debe tener 8 o 9 dígitos.";
      else if (!['DNI', 'Carnet de Extranjería'].includes(type?.value) && !/^[A-Z0-9-]{4,24}$/.test(normalized)) message = "Ingrese un número de documento válido.";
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
      field.setAttribute("aria-invalid", String(Boolean(message || document.getElementById(`${field.id}-submission-error`))));
    }
  }

  function clearSubmissionError(field) {
    const group = field.parentElement?.closest(".field [id]");
    for (const target of [field, group].filter(element => element?.id)) {
      const id = `${target.id}-submission-error`;
      const error = document.getElementById(id);
      if (!error) continue;
      error.remove();
      target.removeAttribute("aria-invalid");
      const descriptions = (target.getAttribute("aria-describedby") || "").split(/\s+/).filter(value => value && value !== id);
      if (descriptions.length) target.setAttribute("aria-describedby", descriptions.join(" "));
      else target.removeAttribute("aria-describedby");
    }
  }

  function showErrorSummary(errors, message = "Revise los campos indicados.", reference = "") {
    const list = errorSummary.querySelector("ul");
    list.replaceChildren();
    for (const {target, label, message: detail} of errors) {
      const item = document.createElement("li");
      const field = target && document.getElementById(target);
      const text = label ? `${label}: ${detail}` : detail;
      if (field) {
        const link = document.createElement("a");
        link.href = `#${target}`;
        link.textContent = text;
        item.appendChild(link);
      } else {
        item.textContent = text;
      }
      list.appendChild(item);
    }
    list.hidden = !errors.length;
    errorSummary.querySelector("[data-error-message]").textContent = message;
    const referenceLine = errorSummary.querySelector("[data-error-reference]");
    referenceLine.hidden = !reference;
    referenceLine.querySelector("span").textContent = reference;
    errorSummary.hidden = false;
    errorSummary.focus();
    errorSummary.scrollIntoView({block: "start"});
  }

  function markSubmissionErrors(errors) {
    for (const {target, message} of errors) {
      const field = target && document.getElementById(target);
      const wrapper = field && field.closest(".field");
      if (!wrapper) continue;
      const id = `${field.id}-submission-error`;
      let feedback = document.getElementById(id);
      if (!feedback) {
        feedback = document.createElement("small");
        feedback.id = id;
        feedback.className = "error-text";
        wrapper.appendChild(feedback);
        const descriptions = [field.getAttribute("aria-describedby"), id].filter(Boolean);
        field.setAttribute("aria-describedby", descriptions.join(" "));
      }
      feedback.textContent = [feedback.textContent, message].filter(Boolean).join(" ");
      field.setAttribute("aria-invalid", "true");
    }
  }

  if (registrationForm) {
    let sending = false;
    const identityType = registrationForm.elements.namedItem("emp-document_type");
    const identitySection = document.getElementById("applicant-attachments");
    if (identitySection && identityType) {
      const frontHelp = identitySection.querySelector("[data-identity-help]");
      const frontLabel = identitySection.querySelector("[data-identity-front] label");
      const reverseWrapper = identitySection.querySelector("[data-identity-reverse]");
      const reverseInput = reverseWrapper.querySelector("input");
      const hints = new Map([
        ["DNI", "Adjunte el frente del DNI."],
        ["Carnet de Extranjería", "Adjunte el frente del carné."],
        ["Pasaporte", "Adjunte la página de datos del pasaporte."],
        ["Permiso Temporal de Permanencia", "Adjunte la copia completa del permiso."],
      ]);
      function updateIdentityFields() {
        const twoSides = ["DNI", "Carnet de Extranjería"].includes(identityType.value);
        frontLabel.firstChild.textContent = twoSides ? "Frente del documento de identidad " : "Documento de identidad ";
        frontHelp.textContent = hints.get(identityType.value) || (identityType.value
          ? "Adjunte una copia del documento declarado."
          : "Seleccione su tipo de documento en Datos personales o Identidad.");
        reverseWrapper.hidden = !twoSides;
        reverseInput.disabled = !twoSides;
        reverseInput.required = twoSides;
        if (!twoSides) reverseInput.value = "";
      }
      identityType.addEventListener("change", updateIdentityFields);
      updateIdentityFields();
    }
    if (errorSummary && !errorSummary.hidden) errorSummary.focus();
    errorSummary?.addEventListener("click", event => {
      const link = event.target.closest('a[href^="#"]');
      const field = link && document.getElementById(link.hash.slice(1));
      if (field) {
        event.preventDefault();
        const control = field.matches("input, select, textarea") ? field : field.querySelector("input, select, textarea");
        control?.focus();
        field.scrollIntoView({block: "center"});
      }
    });
    registrationForm.addEventListener("focusout", event => validateField(event.target));
    registrationForm.addEventListener("input", event => {
      clearSubmissionError(event.target);
      if (event.target.getAttribute("aria-invalid") === "true") validateField(event.target);
    });
    registrationForm.addEventListener("change", event => {
      clearSubmissionError(event.target);
      if (event.target.name?.endsWith("-document_type")) {
        const number = registrationForm.elements.namedItem(event.target.name.replace(/document_type$/, "document_number"));
        if (number?.value) validateField(number);
      }
      for (const field of registrationForm.elements) if (field.getAttribute("aria-invalid") === "true") validateField(field);
    });
    registrationForm.addEventListener("submit", async event => {
      if (sending) {
        event.preventDefault();
        return;
      }
      for (const field of registrationForm.elements) {
        clearSubmissionError(field);
        validateField(field);
      }
      const invalidFields = Array.from(registrationForm.elements).filter(field => field.willValidate && !field.validity.valid && !field.closest(".removed"))
        .filter((field, index, fields) => field.type !== "checkbox" || fields.findIndex(other => other.name === field.name) === index);
      if (invalidFields.length) {
        event.preventDefault();
        if (!errorSummary) { invalidFields[0].focus(); invalidFields[0].scrollIntoView({block: "center"}); return; }
        showErrorSummary(invalidFields.map(field => ({
          target: field.id,
          label: field.closest(".field")?.querySelector("label")?.textContent.replace(/\s+/g, " ").trim() || field.name,
          message: field.closest(".field")?.querySelector(".client-error")?.textContent || field.validationMessage,
        })));
        return;
      }
      if (!asyncRegistration) return;
      event.preventDefault();
      sending = true;
      errorSummary.hidden = true;
      const submit = registrationForm.querySelector('button[type="submit"]');
      const originalLabel = submit.textContent;
      submit.disabled = true;
      submit.textContent = "Enviando…";
      try {
        const response = await fetch(registrationForm.action, {
          method: "POST",
          body: new FormData(registrationForm),
          credentials: "same-origin",
          headers: {Accept: "application/json"},
        });
        const payload = response.headers.get("Content-Type")?.includes("application/json")
          ? await response.json().catch(() => ({})) : {};
        if (response.ok && payload.redirect_url) {
          window.location.assign(payload.redirect_url);
          return;
        }
        const errors = payload.errors || [];
        const fallback = {
          403: "No pudimos verificar la sesión del formulario. Si el problema persiste, vuelva a abrir la página.",
          413: "El envío supera el tamaño permitido. Use archivos de hasta 5 MiB cada uno y 50 MiB en total.",
          429: "Se alcanzó el límite de intentos. Espere unos minutos antes de volver a enviar.",
        };
        markSubmissionErrors(errors);
        const message = payload.message || fallback[response.status] || (errors.length
          ? "Revise los campos indicados. Puede conservar los archivos seleccionados que ya son válidos."
          : "No pudimos confirmar el envío. Intente nuevamente en unos minutos.");
        showErrorSummary(errors, message, payload.reference);
      } catch (_) {
        showErrorSummary([], "Se perdió la conexión antes de confirmar el envío. Revise su conexión y vuelva a intentar desde esta página.");
      } finally {
        sending = false;
        submit.disabled = false;
        submit.textContent = originalLabel;
      }
    });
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

(() => {
  const panel = document.getElementById("hr-selection");
  if (!panel) return;

  const all = panel.querySelector("thead input");
  const rows = () => Array.from(panel.querySelectorAll('tbody input[name="ids"]'));
  const buttons = document.querySelectorAll(".export-actions button");

  function update() {
    const visible = rows();
    const checked = visible.filter(row => row.checked);
    all.disabled = !visible.length;
    all.checked = visible.length > 0 && checked.length === visible.length;
    all.indeterminate = checked.length > 0 && checked.length < visible.length;
    for (const button of buttons) {
      const count = checked.filter(row => row.form === button.form).length;
      button.querySelector("span").textContent = count;
      button.disabled = !count;
    }
  }

  panel.addEventListener("change", event => {
    if (event.target === all) {
      for (const row of rows()) row.checked = all.checked;
    }
    update();
  });

  window.addEventListener("pageshow", () => {
    for (const row of rows()) row.checked = false;
    update();
  });

  const filters = document.getElementById("hr-filters");
  const total = document.getElementById("hr-total");
  const pages = document.getElementById("hr-pages");
  let timer;
  let controller;
  let requestNumber = 0;

  async function refresh() {
    const current = ++requestNumber;
    controller?.abort();
    controller = new AbortController();
    const url = new URL(filters.action || location.pathname, location.href);
    const values = new FormData(filters);
    for (const key of ["q", "estado", "tipo"]) {
      const value = String(values.get(key) || "").trim();
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    url.searchParams.delete("page");
    try {
      const response = await fetch(url, {signal: controller.signal, credentials: "same-origin"});
      if (!response.ok || new URL(response.url).pathname !== url.pathname) throw new Error("search failed");
      const documentResult = new DOMParser().parseFromString(await response.text(), "text/html");
      if (current !== requestNumber) return;
      const newTable = documentResult.querySelector("#hr-selection tbody");
      const newTotal = documentResult.querySelector("#hr-total");
      const newPages = documentResult.querySelector("#hr-pages");
      if (!newTable || !newTotal || !newPages) throw new Error("incomplete results");
      panel.querySelector("tbody").replaceWith(newTable);
      total.textContent = newTotal.textContent;
      pages.innerHTML = newPages.innerHTML;
      pages.hidden = newPages.hidden;
      history.replaceState(null, "", url);
      update();
    } catch (error) {
      if (error.name !== "AbortError" && current === requestNumber) {
        location.assign(url);
      }
    }
  }

  function schedule(delay) {
    ++requestNumber;
    controller?.abort();
    clearTimeout(timer);
    for (const row of rows()) row.checked = false;
    update();
    timer = setTimeout(refresh, delay);
  }

  filters.addEventListener("input", event => {
    if (event.target.name === "q") schedule(250);
  });
  filters.addEventListener("change", event => {
    if (event.target.name === "estado" || event.target.name === "tipo") schedule(0);
  });
  filters.addEventListener("submit", event => {
    event.preventDefault();
    schedule(0);
  });
})();
