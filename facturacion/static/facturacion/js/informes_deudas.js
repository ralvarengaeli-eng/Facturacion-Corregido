/* =========================================================
   Comedor A.R.M. - Informe de deudas (filtrado instantáneo 0ms)
   - Sin recargar la página al escribir ni al activar "Solo con deuda"
   - Recalcula KPIs y TOTAL GENERAL en vivo (formato Gs. 1.250.000)
   - Actualiza automáticamente el enlace de "Descargar PDF" y la URL
   ========================================================= */

document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('form-filtros-deudas');
    const inputBuscar = document.getElementById('input-buscar-deudas');
    const checkboxDeuda = document.getElementById('solo_con_deuda');
    const btnDescargarPdf = document.getElementById('btn-descargar-pdf');
    const btnLimpiar = document.getElementById('btn-limpiar-buscar-deudas');
    const sinResultados = document.getElementById('deudas-sin-resultados');

    const kpiConDeuda = document.getElementById('kpi-deudas-con-deuda');
    const kpiMontoTotal = document.getElementById('kpi-deudas-monto-total');
    const totalGeneral = document.getElementById('deudas-total-general');

    const pdfBaseUrl = btnDescargarPdf ? btnDescargarPdf.getAttribute('href').split('?')[0] : '';

    function normalizar(texto) {
        return (texto || '')
            .toLowerCase()
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .trim();
    }

    function formatearGs(numero) {
        const entero = Math.round(numero || 0);
        return 'Gs. ' + entero.toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    }

    function aplicarFiltros() {
        const qRaw = inputBuscar ? inputBuscar.value.trim() : '';
        const q = normalizar(qRaw);
        const soloDeuda = checkboxDeuda ? checkboxDeuda.checked : false;

        if (btnLimpiar) {
            btnLimpiar.style.display = q ? 'inline-block' : 'none';
        }

        const filas = document.querySelectorAll('tr.deuda-item-row');
        let visibles = 0;
        let conDeuda = 0;
        let totalDeuda = 0;

        filas.forEach(function (fila) {
            const nombre = normalizar(fila.dataset.nombre);
            const local = normalizar(fila.dataset.nombreLocal);
            const tel = normalizar(fila.dataset.telefono);
            const deuda = parseFloat(fila.dataset.deuda || '0') || 0;

            const coincideTexto = !q || nombre.includes(q) || local.includes(q) || tel.includes(q);
            const coincideDeuda = !soloDeuda || deuda > 0;
            const mostrar = coincideTexto && coincideDeuda;

            fila.style.display = mostrar ? '' : 'none';
            if (mostrar) {
                visibles++;
                if (deuda > 0) {
                    conDeuda++;
                    totalDeuda += deuda;
                }
            }
        });

        if (kpiConDeuda) kpiConDeuda.textContent = conDeuda;
        if (kpiMontoTotal) kpiMontoTotal.textContent = formatearGs(totalDeuda);
        if (totalGeneral) totalGeneral.textContent = formatearGs(totalDeuda);

        if (sinResultados) {
            sinResultados.style.display = (filas.length > 0 && visibles === 0) ? '' : 'none';
        }

        // Mantener sincronizados el link del PDF y la URL sin recargar
        const params = new URLSearchParams();
        if (qRaw) params.set('buscar', qRaw);
        if (soloDeuda) params.set('solo_con_deuda', '1');
        const qs = params.toString();

        if (btnDescargarPdf && pdfBaseUrl) {
            btnDescargarPdf.setAttribute('href', pdfBaseUrl + (qs ? '?' + qs : ''));
        }
        window.history.replaceState({}, '', window.location.pathname + (qs ? '?' + qs : ''));
    }

    if (checkboxDeuda) {
        checkboxDeuda.addEventListener('change', aplicarFiltros);
    }

    if (inputBuscar) {
        inputBuscar.addEventListener('input', aplicarFiltros);
        inputBuscar.addEventListener('keydown', function (e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                aplicarFiltros();
            }
        });
    }

    if (btnLimpiar && inputBuscar) {
        btnLimpiar.addEventListener('click', function () {
            inputBuscar.value = '';
            aplicarFiltros();
            inputBuscar.focus();
        });
    }

    if (form) {
        form.addEventListener('submit', function (e) {
            e.preventDefault();
            aplicarFiltros();
        });
    }

    // Aplicar estado inicial si la URL ya traía filtros
    aplicarFiltros();
});
