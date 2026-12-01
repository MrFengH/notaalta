/* Nota Alta: interacciones de la tienda y del panel (JavaScript sin dependencias). */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  /* ---------- Paneles <dialog> (menú móvil, filtros) ---------- */
  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-dialog-open]");
    if (opener) {
      const dialog = document.getElementById(opener.dataset.dialogOpen);
      if (dialog) {
        dialog.showModal();
        opener.setAttribute("aria-expanded", "true");
        dialog.addEventListener("close", () => {
          opener.setAttribute("aria-expanded", "false");
          opener.focus();
        }, { once: true });
      }
      return;
    }
    if (event.target.closest("[data-dialog-close]")) {
      event.target.closest("dialog")?.close();
      return;
    }
    // Clic sobre el fondo del <dialog> lo cierra
    if (event.target instanceof HTMLDialogElement && event.target.open) {
      const r = event.target.getBoundingClientRect();
      const inside = event.clientX >= r.left && event.clientX <= r.right && event.clientY >= r.top && event.clientY <= r.bottom;
      if (!inside) event.target.close();
    }
  });

  /* ---------- Avisos (toasts) ---------- */
  const toastRegion = $("[data-toasts]");
  const dismiss = (toast) => {
    if (!toast || toast.dataset.leaving) return;
    toast.dataset.leaving = "1";
    setTimeout(() => toast.remove(), 220);
  };
  const armToast = (toast) => {
    let timer = setTimeout(() => dismiss(toast), 5000);
    toast.addEventListener("mouseenter", () => clearTimeout(timer));
    toast.addEventListener("focusin", () => clearTimeout(timer));
    toast.addEventListener("mouseleave", () => { timer = setTimeout(() => dismiss(toast), 2500); });
  };
  $$("[data-toast]").forEach(armToast);
  document.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-toast-close]");
    if (btn) dismiss(btn.closest("[data-toast]"));
  });

  const ICONS = { ok: "ph-check-circle text-success", warn: "ph-warning text-warn" };
  const showToast = (text, ok = true) => {
    const tpl = $("#toast-template");
    if (!tpl || !toastRegion) return;
    const node = tpl.content.firstElementChild.cloneNode(true);
    $("[data-toast-text]", node).textContent = text;
    $("[data-toast-icon]", node).className = `ph ${ok ? ICONS.ok : ICONS.warn} mt-0.5 text-xl`;
    toastRegion.append(node);
    armToast(node);
  };

  /* ---------- Agregar al carrito sin recargar ---------- */
  const updateCartCount = (count) => {
    $$("[data-cart-count]").forEach((badge) => {
      badge.textContent = count;
      badge.classList.toggle("hidden", !count);
    });
    $$("[data-cart-link]").forEach((link) => {
      link.setAttribute("aria-label", `Carrito, ${count} artículo${count === 1 ? "" : "s"}`);
    });
  };

  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("[data-add-to-cart]");
    if (!form) return;
    event.preventDefault();
    const button = $("button[type=submit]", form);
    const label = button.innerHTML;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    button.innerHTML = '<i class="ph ph-circle-notch animate-spin" aria-hidden="true"></i>Agregando';
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "fetch" },
      });
      if (!response.ok) throw new Error(response.statusText);
      const data = await response.json();
      updateCartCount(data.count);
      showToast(data.message, data.ok);
    } catch {
      form.submit(); // sin conexión con fetch: envío normal
      return;
    } finally {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      button.innerHTML = label;
    }
  });

  /* ---------- Filtros del catálogo: aplicar al cambiar ---------- */
  document.addEventListener("change", (event) => {
    const form = event.target.closest("[data-autosubmit]");
    if (!form || event.target.matches("input[type=number]")) return; // precio: se aplica con el botón
    form.requestSubmit();
  });

  /* ---------- Catálogo sin recarga: filtros, orden y páginas reemplazan solo el listado ---------- */
  const CATALOG_PATH = /^\/(tienda|categoria|marca)\//;
  const swapRoot = () => $("[data-catalog-swap]");
  let pending = null;
  let latest = 0;

  const loadCatalog = async (url, { push = true } = {}) => {
    pending?.abort();
    pending = new AbortController();
    const ticket = ++latest;
    swapRoot().setAttribute("aria-busy", "true");
    try {
      const response = await fetch(url, { signal: pending.signal, headers: { "X-Requested-With": "fetch" } });
      if (!response.ok) throw new Error(response.statusText);
      const doc = new DOMParser().parseFromString(await response.text(), "text/html");
      const fresh = $("[data-catalog-swap]", doc);
      if (!fresh) throw new Error("sin listado");
      // Solo se aplica la respuesta más reciente; la URL cambia junto con el contenido
      const apply = () => {
        if (ticket !== latest) return;
        swapRoot().replaceWith(fresh);
        document.title = doc.title;
        if (push) history.pushState({ catalog: true }, "", url);
      };
      if (document.startViewTransition) await document.startViewTransition(apply).updateCallbackDone;
      else apply();
      const heading = $("#results-heading");
      if (heading && heading.getBoundingClientRect().top < 0) heading.scrollIntoView({ block: "start" });
    } catch (error) {
      if (error.name !== "AbortError") location.href = url; // si algo falla, navegación normal
    } finally {
      swapRoot()?.removeAttribute("aria-busy");
    }
  };

  const isCatalogUrl = (url) => url.origin === location.origin && CATALOG_PATH.test(url.pathname);

  document.addEventListener("click", (event) => {
    const link = event.target.closest("[data-catalog-swap] a[href]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const url = new URL(link.href, location.href);
    if (!isCatalogUrl(url)) return;
    event.preventDefault();
    link.closest("dialog")?.close();
    loadCatalog(url.href);
  });

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!form.closest("[data-catalog-swap]") || form.method.toLowerCase() !== "get") return;
    const url = new URL(form.action, location.href);
    if (!isCatalogUrl(url)) return;
    event.preventDefault();
    url.search = new URLSearchParams(new FormData(form)).toString();
    form.closest("dialog")?.close();
    loadCatalog(url.href);
  });

  if (swapRoot()) {
    history.replaceState({ catalog: true }, "");
    window.addEventListener("popstate", (event) => {
      if (event.state?.catalog) loadCatalog(location.href, { push: false });
    });
  }

  /* ---------- Galería del detalle de producto ---------- */
  const gallery = $("[data-gallery]");
  if (gallery) {
    const main = $("[data-gallery-main]", gallery);
    $$("[data-gallery-thumb]", gallery).forEach((thumb) => {
      thumb.addEventListener("click", () => {
        main.src = thumb.dataset.src;
        main.alt = thumb.dataset.alt;
        $$("[data-gallery-thumb]", gallery).forEach((t) => t.setAttribute("aria-pressed", String(t === thumb)));
      });
    });
  }

  /* ---------- Selector de cantidad ---------- */
  document.addEventListener("click", (event) => {
    const step = event.target.closest("[data-qty-step]");
    if (!step) return;
    const input = $("input", step.closest("[data-qty]"));
    const next = Number(input.value || 0) + Number(step.dataset.qtyStep);
    const min = Number(input.min || 0);
    const max = Number(input.max || 999);
    input.value = Math.min(Math.max(next, min), max);
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });
  // En el carrito, la cantidad se guarda al cambiar
  $$("[data-qty-autosubmit]").forEach((form) => {
    form.addEventListener("change", () => form.requestSubmit());
  });

  /* ---------- Checkout: resumen según envío ---------- */
  const summary = $("[data-checkout-summary]");
  if (summary) {
    const fmt = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
    const base = Number(summary.dataset.base);
    const refresh = () => {
      const checked = $("input[name=shipping_method]:checked");
      if (!checked) return;
      const cost = Number(checked.dataset.cost);
      $("[data-shipping-cost]", summary).textContent = cost ? fmt.format(cost) : "Gratis";
      $("[data-grand-total]", summary).textContent = fmt.format(base + cost);
    };
    document.addEventListener("change", (event) => {
      if (event.target.name === "shipping_method") refresh();
    });
    refresh();
  }

  /* ---------- Checkout: envíos según provincia, dirección según envío, campos según pago ---------- */
  const checkout = $("[data-checkout]");
  if (checkout) {
    const cityProvinces = checkout.dataset.cityProvinces.split(" ");
    const province = $("select[name=province]", checkout);
    const hint = $("[data-shipping-hint]", checkout);
    const radio = (name, value) => $(`input[name=${name}][value=${value}]`, checkout);
    const setOption = (label, enabled) => {
      label.hidden = !enabled;
      $("input", label).disabled = !enabled;
    };

    const update = () => {
      const p = province.value;
      const local = !p ? null : cityProvinces.includes(p) ? "ciudad" : "interior";
      $$("[data-shipping-option]", checkout).forEach((label) => {
        const method = label.dataset.shippingOption;
        setOption(label, !local || method === "retiro" || method === local);
      });
      hint.textContent = !p
        ? "Elige tu provincia para ver las opciones de envío."
        : local === "ciudad" ? "Entrega en Panamá y Panamá Oeste, o retiro en tienda." : "Entrega en el interior del país, o retiro en tienda.";
      let shipping = $("input[name=shipping_method]:checked:not(:disabled)", checkout);
      if (!shipping) {
        shipping = $("input[name=shipping_method]:not(:disabled)", checkout);
        shipping.checked = true;
        shipping.dispatchEvent(new Event("change", { bubbles: true }));
      }
      const pickup = shipping.value === "retiro";
      $("[data-address-fields]", checkout).hidden = pickup;
      $("[data-pickup-info]", checkout).hidden = !pickup;

      const cod = $("[data-payment-option=contra_entrega]", checkout);
      setOption(cod, shipping.value === "ciudad");
      if (radio("payment_method", "contra_entrega").checked && shipping.value !== "ciudad") radio("payment_method", "tarjeta").checked = true;
      const payment = $("input[name=payment_method]:checked", checkout)?.value;
      $$("[data-payment-panel]", checkout).forEach((panel) => { panel.hidden = panel.dataset.paymentPanel !== payment; });
    };

    checkout.addEventListener("change", (event) => {
      if (["province", "shipping_method", "payment_method"].includes(event.target.name)) update();
    });
    update();
  }

  /* ---------- Un solo envío: evita pedidos duplicados por doble clic ---------- */
  document.addEventListener("submit", (event) => {
    const button = $("[data-submit-once]", event.target);
    if (!button || event.defaultPrevented) return;
    if (button.dataset.sent) { event.preventDefault(); return; }
    button.dataset.sent = "1";
    button.setAttribute("aria-busy", "true");
    button.innerHTML = '<i class="ph ph-circle-notch animate-spin" aria-hidden="true"></i>Confirmando';
  });

  /* ---------- Mostrar u ocultar contraseña (un botón por campo) ---------- */
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-password-toggle]");
    if (!button) return;
    const input = document.getElementById(button.getAttribute("aria-controls"));
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.setAttribute("aria-pressed", String(show));
    button.setAttribute("aria-label", show ? "Ocultar contraseña" : "Mostrar contraseña");
    $("i", button).className = `ph ${show ? "ph-eye-slash" : "ph-eye"} text-xl`;
  });

  /* ---------- Registro: avisar solo si la confirmación no coincide ---------- */
  const pwForm = $("[data-password-form]");
  if (pwForm) {
    const pw1 = $("input[name=password1]", pwForm);
    const pw2 = $("input[name=password2]", pwForm);
    const matchError = $("[data-match-error]", pwForm);
    const describedBy = (pw2.getAttribute("aria-describedby") || "").split(" ").filter(Boolean);
    const setMismatch = (on) => {
      matchError.hidden = !on;
      pw2.toggleAttribute("aria-invalid", on);
      pw2.setAttribute("aria-describedby", [...describedBy, ...(on ? [matchError.id] : [])].join(" "));
    };
    const mismatch = () => pw1.value && pw2.value && pw1.value !== pw2.value;

    // Checklist en vivo: mismas reglas que apps/accounts/validators.py (unmet_rules)
    const rulesList = $("[data-password-rules]", pwForm);
    if (rulesList) {
      const min = Number(rulesList.dataset.minLength);
      const RULES = {
        length: (v) => v.length >= min,
        letter: (v) => /\p{L}/u.test(v),
        number: (v) => /[0-9]/.test(v),
        special: (v) => /[^\p{L}\p{N}\s]/u.test(v),
      };
      const paint = () => {
        $$("[data-rule]", rulesList).forEach((item) => {
          const ok = RULES[item.dataset.rule](pw1.value);
          $("i", item).className = `ph ${ok ? "ph-check-circle text-success" : "ph-circle text-ink-faint"} text-base`;
          $("[data-rule-state]", item).textContent = ok ? ", cumplido" : ", pendiente";
        });
      };
      pw1.addEventListener("input", paint);
      paint();
    }
    // Se evalúa al salir del campo, no mientras se escribe; una vez visible, desaparece en cuanto coinciden
    pw2.addEventListener("blur", () => setMismatch(mismatch()));
    pw1.addEventListener("blur", () => { if (pw2.value) setMismatch(mismatch()); });
    pwForm.addEventListener("input", (event) => {
      // El error del servidor se refería al valor anterior: se quita al volver a escribir
      if ([pw1, pw2].includes(event.target) && $(`#${event.target.id}_error`)) {
        const input = event.target;
        $(`#${input.id}_error`).remove();
        input.removeAttribute("aria-invalid");
        if (input === pw2) describedBy.splice(0, describedBy.length, ...describedBy.filter((id) => id !== `${pw2.id}_error`));
        else input.setAttribute("aria-describedby", (input.getAttribute("aria-describedby") || "").replace(`${input.id}_error`, "").trim());
      }
      if (!matchError.hidden) setMismatch(mismatch());
    });
  }

  /* ---------- Resumen de errores: llevar el foco al cargar ---------- */
  $("[data-autofocus]")?.focus();

  /* ---------- Confirmación antes de acciones destructivas ---------- */
  document.addEventListener("submit", (event) => {
    const msg = event.target.dataset?.confirm;
    if (msg && !window.confirm(msg)) event.preventDefault();
  });
})();
