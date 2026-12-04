// Uji aturan keamanan database.rules.json tanpa internet (simulator targaryen).
// Jalankan:  cd firebase && npm install && npm test
const targaryen = require('targaryen');
const rules = require('./database.rules.json');

const A = { uid: 'andi', token: { email: 'andi@contoh.com' } };
const B = { uid: 'budi', token: { email: 'budi@contoh.com' } };
const now = Date.now();
const data = {
  users: { andi: { email: 'andi@contoh.com', username: 'andi', full_name: 'Andi', role: 'user', is_active: true, daily_goal_min: 60 } },
  usernames: { andi: 'andi' },
  login_names: { andi: 'andi@contoh.com' },
  user_devices: { andi: { 'fl-01': true } },
  devices: { 'fl-01': { owner_uid: 'andi', name: 'Lampu Andi', last_state: 'IDLE' }, 'fl-02': { name: 'Belum diklaim' } },
  device_secrets: { 'fl-01': '$2b$12$hash' },
  live: { 'fl-01': { state: 'FOCUS' } },
  predictions: { 'fl-01': { p1: { label: 'OPTIMAL_FOCUS' } } },
  sessions: { andi: { s1: { focus_s: 1500, result: 'SELESAI' } } },
  chat: { andi: { c1: { provider: 'gemini', prompt: 'hai', reply: 'halo', created_at: '2026-11-29 10:00:00' } } },
  audit: { a1: { action: 'X' } },
  bridge: { status: { online: true }, lease: { owner: 'laptop-1' } },
  cmd_result: { 'fl-01': { c0: { ok: true, message: 'Perintah terkirim ke lampu.' } } },
};
const db = targaryen.database(rules, data);

let fail = 0, total = 0;
function cek(nama, hasil, harus) {
  total++;
  const ok = hasil.allowed === harus;
  if (!ok) { fail++; console.log('GAGAL :', nama, '\n', hasil.info); } else console.log('ok    :', nama);
}
const ya = true, tidak = false;

// --- Membaca ---
cek('tamu (belum login) tidak bisa membaca apa pun', db.read('/users/andi'), tidak);
cek('Andi membaca profilnya sendiri', db.as(A).read('/users/andi'), ya);
cek('Budi TIDAK bisa membaca profil Andi', db.as(B).read('/users/andi'), tidak);
cek('Andi membaca daftar lampunya', db.as(A).read('/user_devices/andi'), ya);
cek('Andi membaca lampu miliknya', db.as(A).read('/devices/fl-01'), ya);
cek('Budi TIDAK bisa membaca lampu Andi', db.as(B).read('/devices/fl-01'), tidak);
cek('tidak ada yang bisa membaca seluruh daftar lampu', db.as(A).read('/devices'), tidak);
cek('kode pairing tidak bisa dibaca siapa pun', db.as(A).read('/device_secrets/fl-01'), tidak);
cek('daftar username tidak bisa dibaca (melindungi data akun)', db.as(A).read('/usernames'), tidak);
cek('Andi membaca data live lampunya', db.as(A).read('/live/fl-01'), ya);
cek('Budi TIDAK bisa membaca data live lampu Andi', db.as(B).read('/live/fl-01'), tidak);
cek('Andi membaca prediksi lampunya', db.as(A).read('/predictions/fl-01'), ya);
cek('Andi membaca riwayat sesinya', db.as(A).read('/sessions/andi'), ya);
cek('Budi TIDAK bisa membaca riwayat sesi Andi', db.as(B).read('/sessions/andi'), tidak);
cek('Budi TIDAK bisa membaca chat Andi', db.as(B).read('/chat/andi'), tidak);
cek('log audit admin tidak bisa dibaca dari aplikasi', db.as(A).read('/audit'), tidak);
cek('pengguna login bisa melihat status jembatan', db.as(B).read('/bridge/status'), ya);

