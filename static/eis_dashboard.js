(function () {
    'use strict';

    const root = document.querySelector('[data-eis-dashboard]');
    if (!root) return;

    const periodInput = root.querySelector('[data-eis-period]');
    const refreshButton = root.querySelector('[data-eis-refresh]');
    const errorBox = root.querySelector('[data-eis-error]');
    const refreshState = root.querySelector('[data-eis-refresh-state]');
    const isAdmin = root.dataset.eisAdmin === '1';
    const currency = new Intl.NumberFormat('id-ID', {
        style: 'currency', currency: 'IDR', maximumFractionDigits: 0
    });
    const number = new Intl.NumberFormat('id-ID');

    function currentPeriod() {
        const now = new Date();
        return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
    }

    function escapeHtml(value) {
        return String(value ?? '').replace(/[&<>'"]/g, character => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#039;', '"': '&quot;'
        }[character]));
    }

    function setText(selector, value) {
        const element = root.querySelector(selector);
        if (element) element.textContent = value;
    }

    function showError(message) {
        errorBox.textContent = message;
        errorBox.hidden = false;
    }

    function clearError() {
        errorBox.textContent = '';
        errorBox.hidden = true;
    }

    function percentage(value) {
        return `${number.format(Number(value || 0))}%`;
    }

    function renderSummary(summary) {
        setText('[data-eis-kpi="target_pendapatan"]', currency.format(summary.target_pendapatan || 0));
        setText('[data-eis-kpi="aktual_pendapatan"]', currency.format(summary.aktual_pendapatan || 0));
        setText('[data-eis-kpi="capaian_pendapatan"]', percentage(summary.capaian_pendapatan));
        setText('[data-eis-kpi="rata_rata_skor"]', number.format(summary.rata_rata_skor || 0));
        setText('[data-eis-kpi-caption]', `${number.format(summary.cabang_perlu_perhatian || 0)} cabang perlu perhatian`);
    }

    function achievement(actual, target) {
        if (!Number(target)) return '-';
        return `${number.format(Math.min(120, Number(actual || 0) / Number(target) * 100))}%`;
    }

    function renderPerformance(rows) {
        const body = root.querySelector('[data-eis-performance]');
        if (!rows.length) {
            body.innerHTML = '<tr><td colspan="7" class="eis-empty">Belum ada data performa.</td></tr>';
            return;
        }
        body.innerHTML = rows.map(row => {
            const statusClass = row.kategori === 'Sangat Baik' ? 'good' :
                (row.kategori === 'Baik' ? 'okay' : 'attention');
            return `<tr>
                <td><strong>${escapeHtml(row.nama_cabang)}</strong></td>
                <td>${currency.format(row.aktual_pendapatan || 0)}<small>Target ${currency.format(row.target_pendapatan || 0)}</small><b>${achievement(row.aktual_pendapatan, row.target_pendapatan)}</b></td>
                <td>${number.format(row.aktual_transaksi || 0)}<small>Target ${number.format(row.target_transaksi || 0)}</small><b>${achievement(row.aktual_transaksi, row.target_transaksi)}</b></td>
                <td>${number.format(row.aktual_transaksi_selesai || 0)}<small>Target ${number.format(row.target_transaksi_selesai || 0)}</small><b>${achievement(row.aktual_transaksi_selesai, row.target_transaksi_selesai)}</b></td>
                <td>${percentage(row.aktual_pemenuhan_stok)}<small>Target ${percentage(row.target_pemenuhan_stok)}</small><b>${achievement(row.aktual_pemenuhan_stok, row.target_pemenuhan_stok)}</b></td>
                <td><strong>${number.format(row.skor_akhir || 0)}</strong></td>
                <td><span class="eis-status ${statusClass}">${escapeHtml(row.kategori)}</span></td>
            </tr>`;
        }).join('');
    }

    function renderBranches(branches, performance) {
        const select = root.querySelector('[data-eis-branch-select]');
        if (!select) return;
        const oldValue = select.value;
        select.innerHTML = branches.map(branch =>
            `<option value="${branch.id}">${escapeHtml(branch.nama)}</option>`
        ).join('');
        if (oldValue && branches.some(branch => String(branch.id) === oldValue)) select.value = oldValue;
        select.onchange = () => fillTargetForm(performance);
        fillTargetForm(performance);
    }

    function fillTargetForm(performance) {
        const form = root.querySelector('[data-eis-target-form]');
        if (!form) return;
        const branchId = form.elements.cabang_id.value;
        const row = performance.find(item => String(item.cabang_id) === String(branchId));
        form.elements.target_pendapatan.value = row ? Number(row.target_pendapatan || 0) : '';
        form.elements.target_transaksi.value = row ? Number(row.target_transaksi || 0) : '';
        form.elements.target_transaksi_selesai.value = row ? Number(row.target_transaksi_selesai || 0) : '';
        form.elements.target_pemenuhan_stok.value = row ? Number(row.target_pemenuhan_stok || 0) : '';
    }

    function productivityDefault(candidates) {
        const max = Math.max(...candidates.map(item => Number(item.aktivitas_sistem || 0)), 1);
        return item => Math.round((Number(item.aktivitas_sistem || 0) / max) * 100);
    }

    function renderRatings(candidates) {
        const body = root.querySelector('[data-eis-ratings]');
        if (!candidates.length) {
            body.innerHTML = `<tr><td colspan="${isAdmin ? 4 : 9}" class="eis-empty">Belum ada karyawan aktif pada cakupan ini.</td></tr>`;
            return;
        }
        const defaultProductivity = productivityDefault(candidates);
        if (isAdmin) {
            body.innerHTML = candidates.map(candidate => `<tr>
                <td><strong>${escapeHtml(candidate.nama_karyawan)}</strong><small>${escapeHtml(candidate.cabang || '')}</small></td>
                <td>${escapeHtml(candidate.jabatan || '-')}</td>
                <td>${number.format(candidate.aktivitas_sistem || 0)}</td>
                <td><strong>${number.format(defaultProductivity(candidate))}/100</strong></td>
            </tr>`).join('');
            return;
        }
        body.innerHTML = candidates.map(candidate => {
            const rating = candidate.rating || {};
            const locked = rating.status === 'disetujui';
            const productivity = rating.nilai_produktivitas ?? defaultProductivity(candidate);
            const quality = rating.nilai_kualitas ?? '';
            const discipline = rating.nilai_kedisiplinan ?? '';
            const service = rating.nilai_pelayanan ?? '';
            const action = locked ? (isAdmin ? `<button type="button" class="eis-button" data-approve-id="${rating.id}" disabled>Disetujui</button>` : '<span class="eis-status good">Disetujui</span>') :
                `<button type="button" class="eis-button button-success" data-save-rating="${candidate.employee_id}">Simpan</button>${isAdmin && rating.id ? `<button type="button" class="eis-button" data-approve-id="${rating.id}">Setujui</button>` : ''}`;
            return `<tr data-rating-row="${candidate.employee_id}">
                <td><strong>${escapeHtml(candidate.nama_karyawan)}</strong><small>${escapeHtml(candidate.cabang || '')}</small></td>
                <td>${escapeHtml(candidate.jabatan || '-')}</td>
                <td>${number.format(candidate.aktivitas_sistem || 0)}</td>
                <td><input type="number" min="0" max="100" step="0.01" data-rating-field="nilai_produktivitas" value="${productivity}" ${locked ? 'disabled' : ''}></td>
                <td><input type="number" min="0" max="100" step="0.01" data-rating-field="nilai_kualitas" value="${quality}" ${locked ? 'disabled' : ''}></td>
                <td><input type="number" min="0" max="100" step="0.01" data-rating-field="nilai_kedisiplinan" value="${discipline}" ${locked ? 'disabled' : ''}></td>
                <td><input type="number" min="0" max="100" step="0.01" data-rating-field="nilai_pelayanan" value="${service}" ${locked ? 'disabled' : ''}></td>
                <td><strong>${rating.nilai_akhir == null ? '-' : number.format(rating.nilai_akhir)}</strong></td>
                <td class="eis-actions">${action}</td>
            </tr>`;
        }).join('');

        body.querySelectorAll('[data-save-rating]').forEach(button => {
            button.addEventListener('click', () => saveRating(button.dataset.saveRating));
        });
        body.querySelectorAll('[data-approve-id]').forEach(button => {
            button.addEventListener('click', () => approveRating(button.dataset.approveId));
        });
    }

    async function saveRating(employeeId) {
        const row = root.querySelector(`[data-rating-row="${employeeId}"]`);
        const payload = { period: periodInput.value, employee_id: Number(employeeId) };
        row.querySelectorAll('[data-rating-field]').forEach(input => {
            payload[input.dataset.ratingField] = input.value;
        });
        await send('/api/eis/rating-karyawan', payload);
        await loadDashboard(false);
    }

    async function approveRating(ratingId) {
        await send(`/api/eis/rating-karyawan/${ratingId}/setujui`, {}, 'POST');
        await loadDashboard(false);
    }

    async function send(url, payload, method = 'POST') {
        const response = await fetch(url, {
            method,
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: method === 'GET' ? undefined : JSON.stringify(payload)
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Permintaan gagal diproses.');
        return result;
    }

    async function saveTarget(event) {
        event.preventDefault();
        const form = event.currentTarget;
        const payload = { period: periodInput.value };
        new FormData(form).forEach((value, key) => { payload[key] = value; });
        await send('/api/eis/target-bulanan', payload);
        await loadDashboard(false);
    }

    async function loadDashboard(refresh) {
        clearError();
        if (refreshButton) refreshButton.disabled = true;
        refreshState.textContent = 'Memuat data...';
        try {
            const query = new URLSearchParams({ period: periodInput.value, refresh: refresh ? '1' : '0' });
            const response = await fetch(`/api/eis/dashboard?${query}`, { credentials: 'same-origin' });
            const payload = await response.json();
            if (!response.ok) throw new Error(payload.error || 'Dashboard EIS gagal dimuat.');
            renderSummary(payload.summary || {});
            renderBranches(payload.branches || [], payload.performance || []);
            renderPerformance(payload.performance || []);
            renderRatings(payload.rating_candidates || []);
            renderTopProducts(payload.top_products || []);
            refreshState.textContent = payload.meta && payload.meta.last_refresh ? `Diperbarui ${payload.meta.last_refresh}` : 'Belum disinkronkan';
        } catch (error) {
            showError(error.message);
            refreshState.textContent = 'Gagal memuat data';
        } finally {
            if (refreshButton) refreshButton.disabled = false;
        }
    }

    function renderTopProducts(products) {
        const container = root.querySelector('[data-eis-top-products]');
        if (!container) return;
        if (!products.length) {
            container.innerHTML = '<div class="eis-empty">Belum ada produk terjual pada rentang ini.</div>';
            return;
        }
        const max = Math.max(...products.map(item => Number(item.jumlah_terjual) || 0), 1);
        container.innerHTML = products.map(item => {
            const width = Math.max(5, Number(item.jumlah_terjual || 0) / max * 100);
            return `<div class="mis-bar-row">
                <div class="mis-bar-label"><span>${escapeHtml(item.nama)}</span><strong>${number.format(item.jumlah_terjual || 0)} unit</strong></div>
                <div class="mis-bar-track"><span style="width:${width}%"></span></div>
                <small>${currency.format(item.pendapatan || 0)}</small>
            </div>`;
        }).join('');
    }

    async function loadManagerDashboard() {
        const startInput = root.querySelector('[data-eis-start-date]');
        const endInput = root.querySelector('[data-eis-end-date]');
        const applyButton = root.querySelector('[data-eis-range-apply]');
        clearError();
        applyButton.disabled = true;
        refreshState.textContent = 'Memuat data...';
        try {
            const query = new URLSearchParams({
                start_date: startInput.value,
                end_date: endInput.value
            });
            const response = await fetch(`/api/eis/manager-dashboard?${query}`, {
                credentials: 'same-origin'
            });
            const payload = await response.json();
            if (!response.ok) throw new Error(payload.error || 'Dashboard EIS gagal dimuat.');
            renderTopProducts(payload.top_products || []);
            const cashiers = payload.cashiers || [];
            const body = root.querySelector('[data-eis-cashiers]');
            body.innerHTML = cashiers.length ? cashiers.map(item => `<tr>
                <td>${escapeHtml(item.nama_karyawan)}</td>
                <td>${number.format(item.jumlah_transaksi || 0)}</td>
                <td>${number.format(item.transaksi_selesai || 0)}</td>
                <td>${currency.format(item.total_penjualan || 0)}</td>
            </tr>`).join('') : '<tr><td colspan="4" class="eis-empty">Belum ada kasir aktif di cabang ini.</td></tr>';
            refreshState.textContent = `Periode ${payload.filters.start_date} – ${payload.filters.end_date}`;
        } catch (error) {
            showError(error.message);
            refreshState.textContent = 'Gagal memuat data';
        } finally {
            applyButton.disabled = false;
        }
    }

    if (!isAdmin) {
        const end = new Date();
        const start = new Date(end);
        start.setDate(start.getDate() - 29);
        const localDate = value => [
            value.getFullYear(), String(value.getMonth() + 1).padStart(2, '0'),
            String(value.getDate()).padStart(2, '0')
        ].join('-');
        root.querySelector('[data-eis-start-date]').value = localDate(start);
        root.querySelector('[data-eis-end-date]').value = localDate(end);
        root.querySelector('[data-eis-range-apply]').addEventListener('click', loadManagerDashboard);
        loadManagerDashboard();
        return;
    }

    periodInput.value = currentPeriod();
    if (refreshButton) refreshButton.addEventListener('click', () => loadDashboard(true));
    periodInput.addEventListener('change', () => loadDashboard(true));
    const targetForm = root.querySelector('[data-eis-target-form]');
    if (targetForm) targetForm.addEventListener('submit', event => {
        saveTarget(event).catch(error => showError(error.message));
    });
    loadDashboard(true);
})();
