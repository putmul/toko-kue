"""Executive Information System read model and monthly performance scoring."""

from calendar import monthrange
from datetime import date

from model.database import get_connection, get_eis_connection
from service.mis import get_top_products, refresh_mis_data


PERFORMANCE_WEIGHTS = {
    "pendapatan": 0.40,
    "transaksi": 0.25,
    "selesai": 0.20,
    "stok": 0.15,
}


def _period_bounds(period):
    """Return the first and last date for a YYYY-MM period."""
    try:
        year, month = (int(part) for part in str(period).split("-"))
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
    except (TypeError, ValueError):
        raise ValueError("Periode harus menggunakan format YYYY-MM.") from None
    return start, end


def _period_value(period):
    return _period_bounds(period)[0]


def _number(value):
    return float(value or 0)


def _integer(value):
    return int(value or 0)


def _achievement(actual, target):
    if not target or float(target) <= 0:
        return 0.0
    return min(120.0, (_number(actual) / _number(target)) * 100)


def _category(score, has_target):
    if not has_target:
        return "Belum Ada Target"
    if score >= 100:
        return "Sangat Baik"
    if score >= 85:
        return "Baik"
    if score >= 70:
        return "Cukup"
    return "Perlu Perbaikan"


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _rating_value(value, field):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} harus berupa angka.") from None
    if number < 0 or number > 100:
        raise ValueError(f"{field} harus berada di antara 0 dan 100.")
    return round(number, 2)


