from datetime import date
from datetime import timedelta

from flask import jsonify, request, session

from model.database import get_connection
from service.employee import get_employee_for_user
from service.eis import (
    _period_bounds,
    approve_rating,
    get_eis_dashboard,
    get_manager_eis_dashboard,
    refresh_eis_data,
    upsert_rating,
    upsert_target,
)


def register(app):
    def current_period():
        return request.args.get("period") or date.today().strftime("%Y-%m")

    def requested_branch():
        raw = request.args.get("cabang_id")
        if raw in (None, ""):
            return None
        try:
            return int(raw)
        except ValueError:
            raise ValueError("cabang_id harus berupa angka.") from None

    def resolve_scope(allow_admin=True):
        if "user" not in session:
            return None, (jsonify(error="Anda harus login terlebih dahulu."), 401)
        user = session["user"]
        allowed = ("admin", "manajer_cabang") if allow_admin else ("admin",)
        if user["role"] not in allowed:
            return None, (jsonify(error="Anda tidak memiliki akses ke EIS."), 403)

        branch_id = requested_branch()
        if user["role"] == "manajer_cabang":
            employee = get_employee_for_user(user["id"])
            if not employee or employee["cabang_id"] is None:
                return None, (jsonify(error="Akun manager belum memiliki cabang aktif."), 403)
            if branch_id is not None and branch_id != employee["cabang_id"]:
                return None, (jsonify(error="Manager hanya dapat melihat cabangnya sendiri."), 403)
            return employee["cabang_id"], None
        return branch_id, None

    def body():
        return request.get_json(silent=True) or request.form.to_dict()

    @app.route("/api/eis/dashboard")
    def eis_dashboard_api():
        try:
            period = current_period()
            _period_bounds(period)
            branch_id, error_response = resolve_scope()
            if error_response:
                return error_response
            if request.args.get("refresh", "1") != "0":
                refresh_eis_data(period)
            return jsonify(get_eis_dashboard(period, branch_id))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except Exception:
            app.logger.exception("Gagal memuat dashboard EIS")
            return jsonify(error="Data dashboard EIS gagal dimuat."), 500

    @app.route("/api/eis/manager-dashboard")
    def eis_manager_dashboard_api():
        try:
            if "user" not in session or session["user"]["role"] != "manajer_cabang":
                return jsonify(error="Dashboard ini khusus manajer cabang."), 403
            branch_id, error_response = resolve_scope()
            if error_response:
                return error_response

            today = date.today()
            default_start = today - timedelta(days=29)
            try:
                start_date = date.fromisoformat(
                    request.args.get("start_date", default_start.isoformat())
                )
                end_date = date.fromisoformat(
                    request.args.get("end_date", today.isoformat())
                )
            except ValueError:
                return jsonify(error="Format tanggal harus YYYY-MM-DD."), 400
            if start_date > end_date:
                return jsonify(error="Tanggal mulai tidak boleh melewati tanggal akhir."), 400
            if (end_date - start_date).days > 366:
                return jsonify(error="Rentang laporan maksimal 367 hari."), 400

            data = get_manager_eis_dashboard(start_date, end_date, branch_id)
            return jsonify({
                "filters": {
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                    "cabang_id": branch_id,
                },
                **data,
            })
        except Exception:
            app.logger.exception("Gagal memuat EIS manajer cabang")
            return jsonify(error="Data EIS manajer gagal dimuat."), 500

    @app.route("/api/eis/refresh", methods=["POST"])
    def eis_refresh_api():
        try:
            _, error_response = resolve_scope(allow_admin=False)
            if error_response:
                return error_response
            period = (body().get("period") or date.today().strftime("%Y-%m"))
            result = refresh_eis_data(period)
            return jsonify(message="Data EIS berhasil diperbarui.", **result)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        except Exception:
            app.logger.exception("Gagal memperbarui data EIS")
            return jsonify(error="Data EIS gagal diperbarui."), 500

    @app.route("/api/eis/target-bulanan", methods=["POST"])
    def eis_target_bulanan_api():
        try:
            _, error_response = resolve_scope(allow_admin=False)
            if error_response:
                return error_response
            data = body()
            result = upsert_target(
                data.get("period"), data.get("cabang_id"), data, session["user"]["id"]
            )
            refresh_eis_data(result["periode"])
            return jsonify(message="Target bulanan berhasil disimpan.", target=result)
        except (TypeError, ValueError) as error:
            return jsonify(error=str(error)), 400
        except Exception:
            app.logger.exception("Gagal menyimpan target EIS")
            return jsonify(error="Target bulanan gagal disimpan."), 500

    @app.route("/api/eis/rating-karyawan", methods=["POST"])
    def eis_rating_karyawan_api():
        try:
            branch_id, error_response = resolve_scope()
            if error_response:
                return error_response
            data = body()
            employee_id = int(data.get("employee_id"))
            # Validate the employee branch directly before writing the rating.
            connection = get_connection()
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT id, cabang_id FROM employee WHERE id = %s AND status = 'aktif'",
                    (employee_id,),
                )
                employee_row = cursor.fetchone()
            finally:
                cursor.close()
                connection.close()
            if not employee_row:
                return jsonify(error="Karyawan tidak ditemukan atau tidak aktif."), 404
            if branch_id is not None and employee_row["cabang_id"] != branch_id:
                return jsonify(error="Karyawan bukan dari cabang Anda."), 403

            result = upsert_rating(
                data.get("period"), employee_id, data, session["user"]["id"]
            )
            return jsonify(message="Rating karyawan berhasil disimpan sebagai draft.", rating=result)
        except (TypeError, ValueError) as error:
            return jsonify(error=str(error)), 400
        except Exception:
            app.logger.exception("Gagal menyimpan rating karyawan")
            return jsonify(error="Rating karyawan gagal disimpan."), 500

    @app.route("/api/eis/rating-karyawan/<int:rating_id>/setujui", methods=["POST"])
    def eis_approve_rating_api(rating_id):
        _, error_response = resolve_scope(allow_admin=False)
        if error_response:
            return error_response
        try:
            return jsonify(message="Rating berhasil disetujui.", rating=approve_rating(rating_id))
        except ValueError as error:
            return jsonify(error=str(error)), 404
        except Exception:
            app.logger.exception("Gagal menyetujui rating karyawan")
            return jsonify(error="Rating karyawan gagal disetujui."), 500