// --- Profil ---
cek('Andi mengganti nama', db.as(A).write('/users/andi/full_name', 'Andi Pratama'), ya);
cek('Andi mengganti target harian 90 menit', db.as(A).write('/users/andi/daily_goal_min', 90), ya);
cek('target harian di luar batas ditolak', db.as(A).write('/users/andi/daily_goal_min', 5000), tidak);
cek('Andi TIDAK bisa menjadikan dirinya admin', db.as(A).write('/users/andi/role', 'admin'), tidak);
cek('Andi TIDAK bisa mengaktifkan akun yang diblokir', db.as(A).write('/users/andi/is_active', true), tidak);
cek('Budi TIDAK bisa mengubah nama Andi', db.as(B).write('/users/andi/full_name', 'Iseng'), tidak);
const profilBudi = { email: 'budi@contoh.com', username: 'budi', full_name: 'Budi', role: 'user', is_active: true, daily_goal_min: 60, created_at: '2026-11-29 10:00:00' };
cek('daftar dari Android: profil + username baru', db.as(B).update('/', { 'users/budi': profilBudi, 'usernames/budi': 'budi' }), ya);
cek('daftar dari Android sebagai admin ditolak', db.as(B).update('/', { 'users/budi': { ...profilBudi, role: 'admin' }, 'usernames/budi': 'budi' }), tidak);
cek('memakai username milik orang lain ditolak', db.as(B).update('/', { 'users/budi': { ...profilBudi, username: 'andi' }, 'usernames/andi': 'budi' }), tidak);
cek('email profil harus sama dengan email login', db.as(B).update('/', { 'users/budi': { ...profilBudi, email: 'palsu@x.com' }, 'usernames/budi': 'budi' }), tidak);

// --- Masuk pakai username (login_names: username -> email) ---
cek('tamu bisa mencari email dari SATU username (untuk masuk)', db.read('/login_names/andi'), ya);
cek('seluruh daftar login_names tidak bisa dibaca', db.read('/login_names'), tidak);
cek('daftar dari Android lengkap dengan login_names', db.as(B).update('/', { 'users/budi': profilBudi, 'usernames/budi': 'budi', 'login_names/budi': 'budi@contoh.com' }), ya);
cek('login_names berisi email orang lain ditolak', db.as(B).update('/', { 'users/budi': profilBudi, 'usernames/budi': 'budi', 'login_names/budi': 'andi@contoh.com' }), tidak);
cek('Budi TIDAK bisa membelokkan username Andi', db.as(B).write('/login_names/andi', 'budi@contoh.com'), tidak);
cek('Andi melengkapi login_names akun lamanya', db.as(A).write('/login_names/andi', 'andi@contoh.com'), ya);
cek('tamu tidak bisa menulis login_names', db.write('/login_names/tamu', 'tamu@contoh.com'), tidak);

// --- Perintah ke lampu (Android) ---
cek('Andi menyalakan sesi 25 menit di lampunya', db.as(A).write('/cmd/fl-01/c1', { action: 'start', duration_min: 25, by: 'andi', ts: now }), ya);
cek('Budi TIDAK bisa memerintah lampu Andi', db.as(B).write('/cmd/fl-01/c1', { action: 'start', by: 'budi', ts: now }), tidak);
cek('perintah atas nama orang lain ditolak', db.as(A).write('/cmd/fl-01/c1', { action: 'start', by: 'budi', ts: now }), tidak);
cek('perintah aneh (reboot/hapus) ditolak', db.as(A).write('/cmd/fl-01/c1', { action: 'reboot', by: 'andi', ts: now }), tidak);
cek('durasi tidak wajar ditolak', db.as(A).write('/cmd/fl-01/c1', { action: 'set_duration', duration_min: 9999, by: 'andi', ts: now }), tidak);
cek('lampu yang belum diklaim tidak bisa diperintah', db.as(A).write('/cmd/fl-02/c1', { action: 'start', by: 'andi', ts: now }), tidak);

cek('Andi membaca hasil perintahnya', db.as(A).read('/cmd_result/fl-01'), ya);
cek('Budi TIDAK bisa membaca hasil perintah lampu Andi', db.as(B).read('/cmd_result/fl-01'), tidak);
cek('aplikasi TIDAK bisa memalsukan hasil perintah', db.as(A).write('/cmd_result/fl-01/c9', { ok: true }), tidak);
cek('aplikasi TIDAK bisa merebut giliran jembatan', db.as(A).write('/bridge/lease', { owner: 'hp-andi' }), tidak);

// --- Data yang hanya boleh ditulis server ---
cek('aplikasi TIDAK bisa memalsukan riwayat sesi', db.as(A).write('/sessions/andi/palsu', { focus_s: 99999, result: 'SELESAI' }), tidak);
cek('aplikasi TIDAK bisa mengubah lama fokus', db.as(A).write('/sessions/andi/s1/focus_s', 99999), tidak);
cek('Andi mengisi refleksi sesi', db.as(A).write('/sessions/andi/s1/user_end_tag', 'capek'), ya);
cek('Budi TIDAK bisa mengisi refleksi sesi Andi', db.as(B).write('/sessions/andi/s1/user_end_tag', 'iseng'), tidak);
cek('aplikasi TIDAK bisa menulis data live', db.as(A).write('/live/fl-01/state', 'FOCUS'), tidak);
cek('aplikasi TIDAK bisa mengklaim lampu sendiri', db.as(B).write('/devices/fl-02/owner_uid', 'budi'), tidak);
cek('aplikasi TIDAK bisa menulis status jembatan', db.as(A).write('/bridge/status/online', false), tidak);