def _source_branches(cabang_id=None):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT id, nama
            FROM cabang
            WHERE status = 'aktif'
        """
        params = []
        if cabang_id is not None:
            query += " AND id = %s"
            params.append(cabang_id)
        query += " ORDER BY nama"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def _source_employee(employee_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT e.id, e.cabang_id, e.jabatan, e.status,
                   u.nama, c.nama AS cabang
            FROM employee e
            JOIN users u ON u.id = e.user_id
            LEFT JOIN cabang c ON c.id = e.cabang_id
            WHERE e.id = %s AND e.status = 'aktif'
        """, (employee_id,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def _load_weights(connection):
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT kode, bobot
            FROM eis_parameter_bobot
            WHERE aktif = 1
        """)
        values = {row["kode"]: _number(row["bobot"]) for row in cursor.fetchall()}
        if set(PERFORMANCE_WEIGHTS).issubset(values):
            return values
        return PERFORMANCE_WEIGHTS.copy()
    finally:
        cursor.close()


def _calculate_score(achievements, targets, weights):
    weighted = 0.0
    total_weight = 0.0
    for key in PERFORMANCE_WEIGHTS:
        if _number(targets.get(key)) > 0:
            weighted += achievements.get(key, 0.0) * weights.get(key, 0.0)
            total_weight += weights.get(key, 0.0)
    return round(weighted / total_weight, 2) if total_weight else 0.0


def refresh_eis_data(period=None):
    """Build the monthly EIS branch-performance read model.

    Operational data remains read-only. The existing MIS refresh is run first,
    then its daily aggregates are copied into the separate EIS database.
    """
    period = period or date.today().strftime("%Y-%m")
    start_date, end_date = _period_bounds(period)
    period_date = start_date

    refresh_mis_data()
    source_connection = get_connection()
    eis_connection = get_eis_connection()
    source_cursor = source_connection.cursor(dictionary=True)
    eis_cursor = eis_connection.cursor(dictionary=True)
    etl_id = None

    try:
        eis_cursor.execute("""
            INSERT INTO eis_etl_log (periode, status, pesan)
            VALUES (%s, 'gagal', 'Proses sedang berjalan')
        """, (period_date,))
        etl_id = eis_cursor.lastrowid

        source_cursor.execute("""
            SELECT c.id AS cabang_id, c.nama AS nama_cabang,
                   COALESCE(SUM(m.pendapatan_berhasil), 0) AS aktual_pendapatan,
                   COALESCE(SUM(m.transaksi_berhasil), 0) AS aktual_transaksi,
                   COALESCE(SUM(m.transaksi_selesai), 0) AS aktual_transaksi_selesai
            FROM cabang c
            LEFT JOIN mis_penjualan_harian m
              ON m.cabang_id = c.id
             AND m.tanggal BETWEEN %s AND %s
            WHERE c.status = 'aktif'
            GROUP BY c.id, c.nama
            ORDER BY c.nama
        """, (start_date, end_date))
        branches = source_cursor.fetchall()

        source_cursor.execute("""
            SELECT cabang_id,
                   COALESCE(SUM(jumlah_request), 0) AS jumlah_request,
                   COALESCE(SUM(request_selesai), 0) AS request_selesai
            FROM mis_permintaan_stok_harian
            WHERE tanggal BETWEEN %s AND %s
            GROUP BY cabang_id
        """, (start_date, end_date))
        request_by_branch = {
            row["cabang_id"]: row for row in source_cursor.fetchall()
        }

        eis_cursor.execute("""
            SELECT *
            FROM eis_target_bulanan
            WHERE periode = %s
        """, (period_date,))
        targets = {row["cabang_id"]: row for row in eis_cursor.fetchall()}
        weights = _load_weights(eis_connection)

        for branch in branches:
            branch_id = branch["cabang_id"]
            target = targets.get(branch_id, {})
            requests = request_by_branch.get(branch_id, {})
            aktual_pemenuhan_stok = (
                _number(requests.get("request_selesai"))
                / _number(requests.get("jumlah_request")) * 100
                if _number(requests.get("jumlah_request")) else 0
            )

            target_values = {
                "pendapatan": target.get("target_pendapatan", 0),
                "transaksi": target.get("target_transaksi", 0),
                "selesai": target.get("target_transaksi_selesai", 0),
                "stok": target.get("target_pemenuhan_stok", 0),
            }
            actual_values = {
                "pendapatan": branch["aktual_pendapatan"],
                "transaksi": branch["aktual_transaksi"],
                "selesai": branch["aktual_transaksi_selesai"],
                "stok": aktual_pemenuhan_stok,
            }
            achievements = {
                key: _achievement(actual_values[key], target_values[key])
                for key in target_values
            }
            score = _calculate_score(achievements, target_values, weights)
            has_target = any(_number(value) > 0 for value in target_values.values())

            eis_cursor.execute("""
                INSERT INTO eis_performa_cabang_bulanan (
                    periode, cabang_id, nama_cabang,
                    target_pendapatan, aktual_pendapatan, capaian_pendapatan,
                    target_transaksi, aktual_transaksi, capaian_transaksi,
                    target_transaksi_selesai, aktual_transaksi_selesai,
                    capaian_transaksi_selesai, target_pemenuhan_stok,
                    aktual_pemenuhan_stok, capaian_pemenuhan_stok,
                    skor_akhir, kategori, dihitung_pada
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, NOW()
                )
                ON DUPLICATE KEY UPDATE
                    nama_cabang = VALUES(nama_cabang),
                    target_pendapatan = VALUES(target_pendapatan),
                    aktual_pendapatan = VALUES(aktual_pendapatan),
                    capaian_pendapatan = VALUES(capaian_pendapatan),
                    target_transaksi = VALUES(target_transaksi),
                    aktual_transaksi = VALUES(aktual_transaksi),
                    capaian_transaksi = VALUES(capaian_transaksi),
                    target_transaksi_selesai = VALUES(target_transaksi_selesai),
                    aktual_transaksi_selesai = VALUES(aktual_transaksi_selesai),
                    capaian_transaksi_selesai = VALUES(capaian_transaksi_selesai),
                    target_pemenuhan_stok = VALUES(target_pemenuhan_stok),
                    aktual_pemenuhan_stok = VALUES(aktual_pemenuhan_stok),
                    capaian_pemenuhan_stok = VALUES(capaian_pemenuhan_stok),
                    skor_akhir = VALUES(skor_akhir),
                    kategori = VALUES(kategori),
                    dihitung_pada = NOW()
            """, (
                period_date, branch_id, branch["nama_cabang"],
                target_values["pendapatan"], actual_values["pendapatan"], achievements["pendapatan"],
                target_values["transaksi"], actual_values["transaksi"], achievements["transaksi"],
                target_values["selesai"], actual_values["selesai"], achievements["selesai"],
                target_values["stok"], actual_values["stok"], achievements["stok"],
                score, _category(score, has_target),
            ))

        eis_cursor.execute("""
            UPDATE eis_etl_log
            SET status = 'berhasil', selesai_pada = NOW(),
                jumlah_cabang = %s, pesan = 'Data EIS berhasil diperbarui.'
            WHERE id = %s
        """, (len(branches), etl_id))
        eis_connection.commit()
        return {"periode": period, "jumlah_cabang": len(branches)}
    except Exception:
        eis_connection.rollback()
        raise
    finally:
        source_cursor.close()
        eis_cursor.close()
        source_connection.close()
        eis_connection.close()


def get_eis_dashboard(period, cabang_id=None):
    start_date, _ = _period_bounds(period)
    connection = get_eis_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT *
            FROM eis_performa_cabang_bulanan
            WHERE periode = %s
        """
        params = [start_date]
        if cabang_id is not None:
            query += " AND cabang_id = %s"
            params.append(cabang_id)
        query += " ORDER BY skor_akhir DESC, nama_cabang"
        cursor.execute(query, params)
        performance = cursor.fetchall()

        rating_query = """
            SELECT id, periode, employee_id, cabang_id, nama_karyawan,
                   jabatan, aktivitas_sistem, nilai_produktivitas,
                   nilai_kualitas, nilai_kedisiplinan, nilai_pelayanan,
                   nilai_akhir, catatan, status, diperbarui_pada
            FROM eis_rating_karyawan
            WHERE periode = %s
        """
        rating_params = [start_date]
        if cabang_id is not None:
            rating_query += " AND cabang_id = %s"
            rating_params.append(cabang_id)
        rating_query += " ORDER BY nilai_akhir DESC, nama_karyawan"
        cursor.execute(rating_query, rating_params)
        ratings = cursor.fetchall()

        cursor.execute("""
            SELECT selesai_pada
            FROM eis_etl_log
            WHERE status = 'berhasil'
            ORDER BY selesai_pada DESC
            LIMIT 1
        """)
        last_refresh = cursor.fetchone()
    finally:
        cursor.close()
        connection.close()

    branches = _source_branches(cabang_id)
    top_products = get_top_products(
        start_date, _period_bounds(period)[1], cabang_id
    )
    candidates = get_rating_candidates(period, cabang_id)
    rating_by_employee = {row["employee_id"]: row for row in ratings}
    for candidate in candidates:
        candidate["rating"] = rating_by_employee.get(candidate["employee_id"])

    total_target = sum(_number(row["target_pendapatan"]) for row in performance)
    total_actual = sum(_number(row["aktual_pendapatan"]) for row in performance)
    target_achievement = (
        total_actual / total_target * 100 if total_target else 0
    )
    scores = [_number(row["skor_akhir"]) for row in performance if row["kategori"] != "Belum Ada Target"]
    below_target = sum(1 for row in performance if row["kategori"] in ("Cukup", "Perlu Perbaikan"))

    def serialize(row):
        if isinstance(row, dict):
            result = {
                key: serialize(value) for key, value in row.items()
            }
            return result
        if isinstance(row, list):
            return [serialize(value) for value in row]
        if hasattr(row, "isoformat"):
            return row.isoformat()
        return row

    return {
        "filters": {"period": period, "cabang_id": cabang_id},
        "summary": {
            "target_pendapatan": total_target,
            "aktual_pendapatan": total_actual,
            "capaian_pendapatan": round(target_achievement, 2),
            "rata_rata_skor": round(sum(scores) / len(scores), 2) if scores else 0,
            "cabang_perlu_perhatian": below_target,
        },
        "branches": branches,
        "top_products": [serialize(row) for row in top_products],
        "performance": [serialize(row) for row in performance],
        "ratings": [serialize(row) for row in ratings],
        "rating_candidates": [serialize(row) for row in candidates],
        "meta": {"last_refresh": _iso(last_refresh["selesai_pada"]) if last_refresh else None},
    }


def get_manager_eis_dashboard(start_date, end_date, cabang_id):
    """Return operational product and cashier stats for a manager's branch."""
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT p.id AS produk_id, p.nama,
                   SUM(dt.jumlah) AS jumlah_terjual,
                   SUM(dt.subtotal) AS pendapatan
            FROM transaksi t
            JOIN detail_transaksi dt ON dt.transaksi_id = t.id
            JOIN produk p ON p.id = dt.produk_id
            LEFT JOIN rekap_transaksi r ON r.transaksi_id = t.id
            WHERE t.cabang_id = %s
              AND DATE(t.tanggal) BETWEEN %s AND %s
              AND t.status = 'selesai'
              AND COALESCE(r.status_rekap, 'berhasil') = 'berhasil'
            GROUP BY p.id, p.nama
            ORDER BY jumlah_terjual DESC, pendapatan DESC
            LIMIT 10
        """, (cabang_id, start_date, end_date))
        top_products = cursor.fetchall()

        cursor.execute("""
            SELECT e.id AS employee_id, u.nama AS nama_karyawan,
                   COUNT(t.id) AS jumlah_transaksi,
                   SUM(CASE WHEN t.status = 'selesai' THEN 1 ELSE 0 END)
                       AS transaksi_selesai,
                   COALESCE(SUM(CASE
                       WHEN t.status = 'selesai'
                        AND COALESCE(r.status_rekap, 'berhasil') = 'berhasil'
                       THEN t.total_harga ELSE 0
                   END), 0) AS total_penjualan
            FROM employee e
            JOIN users u ON u.id = e.user_id
            LEFT JOIN transaksi t
              ON t.kasir_id = e.id
             AND DATE(t.tanggal) BETWEEN %s AND %s
            LEFT JOIN rekap_transaksi r ON r.transaksi_id = t.id
            WHERE e.cabang_id = %s
              AND e.status = 'aktif'
              AND e.jabatan = 'kasir'
            GROUP BY e.id, u.nama
            ORDER BY total_penjualan DESC, u.nama
        """, (start_date, end_date, cabang_id))
        cashiers = cursor.fetchall()
        return {
            "top_products": [{
                "produk_id": row["produk_id"],
                "nama": row["nama"],
                "jumlah_terjual": _integer(row["jumlah_terjual"]),
                "pendapatan": _number(row["pendapatan"]),
            } for row in top_products],
            "cashiers": [{
                "employee_id": row["employee_id"],
                "nama_karyawan": row["nama_karyawan"],
                "jumlah_transaksi": _integer(row["jumlah_transaksi"]),
                "transaksi_selesai": _integer(row["transaksi_selesai"]),
                "total_penjualan": _number(row["total_penjualan"]),
            } for row in cashiers],
        }
    finally:
        cursor.close()
        connection.close()


def get_rating_candidates(period, cabang_id=None):
    start_date, end_date = _period_bounds(period)
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        query = """
            SELECT e.id AS employee_id, u.nama AS nama_karyawan,
                   e.jabatan, e.cabang_id, c.nama AS cabang,
                   COUNT(DISTINCT r.id) + COUNT(DISTINCT ps.id) +
                   COUNT(DISTINCT pb.id) + COUNT(DISTINCT ds.id) AS aktivitas_sistem
            FROM employee e
            JOIN users u ON u.id = e.user_id
            LEFT JOIN cabang c ON c.id = e.cabang_id
            LEFT JOIN rekap_transaksi r
              ON r.employee_id = e.id
             AND DATE(r.tanggal_rekap) BETWEEN %s AND %s
            LEFT JOIN permintaan_stok ps
              ON ps.employee_id = e.id
             AND DATE(ps.tanggal) BETWEEN %s AND %s
            LEFT JOIN pembelian pb
              ON pb.employee_id = e.id
             AND DATE(pb.tanggal) BETWEEN %s AND %s
            LEFT JOIN distribusi_stok ds
              ON ds.employee_id = e.id
             AND DATE(ds.tanggal) BETWEEN %s AND %s
            WHERE e.status = 'aktif'
              AND LOWER(e.jabatan) NOT IN ('admin', 'administrator', 'kasir')
              AND LOWER(u.role) NOT IN ('admin', 'administrator', 'kasir')
        """
        params = [start_date, end_date] * 4
        if cabang_id is not None:
            query += " AND e.cabang_id = %s"
            params.append(cabang_id)
        query += " GROUP BY e.id, u.nama, e.jabatan, e.cabang_id, c.nama ORDER BY u.nama"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def upsert_target(period, cabang_id, values, user_id):
    period_date = _period_value(period)
    branch = _source_branches(int(cabang_id))
    if not branch:
        raise ValueError("Cabang tidak ditemukan atau tidak aktif.")

    fields = {
        "target_pendapatan": float(values.get("target_pendapatan", 0)),
        "target_transaksi": int(values.get("target_transaksi", 0)),
        "target_transaksi_selesai": int(values.get("target_transaksi_selesai", 0)),
        "target_pemenuhan_stok": float(values.get("target_pemenuhan_stok", 0)),
    }
    if any(value < 0 for value in fields.values()):
        raise ValueError("Target tidak boleh bernilai negatif.")
    if fields["target_pemenuhan_stok"] > 100:
        raise ValueError("Target pemenuhan stok maksimal 100%.")

    connection = get_eis_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            INSERT INTO eis_target_bulanan (
                periode, cabang_id, nama_cabang, target_pendapatan,
                target_transaksi, target_transaksi_selesai,
                target_pemenuhan_stok, dibuat_oleh
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                nama_cabang = VALUES(nama_cabang),
                target_pendapatan = VALUES(target_pendapatan),
                target_transaksi = VALUES(target_transaksi),
                target_transaksi_selesai = VALUES(target_transaksi_selesai),
                target_pemenuhan_stok = VALUES(target_pemenuhan_stok),
                dibuat_oleh = VALUES(dibuat_oleh)
        """, (
            period_date, int(cabang_id), branch[0]["nama"],
            fields["target_pendapatan"], fields["target_transaksi"],
            fields["target_transaksi_selesai"], fields["target_pemenuhan_stok"],
            user_id,
        ))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
    return {"periode": period, "cabang_id": int(cabang_id), **fields}


