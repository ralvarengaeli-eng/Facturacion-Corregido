/* =========================================================
   Comedor A.R.M. - Modal global de Pagar Deuda
   - Se abre con cualquier botón [data-pagar-deuda-cliente-id]
   - Muestra deuda actual, cobro rápido (50% / Todo), comprobante
     con detalle FIFO por venta e historial con anulación (admin)
   ========================================================= */

document.addEventListener('DOMContentLoaded', function () {
    const modalEl = document.getElementById('modalPagarDeuda');
    if (!modalEl) return;

    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || '';

    const elLoading = document.getElementById('pd-loading');
    const elContenido = document.getElementById('pd-contenido');
    const elTitulo = document.getElementById('pd-titulo-cliente');
    const elSubtitulo = document.getElementById('pd-subtitulo-local');
    const elDeudaActual = document.getElementById('pd-deuda-actual');
    const elBadgeTipo = document.getElementById('pd-badge-tipo-pago');
    const elHistorialCount = document.getElementById('pd-historial-count');
    const elHistorialLista = document.getElementById('pd-historial-lista');

    const elError = document.getElementById('pd-error');
    const elForm = document.getElementById('pd-form');
    const elInputMonto = document.getElementById('pd-input-monto');
    const elBtn50 = document.getElementById('pd-btn-50');
    const elBtnTodo = document.getElementById('pd-btn-todo');
    const elBtnSubmit = document.getElementById('pd-btn-submit');

    const elRecibo = document.getElementById('pd-recibo');
    const elReciboFecha = document.getElementById('pd-recibo-fecha');
    const elReciboMonto = document.getElementById('pd-recibo-monto');
    const elReciboForma = document.getElementById('pd-recibo-forma');
    const elReciboUsuario = document.getElementById('pd-recibo-usuario');
    const elReciboAnterior = document.getElementById('pd-recibo-anterior');
    const elReciboNueva = document.getElementById('pd-recibo-nueva');
    const elReciboAplicaciones = document.getElementById('pd-recibo-aplicaciones');
    const elBtnWhatsApp = document.getElementById('pd-btn-whatsapp');
    const elBtnOtroPago = document.getElementById('pd-btn-otro-pago');
    const elTabCobrarBtn = document.getElementById('pd-tab-cobrar-btn');

    let clienteActual = null;
    let huboCambios = false;

    function esc(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;')
            .replace(/>/g, '&gt;').replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function normalizarWaPy(tel) {
        const d = String(tel || '').replace(/\D/g, '');
        if (!d) return '';
        if (d.startsWith('595')) return d;
        if (d.startsWith('0') && (d.length === 9 || d.length === 10)) return '595' + d.slice(1);
        if (d.length === 9 && d.startsWith('9')) return '595' + d;
        return d;
    }

    function mostrarError(msg) {
        elError.textContent = msg;
        elError.style.display = 'block';
    }

    function limpiarError() {
        elError.style.display = 'none';
        elError.textContent = '';
    }

    function actualizarDeudaHeader(deuda, deudaFmt) {
        elDeudaActual.textContent = deudaFmt;
        if (deuda > 0) {
            elDeudaActual.style.color = '#ff8a80';
        } else if (deuda < 0) {
            elDeudaActual.style.color = '#4fc3f7';
        } else {
            elDeudaActual.style.color = '#4CAF50';
        }
    }

    function renderHistorial(historial) {
        elHistorialCount.textContent = historial.length;

        if (!historial.length) {
            elHistorialLista.innerHTML = `
                <div class="text-center py-4 texto-secundario">
                    <i class="bi bi-clock-history display-6 d-block mb-2 opacity-50"></i>
                    No hay pagos registrados aún.
                </div>
            `;
            return;
        }

        let html = '';
        historial.forEach(p => {
            let detalleVenta = '';
            if (p.venta) {
                detalleVenta = `
                    <div class="small mt-2 pt-2 border-top border-secondary">
                        <div class="d-flex justify-content-between flex-wrap gap-1">
                            <span class="text-warning fw-semibold">
                                <i class="bi bi-receipt"></i> Venta #${p.venta.id} (${esc(p.venta.fecha)})
                            </span>
                            <span class="texto-secundario">Total venta: ${esc(p.venta.total_fmt)}</span>
                        </div>
                        <div class="texto-secundario mt-1">${esc(p.venta.productos)}</div>
                    </div>
                `;
            } else if (p.observacion) {
                detalleVenta = `
                    <div class="small mt-2 pt-2 border-top border-secondary text-info">
                        <i class="bi bi-info-circle"></i> ${esc(p.observacion)}
                    </div>
                `;
            }

            const btnAnular = p.puede_anular
                ? `<button type="button" class="btn btn-outline-danger btn-sm px-2 py-0 btn-pd-anular"
                           data-pago-id="${p.id}" data-monto="${esc(p.monto_fmt)}" title="Anular pago">
                       <i class="bi bi-trash"></i>
                   </button>`
                : '';

            html += `
                <div class="p-3 rounded" style="background: var(--color-superficie-alt); border: 1px solid var(--color-borde);">
                    <div class="d-flex justify-content-between align-items-start gap-2">
                        <div>
                            <div class="fw-bold text-success fs-6">${esc(p.monto_fmt)}</div>
                            <div class="small texto-secundario">
                                <i class="bi bi-calendar3"></i> ${esc(p.fecha)} · por ${esc(p.registrado_por)}
                            </div>
                        </div>
                        <div class="d-flex align-items-center gap-2">
                            <span class="badge bg-secondary">${esc(p.forma_pago_display)}</span>
                            ${btnAnular}
                        </div>
                    </div>
                    ${detalleVenta}
                </div>
            `;
        });

        elHistorialLista.innerHTML = html;

        elHistorialLista.querySelectorAll('.btn-pd-anular').forEach(btn => {
            btn.addEventListener('click', async function () {
                const pagoId = this.getAttribute('data-pago-id');
                const montoTxt = this.getAttribute('data-monto');
                if (!confirm(`¿Seguro que querés anular este pago de ${montoTxt}? Se restaurará a la deuda del cliente.`)) {
                    return;
                }
                this.disabled = true;
                this.innerHTML = '<span class="spinner-border spinner-border-sm"></span>';

                try {
                    const resp = await fetch(`/pagos/${pagoId}/anular/`, {
                        method: 'POST',
                        headers: {
                            'X-CSRFToken': csrfToken,
                            'X-Requested-With': 'XMLHttpRequest',
                        },
                        credentials: 'same-origin',
                    });
                    const data = await resp.json();
                    if (!data.ok) {
                        alert(data.error || 'No se pudo anular el pago.');
                        this.disabled = false;
                        this.innerHTML = '<i class="bi bi-trash"></i>';
                        return;
                    }
                    huboCambios = true;
                    clienteActual.deuda = data.cliente.deuda;
                    clienteActual.deuda_fmt = data.cliente.deuda_fmt;
                    actualizarDeudaHeader(data.cliente.deuda, data.cliente.deuda_fmt);
                    renderHistorial(data.historial);
                } catch (err) {
                    console.error(err);
                    alert('Error de conexión al anular el pago.');
                    this.disabled = false;
                    this.innerHTML = '<i class="bi bi-trash"></i>';
                }
            });
        });
    }

    function renderRecibo(pago, cliente) {
        elReciboFecha.textContent = `Fecha: ${pago.fecha}`;
        elReciboMonto.textContent = pago.monto_fmt;
        elReciboForma.textContent = pago.forma_pago_display;
        elReciboUsuario.textContent = pago.registrado_por;
        elReciboAnterior.textContent = pago.deuda_anterior_fmt;
        elReciboNueva.textContent = pago.deuda_nueva_fmt;

        let appsHtml = '';
        (pago.aplicaciones || []).forEach(a => {
            if (a.tipo === 'venta') {
                appsHtml += `
                    <div class="p-2 rounded small" style="background: rgba(255,255,255,0.03); border: 1px solid var(--color-borde);">
                        <div class="d-flex justify-content-between gap-2">
                            <span class="fw-semibold text-warning">Venta #${a.venta_id} · ${esc(a.venta_fecha)}</span>
                            <span class="fw-bold text-success text-nowrap">${esc(a.monto_fmt)}</span>
                        </div>
                        <div class="texto-secundario">${esc(a.productos)}</div>
                    </div>
                `;
            } else {
                appsHtml += `
                    <div class="p-2 rounded small" style="background: rgba(13,202,240,0.08); border: 1px solid rgba(13,202,240,0.3);">
                        <div class="d-flex justify-content-between gap-2">
                            <span class="fw-semibold text-info">${esc(a.observacion)}</span>
                            <span class="fw-bold text-info text-nowrap">${esc(a.monto_fmt)}</span>
                        </div>
                    </div>
                `;
            }
        });
        elReciboAplicaciones.innerHTML = appsHtml;

        const waNum = normalizarWaPy(cliente.telefono);
        if (waNum) {
            const texto = `Hola ${cliente.nombre}, confirmamos tu pago en Comedor A.R.M. por ${pago.monto_fmt} (${pago.forma_pago_display}) el ${pago.fecha}. Saldo restante: ${pago.deuda_nueva_fmt}. ¡Gracias!`;
            elBtnWhatsApp.href = `https://wa.me/${waNum}?text=${encodeURIComponent(texto)}`;
            elBtnWhatsApp.style.display = 'inline-block';
        } else {
            elBtnWhatsApp.style.display = 'none';
        }

        elForm.style.display = 'none';
        elRecibo.style.display = 'block';
    }

    async function abrirModalCliente(clienteId) {
        huboCambios = false;
        clienteActual = null;
        limpiarError();
        elLoading.style.display = 'block';
        elContenido.style.display = 'none';
        elForm.style.display = 'block';
        elRecibo.style.display = 'none';
        elInputMonto.value = '';
        if (elTabCobrarBtn) {
            bootstrap.Tab.getOrCreateInstance(elTabCobrarBtn).show();
        }
        modal.show();

        try {
            const resp = await fetch(`/clientes/pagar/${clienteId}/datos/`, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
            });
            const data = await resp.json();
            if (!data.ok) throw new Error('Error al cargar datos');

            clienteActual = data.cliente;
            elTitulo.textContent = data.cliente.nombre;
            elSubtitulo.textContent = data.cliente.nombre_local || 'Sin local asignado';
            elBadgeTipo.textContent = data.cliente.tipo_pago;
            actualizarDeudaHeader(data.cliente.deuda, data.cliente.deuda_fmt);
            renderHistorial(data.historial);

            elLoading.style.display = 'none';
            elContenido.style.display = 'block';
            if (data.cliente.deuda > 0) {
                elInputMonto.value = Math.round(data.cliente.deuda);
            }
            setTimeout(() => elInputMonto.focus(), 150);
        } catch (err) {
            console.error(err);
            elLoading.innerHTML = '<div class="alert alert-danger mb-0">No se pudieron cargar los datos del cliente.</div>';
        }
    }

    // Delegación global de clic para cualquier botón con data-pagar-deuda-cliente-id
    document.addEventListener('click', function (e) {
        const btn = e.target.closest('[data-pagar-deuda-cliente-id]');
        if (!btn) return;
        e.preventDefault();
        const clienteId = btn.getAttribute('data-pagar-deuda-cliente-id');
        if (clienteId) abrirModalCliente(clienteId);
    });

    if (elBtnTodo) {
        elBtnTodo.addEventListener('click', function () {
            if (clienteActual && clienteActual.deuda > 0) {
                elInputMonto.value = Math.round(clienteActual.deuda);
                elInputMonto.focus();
            }
        });
    }
    if (elBtn50) {
        elBtn50.addEventListener('click', function () {
            if (clienteActual && clienteActual.deuda > 0) {
                elInputMonto.value = Math.round(clienteActual.deuda / 2);
                elInputMonto.focus();
            }
        });
    }

    if (elBtnOtroPago) {
        elBtnOtroPago.addEventListener('click', function () {
            limpiarError();
            elRecibo.style.display = 'none';
            elForm.style.display = 'block';
            elInputMonto.value = clienteActual && clienteActual.deuda > 0 ? Math.round(clienteActual.deuda) : '';
            elInputMonto.focus();
        });
    }

    elForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        if (!clienteActual) return;
        limpiarError();

        const monto = parseFloat(elInputMonto.value);
        if (isNaN(monto) || monto <= 0) {
            mostrarError('Ingresá un monto mayor a 0.');
            elInputMonto.focus();
            return;
        }

        const formaPago = elForm.querySelector('input[name="forma_pago"]:checked')?.value || 'EFECTIVO';
        const formData = new FormData();
        formData.append('csrfmiddlewaretoken', csrfToken);
        formData.append('monto', monto);
        formData.append('forma_pago', formaPago);

        elBtnSubmit.disabled = true;
        elBtnSubmit.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Registrando…';

        try {
            const resp = await fetch(`/clientes/pagar/${clienteActual.id}/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: formData,
                credentials: 'same-origin',
            });
            const data = await resp.json();
            if (!data.ok) {
                mostrarError(data.error || 'No se pudo registrar el pago.');
                return;
            }

            huboCambios = true;
            clienteActual = data.cliente;
            actualizarDeudaHeader(data.cliente.deuda, data.cliente.deuda_fmt);
            renderHistorial(data.historial);
            renderRecibo(data.pago, data.cliente);
        } catch (err) {
            console.error(err);
            mostrarError('Error de conexión al registrar el pago.');
        } finally {
            elBtnSubmit.disabled = false;
            elBtnSubmit.innerHTML = '<i class="bi bi-check-circle"></i> Registrar pago';
        }
    });

    // Al cerrar el modal, si hubo pagos o anulaciones, recargar para actualizar KPIs y tabla
    modalEl.addEventListener('hidden.bs.modal', function () {
        if (huboCambios) {
            window.location.reload();
        }
    });
});
