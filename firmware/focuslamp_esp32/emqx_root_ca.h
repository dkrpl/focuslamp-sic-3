#pragma once
// =====================================================================
//  [ISI SENDIRI - OPSIONAL KEAMANAN PRODUKSI]
//  1. Unduh sertifikat `emqxsl-ca.crt` dari EMQX Cloud -> Overview.
//  2. Tempelkan isinya menggantikan blok di bawah.
//  3. Ubah `#define USE_EMQX_ROOT_CA true`.
//  (Bila dibiarkan `false`, koneksi tetap terenkripsi TLS namun tanpa verifikasi CA.)
// =====================================================================

#define USE_EMQX_ROOT_CA false

static const char* EMQX_ROOT_CA = R"EOF(
-----BEGIN CERTIFICATE-----
ISI_SERTIFIKAT_EMQX_SERVERLESS_ROOT_CA_ANDA_DI_SINI
-----END CERTIFICATE-----
)EOF";