def upsert_rating(period, employee_id, values, user_id):
    period_date = _period_value(period)
    employee = _source_employee(int(employee_id))
    if not employee:
        raise ValueError("Karyawan tidak ditemukan atau tidak aktif.")

    productivity = _rating_value(values.get("nilai_produktivitas"), "Nilai produktivitas")
    quality = _rating_value(values.get("nilai_kualitas"), "Nilai kualitas")
    discipline = _rating_value(values.get("nilai_kedisiplinan"), "Nilai kedisiplinan")
    service = _rating_value(values.get("nilai_pelayanan"), "Nilai pelayanan")
    final_score = round(
        productivity * 0.40 + quality * 0.25 + discipline * 0.20 + service * 0.15,
        2,
    )
    activity = get_rating_candidates(period, employee["cabang_id"])
    activity_by_employee = {
        row["employee_id"]: row["aktivitas_sistem"] for row in activity
    }

    connection = get_eis_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            SELECT status
            FROM eis_rating_karyawan
            WHERE periode = %s AND employee_id = %s
        """, (period_date, employee_id))
        existing = cursor.fetchone()
        if existing and existing[0] == "disetujui":
            raise ValueError("Rating yang sudah disetujui tidak dapat diubah.")

        cursor.execute("""
            INSERT INTO eis_rating_karyawan (
                periode, employee_id, cabang_id, nama_karyawan, jabatan,
                aktivitas_sistem, nilai_produktivitas, nilai_kualitas,
                nilai_kedisiplinan, nilai_pelayanan, nilai_akhir, catatan,
                dinilai_oleh, status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'draft')
            ON DUPLICATE KEY UPDATE
                cabang_id = VALUES(cabang_id),
                nama_karyawan = VALUES(nama_karyawan),
                jabatan = VALUES(jabatan),
                aktivitas_sistem = VALUES(aktivitas_sistem),
                nilai_produktivitas = VALUES(nilai_produktivitas),
                nilai_kualitas = VALUES(nilai_kualitas),
                nilai_kedisiplinan = VALUES(nilai_kedisiplinan),
                nilai_pelayanan = VALUES(nilai_pelayanan),
                nilai_akhir = VALUES(nilai_akhir),
                catatan = VALUES(catatan),
                dinilai_oleh = VALUES(dinilai_oleh),
                status = 'draft'
        """, (
            period_date, int(employee_id), employee["cabang_id"], employee["nama"],
            employee["jabatan"], activity_by_employee.get(int(employee_id), 0),
            productivity, quality, discipline, service, final_score,
            str(values.get("catatan") or "").strip() or None, user_id,
        ))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
    return {"employee_id": int(employee_id), "nilai_akhir": final_score, "status": "draft"}


def approve_rating(rating_id):
    connection = get_eis_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute("""
            UPDATE eis_rating_karyawan
            SET status = 'disetujui'
            WHERE id = %s
        """, (rating_id,))
        if cursor.rowcount == 0:
            raise ValueError("Rating tidak ditemukan.")
        connection.commit()
        return {"id": int(rating_id), "status": "disetujui"}
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
