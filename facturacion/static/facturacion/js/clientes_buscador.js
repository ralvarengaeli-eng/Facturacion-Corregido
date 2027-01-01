/* =========================================================
   Comedor A.R.M. - Buscador instantáneo en cliente para Clientes
   - 0ms de latencia (sin peticiones de red, igual que Productos)
   - Filtra por nombre, local y teléfono (insensible a acentos)
   - Recalcula los 3 KPIs en vivo con formato Gs. 1.250.000
   ========================================================= */

document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('form-buscador-clientes');
    const inputBuscar = document.getElementById('input-buscar-clientes');
    const checkboxDeuda = document.getElementById('solo_con_deuda');
    const btnLimpiar = document.getElementById('btn-limpiar-buscar-clientes');
    const spinner = document.getElementById('spinner-buscar-clientes');
    const sinResultados = document.getElementById('clientes-sin-resultados');

    const kpiTotal = document.getElementById('kpi-clientes-total');
    const kpiConDeuda = document.getElementById('kpi-clientes-con-deuda');
    const kpiMontoDeuda = document.getElementById('kpi-clientes-monto-deuda');

    if (!inputBuscar) return;
    if (spinner) spinner.style.display = 'none';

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

    function filtrarClientes() {
        const q = normalizar(inputBuscar.value);
        const soloDeuda = checkboxDeuda ? checkboxDeuda.checked : false;

        if (btnLimpiar) {
            btnLimpiar.style.display = q ? 'inline-block' : 'none';
        }

        const filas = document.querySelectorAll('tr.cliente-item-row');
        const cards = document.querySelectorAll('.cliente-item-card');
        const sinResultadosMovil = document.getElementById('clientes-sin-resultados-movil');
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

        cards.forEach(function (card) {
            const nombre = normalizar(card.dataset.nombre);
            const local = normalizar(card.dataset.nombreLocal);
            const tel = normalizar(card.dataset.telefono);
            const deuda = parseFloat(card.dataset.deuda || '0') || 0;

            const coincideTexto = !q || nombre.includes(q) || local.includes(q) || tel.includes(q);
            const coincideDeuda = !soloDeuda || deuda > 0;
            card.style.display = (coincideTexto && coincideDeuda) ? '' : 'none';
        });

        if (kpiTotal) kpiTotal.textContent = visibles;
        if (kpiConDeuda) kpiConDeuda.textContent = conDeuda;
        if (kpiMontoDeuda) kpiMontoDeuda.textContent = formatearGs(totalDeuda);

        if (sinResultados) {
            sinResultados.style.display = (filas.length > 0 && visibles === 0) ? '' : 'none';
        }
        if (sinResultadosMovil) {
            sinResultadosMovil.style.display = (cards.length > 0 && visibles === 0) ? 'block' : 'none';
        }
    }

    inputBuscar.addEventListener('input', filtrarClientes);

    if (checkboxDeuda) {
        checkboxDeuda.addEventListener('change', filtrarClientes);
    }

    if (btnLimpiar) {
        btnLimpiar.addEventListener('click', function () {
            inputBuscar.value = '';
            filtrarClientes();
            inputBuscar.focus();
        });
    }

    if (form) {
        form.addEventListener('submit', function (e) {
            e.preventDefault();
            filtrarClientes();
        });
    }

    // Aplicar estado inicial si la URL ya traía ?buscar=... o ?solo_con_deuda=1
    filtrarClientes();
});