// --- Tanya AI dari Android ---
cek('Andi mengirim pertanyaan AI', db.as(A).write('/chat_req/andi/q1', { question: 'Kenapa saya sering terdistraksi?', ts: now, device_code: 'fl-01' }), ya);
cek('Budi TIDAK bisa bertanya atas nama Andi', db.as(B).write('/chat_req/andi/q2', { question: 'hai', ts: now }), tidak);
cek('pertanyaan terlalu panjang ditolak', db.as(A).write('/chat_req/andi/q3', { question: 'x'.repeat(501), ts: now }), tidak);
cek('Andi membaca jawaban AI-nya', db.as(A).read('/chat_res/andi'), ya);
cek('Budi TIDAK bisa membaca jawaban AI Andi', db.as(B).read('/chat_res/andi'), tidak);
cek('aplikasi TIDAK bisa memalsukan jawaban AI', db.as(A).write('/chat_res/andi/q1', { reply: 'palsu' }), tidak);

// --- Token push Focus Shield (Jangan Ganggu otomatis) ---
const tok = 'dX1_abc:APA91bH-token-andi-0123456789';
cek('Andi menyimpan token HP-nya', db.as(A).write(`/push_tokens/andi/${tok}`, { platform: 'android', updated_at: now }), ya);
cek('Budi TIDAK bisa menyimpan token ke akun Andi', db.as(B).write(`/push_tokens/andi/${tok}`, { platform: 'android', updated_at: now }), tidak);
cek('Budi TIDAK bisa membaca token HP Andi', db.as(B).read('/push_tokens/andi'), tidak);
cek('token dengan kolom tambahan ditolak', db.as(A).write(`/push_tokens/andi/${tok}`, { platform: 'android', updated_at: now, x: 1 }), tidak);
cek('Andi menghapus token lamanya', db.as(A).write(`/push_tokens/andi/${tok}`, null), ya);

// --- Scan QR untuk memakai lampu ---
const qr = { device_code: 'fl-01', secret: 'FL-01-3F9A12BC', ts: now };
cek('Andi mengirim hasil scan QR', db.as(A).write('/claim_req/andi/r1', qr), ya);
cek('Budi TIDAK bisa mengirim scan atas nama Andi', db.as(B).write('/claim_req/andi/r2', qr), tidak);
cek('scan dengan kolom tambahan ditolak', db.as(A).write('/claim_req/andi/r3', { ...qr, owner_uid: 'andi' }), tidak);
cek('kode lampu aneh ditolak', db.as(A).write('/claim_req/andi/r4', { ...qr, device_code: '../devices' }), tidak);
cek('Andi membaca status scan miliknya', db.as(A).read('/claim_res/andi'), ya);
cek('Budi TIDAK bisa membaca status scan Andi', db.as(B).read('/claim_res/andi'), tidak);
cek('aplikasi TIDAK bisa memalsukan hasil scan', db.as(A).write('/claim_res/andi/r1', { status: 'done' }), tidak);
cek('Andi membaca pemberitahuannya', db.as(A).read('/notices/andi'), ya);
cek('Budi TIDAK bisa membaca pemberitahuan Andi', db.as(B).read('/notices/andi'), tidak);

// --- Chat & literasi ---
const chat = { provider: 'gemini:flash', prompt: 'tips fokus?', reply: 'Coba 25 menit.', created_at: '2026-11-29 10:00:00' };
cek('Andi menyimpan chat Tanya AI', db.as(A).write('/chat/andi/c2', chat), ya);
cek('chat lama tidak bisa ditimpa', db.as(A).write('/chat/andi/c1', chat), tidak);
cek('Budi TIDAK bisa menulis ke chat Andi', db.as(B).write('/chat/andi/c3', chat), tidak);
cek('Andi mencatat bacaan', db.as(A).write('/literacy/andi/l1', { book_title: 'Atomic Habits', pages_read: 20, created_at: '2026-11-29 10:00:00' }), ya);
cek('kolom tambahan aneh ditolak', db.as(A).write('/literacy/andi/l2', { book_title: 'X', pages_read: 1, created_at: 'x', hack: 1 }), tidak);

console.log(`\n${total - fail}/${total} aturan sesuai harapan`);
process.exit(fail ? 1 : 0);
