/* =========================================================
   Comedor A.R.M. - Buscador AJAX optimizado para Clientes
   - Sin recargar la página completa (fetch + DOMParser)
   - Cancela peticiones anteriores con AbortController
   - Mantiene foco, cursor y scroll intactos
   - Actualiza URL con history.replaceState
   ========================================================= */

document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('form-buscador-clientes');
    const inputBuscar = document.getElementById('input-buscar-clientes');
    const checkboxDeuda = document.getElementById('solo_con_deuda');
    const btnLimpiar = document.getElementById('btn-limpiar-buscar-clientes');
    const spinner = document.getElementById('spinner-buscar-clientes');

    if (!form || !inputBuscar) return;

    let timeoutId = null;
    let activeController = null;

    function actualizarBotonLimpiar() {
        if (btnLimpiar) {
            btnLimpiar.style.display = inputBuscar.value.trim() ? 'inline-block' : 'none';
        }
    }

    function construirUrl(page) {
        const params = new URLSearchParams();
        const q = inputBuscar.value.trim();
        if (q) params.set('buscar', q);
        if (checkboxDeuda && checkboxDeuda.checked) params.set('solo_con_deuda', '1');
        if (page && String(page) !== '1') params.set('page', page);
        const qs = params.toString();
        return window.location.pathname + (qs ? '?' + qs : '');
    }

    async function cargarResultados(url) {
        if (activeController) activeController.abort();
        activeController = new AbortController();

        if (spinner) spinner.style.display = 'inline-block';

        try {
            const resp = await fetch(url, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                signal: activeController.signal,
            });
            if (!resp.ok) return;

            const html = await resp.text();
            const doc = new DOMParser().parseFromString(html, 'text/html');

            ['clientes-kpis', 'clientes-tabla-wrapper', 'clientes-paginacion'].forEach(function (id) {
                const actual = document.getElementById(id);
                const nuevo = doc.getElementById(id);
                if (actual && nuevo) {
                    actual.innerHTML = nuevo.innerHTML;
                }
            });

            window.history.replaceState({}, '', url);
        } catch (err) {
            if (err.name !== 'AbortError') {
                console.error('Error buscando clientes:', err);
            }
        } finally {
            if (spinner) spinner.style.display = 'none';
        }
    }

    actualizarBotonLimpiar();

    inputBuscar.addEventListener('input', function () {
        actualizarBotonLimpiar();
        clearTimeout(timeoutId);
        timeoutId = setTimeout(function () {
            cargarResultados(construirUrl(1));
        }, 250);
    });

    inputBuscar.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') {
            e.preventDefault();
            clearTimeout(timeoutId);
            cargarResultados(construirUrl(1));
        }
    });

    if (checkboxDeuda) {
        checkboxDeuda.addEventListener('change', function () {
            clearTimeout(timeoutId);
            cargarResultados(construirUrl(1));
        });
    }

    if (btnLimpiar) {
        btnLimpiar.addEventListener('click', function () {
            inputBuscar.value = '';
            actualizarBotonLimpiar();
            clearTimeout(timeoutId);
            cargarResultados(construirUrl(1));
            inputBuscar.focus();
        });
    }

    // Interceptar clics en la paginación para mantener navegación sin recarga
    document.addEventListener('click', function (e) {
        const link = e.target.closest('#clientes-paginacion a.page-link');
        if (!link) return;
        e.preventDefault();
        cargarResultados(link.getAttribute('href'));
    });

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        clearTimeout(timeoutId);
        cargarResultados(construirUrl(1));
    });
});
