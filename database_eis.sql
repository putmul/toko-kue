-- Executive Information System database.
-- Run this script after the sistem_transaksi schema is available.
-- EIS intentionally has no foreign keys to sistem_transaksi: the ETL process
-- stores stable source IDs and snapshots of names.

CREATE DATABASE IF NOT EXISTS eis_executive
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_general_ci;

USE eis_executive;

CREATE TABLE IF NOT EXISTS eis_parameter_bobot (
    kode VARCHAR(40) NOT NULL,
    nama VARCHAR(100) NOT NULL,
    bobot DECIMAL(6,3) NOT NULL,
    aktif TINYINT(1) NOT NULL DEFAULT 1,
    PRIMARY KEY (kode)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT INTO eis_parameter_bobot (kode, nama, bobot)
VALUES
    ('pendapatan', 'Pencapaian pendapatan', 0.400),
    ('transaksi', 'Pencapaian transaksi', 0.250),
    ('selesai', 'Pencapaian transaksi selesai', 0.200),
    ('stok', 'Pencapaian pemenuhan stok', 0.150)
ON DUPLICATE KEY UPDATE nama = VALUES(nama), bobot = VALUES(bobot);

CREATE TABLE IF NOT EXISTS eis_target_bulanan (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    periode DATE NOT NULL,
    cabang_id INT NOT NULL,
    nama_cabang VARCHAR(150) NOT NULL,
    target_pendapatan DECIMAL(16,2) NOT NULL DEFAULT 0.00,
    target_transaksi INT UNSIGNED NOT NULL DEFAULT 0,
    target_transaksi_selesai INT UNSIGNED NOT NULL DEFAULT 0,
    target_pemenuhan_stok DECIMAL(6,2) NOT NULL DEFAULT 0.00,
    dibuat_oleh INT DEFAULT NULL,
    dibuat_pada DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    diperbarui_pada DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_eis_target_periode_cabang (periode, cabang_id),
    KEY idx_eis_target_periode (periode)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS eis_performa_cabang_bulanan (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    periode DATE NOT NULL,
    cabang_id INT NOT NULL,
    nama_cabang VARCHAR(150) NOT NULL,
    target_pendapatan DECIMAL(16,2) NOT NULL DEFAULT 0.00,
    aktual_pendapatan DECIMAL(16,2) NOT NULL DEFAULT 0.00,
    capaian_pendapatan DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    target_transaksi INT UNSIGNED NOT NULL DEFAULT 0,
    aktual_transaksi INT UNSIGNED NOT NULL DEFAULT 0,
    capaian_transaksi DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    target_transaksi_selesai INT UNSIGNED NOT NULL DEFAULT 0,
    aktual_transaksi_selesai INT UNSIGNED NOT NULL DEFAULT 0,
    capaian_transaksi_selesai DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    target_pemenuhan_stok DECIMAL(6,2) NOT NULL DEFAULT 0.00,
    aktual_pemenuhan_stok DECIMAL(6,2) NOT NULL DEFAULT 0.00,
    capaian_pemenuhan_stok DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    skor_akhir DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    kategori VARCHAR(30) NOT NULL DEFAULT 'Belum Ada Target',
    dihitung_pada DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_eis_performa_periode_cabang (periode, cabang_id),
    KEY idx_eis_performa_periode (periode),
    KEY idx_eis_performa_skor (skor_akhir)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS eis_rating_karyawan (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    periode DATE NOT NULL,
    employee_id INT NOT NULL,
    cabang_id INT NOT NULL,
    nama_karyawan VARCHAR(150) NOT NULL,
    jabatan VARCHAR(80) DEFAULT NULL,
    aktivitas_sistem INT UNSIGNED NOT NULL DEFAULT 0,
    nilai_produktivitas DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    nilai_kualitas DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    nilai_kedisiplinan DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    nilai_pelayanan DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    nilai_akhir DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    catatan VARCHAR(500) DEFAULT NULL,
    dinilai_oleh INT DEFAULT NULL,
    status ENUM('draft','disetujui') NOT NULL DEFAULT 'draft',
    dibuat_pada DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    diperbarui_pada DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_eis_rating_periode_employee (periode, employee_id),
    KEY idx_eis_rating_periode_cabang (periode, cabang_id),
    KEY idx_eis_rating_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS eis_etl_log (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    periode DATE NOT NULL,
    mulai_pada DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    selesai_pada DATETIME DEFAULT NULL,
    status ENUM('berhasil','gagal') NOT NULL,
    jumlah_cabang INT UNSIGNED NOT NULL DEFAULT 0,
    pesan VARCHAR(500) DEFAULT NULL,
    PRIMARY KEY (id),
    KEY idx_eis_etl_periode (periode),
    KEY idx_eis_etl_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
